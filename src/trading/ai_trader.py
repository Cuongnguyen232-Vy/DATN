# -*- coding: utf-8 -*-
"""
Module: XAU/USD AI Trading Orchestrator ("Trade với AI")
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)

Actually executes live AI strategies on Paper (SQLite) OR Multi-MT5 Gateways (Local + HTTP):
- `supertrend_ai`: SuperTrend (M15/H1/H4) trend direction + ML Ensemble probability filter + auto-flip
- `supertrend_llm`: SuperTrend + ML + Configured External LLM Provider confirmation (OpenAI/Gemini/Claude/Ollama)
- `ml_strict`: Strict 3-layer ML + KNN + NLP ensemble gate
"""

import threading
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from src.bot.notifier import TelegramNotifier
from src.config import SYMBOL
from src.core.logger import get_logger
from src.core.types import ExecutionMode, RiskConfig, SignalType
from src.data.features import FeatureEngine
from src.db.database import db
from src.engine.ai_engine import AIEngine
from src.trading.execution import (
    BaseExecutionBackend,
    MT5GatewayExecutionBackend,
    MT5IPCExecutionBackend,
    PaperExecutionBackend,
)
from src.trading.risk_manager import RiskManager
from src.trading.market_guard import validate_quote, validate_candle_time

logger = get_logger("trading.ai_trader")


class AITrader:
    """Autonomous & Semi-Autonomous XAU/USD AI Trading Controller."""

    SETTINGS_KEY = "risk_config"

    def __init__(
        self,
        ai_engine: Optional[AIEngine] = None,
        risk_config: Optional[RiskConfig] = None,
        initial_balance: float = 10000.0,
    ):
        self.ai_engine = ai_engine or AIEngine(SYMBOL)
        if risk_config is not None:
            self.risk_config = risk_config
        else:
            saved = db.get_setting(self.SETTINGS_KEY)
            if isinstance(saved, dict):
                self.risk_config = RiskConfig.from_dict(saved)
            else:
                self.risk_config = RiskConfig(enabled=False, execution_mode=ExecutionMode.PAPER)
                db.set_setting(self.SETTINGS_KEY, self.risk_config.to_dict())

        self.risk_manager = RiskManager(self.risk_config)
        self.paper_backend = PaperExecutionBackend(initial_balance=initial_balance)
        self.mt5_gw_backend = MT5GatewayExecutionBackend(target_gateway_id=self.risk_config.target_gateway_id)
        self.mt5_ipc_backend = MT5IPCExecutionBackend(initial_balance=initial_balance)
        self.notifier = TelegramNotifier()

        self._lock = threading.RLock()
        self._last_llm_check_ts: float = 0.0
        self.cycle_count: int = 0
        self.last_cycle_at: str = ""
        self.last_signal_summary: str = "Chưa chạy chu kỳ AI Trade nào"
        self.last_decision: Dict[str, Any] = {
            "time": "",
            "action": "IDLE",
            "reason": "Sẵn sàng — nhấn 'Run AI Step' hoặc bật Autonomous AI Trading",
        }
        self.decision_log: List[Dict[str, Any]] = []

    @property
    def backend(self) -> BaseExecutionBackend:
        if self.risk_config.execution_mode == ExecutionMode.MT5_GATEWAY:
            self.mt5_gw_backend.target_gateway_id = self.risk_config.target_gateway_id
            return self.mt5_gw_backend
        if self.risk_config.execution_mode == ExecutionMode.MT5_IPC:
            self.mt5_ipc_backend.target_gateway_id = self.risk_config.target_gateway_id
            return self.mt5_ipc_backend
        return self.paper_backend

    def _log_decision(self, action: str, reason: str, extra: Optional[Dict[str, Any]] = None) -> None:
        entry = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "action": action,
            "reason": reason,
        }
        if extra:
            entry.update(extra)
        self.last_decision = entry
        self.decision_log.append(entry)
        if len(self.decision_log) > 60:
            self.decision_log = self.decision_log[-60:]

    def _notify_trade(self, title: str, detail: str) -> None:
        try:
            self.notifier.send_message(
                f"<b>VQuant XAU/USD — {title}</b>\n{detail}\nMode: <code>{self.risk_config.execution_mode.value}</code>",
                category="trade",
            )
        except Exception:
            pass

    def _evaluate_effective_signal(
        self, pred: Dict[str, Any], force_llm: bool = False
    ) -> Tuple[str, float, str]:
        """
        Resolve effective trading signal according to `risk_config.signal_strategy`:
        - `supertrend_ai`: SuperTrend on configured TF + ML Ensemble anti-contradiction filter
        - `supertrend_llm`: SuperTrend + ML + Configured LLM Provider confirmation
        - `ml_strict`: Pure 3-layer ML + KNN + NLP decision gate
        Returns (signal_enum_value, confidence, explanation).
        """
        strat = (self.risk_config.signal_strategy or "supertrend_ai").lower()
        tf = (self.risk_config.signal_timeframe or "M15").upper()

        ml_sig = pred.get("signal", SignalType.NEUTRAL.value)
        ml_conf = float(pred.get("confidence", 0.50))
        p_buy = float(pred.get("prob_buy", 0.33))
        p_sell = float(pred.get("prob_sell", 0.33))

        if strat == "ml_strict":
            return ml_sig, ml_conf, f"ML Strict: {pred.get('display_signal')} (Conf {ml_conf*100:.1f}%, B={p_buy*100:.0f}%/S={p_sell*100:.0f}%)"

        # Compute live SuperTrend on configured timeframe (M15 / H1 / H4)
        st_dir = self.ai_engine.last_supertrend.get("direction", "BULLISH")
        st_val = float(self.ai_engine.last_supertrend.get("value", 0.0))
        try:
            df_tf = self.ai_engine.fetcher.fetch_data(tf, 120, closed_only=True)
            if self.risk_config.execution_mode != ExecutionMode.PAPER:
                if df_tf is None or df_tf.empty or df_tf.attrs.get('source') not in ('MT5_NATIVE', 'MT5_GATEWAY'):
                    raise ValueError('Không có nến trực tiếp hợp lệ cho chiến lược MT5.')
                validate_candle_time(df_tf.iloc[-1]['time'], tf)
            if df_tf is not None and len(df_tf) >= 25:
                df_st = FeatureEngine.compute_supertrend(df_tf, period=10, multiplier=2.5)
                last_r = df_st.iloc[-1]
                st_dir = "BULLISH" if int(last_r.get("st_direction", 1)) == 1 else "BEARISH"
                st_val = round(float(last_r["supertrend"]), 2)
        except Exception as e:
            if self.risk_config.execution_mode != ExecutionMode.PAPER:
                raise RuntimeError('Không xác minh được nến SuperTrend; chặn giao dịch MT5.') from e
            logger.debug("SuperTrend TF=%s fallback to H4: %s", tf, e)

        is_bull = st_dir == "BULLISH"
        cand_sig = SignalType.LONG.value if is_bull else SignalType.SHORT.value
        cand_side = "BUY" if is_bull else "SELL"

        # ML Filter: only veto if ML strongly predicts the OPPOSITE direction (>55% & margin >15%)
        opp_prob = p_sell if is_bull else p_buy
        same_prob = p_buy if is_bull else p_sell
        if opp_prob >= 0.55 and (opp_prob - same_prob) >= 0.15:
            return (
                SignalType.NEUTRAL.value,
                opp_prob,
                f"SuperTrend {tf}={st_dir} (${st_val:.2f}) nhưng bị AI ML chặn do ngược chiều mạnh (Opp={opp_prob*100:.1f}%)",
            )

        # Effective confidence blends SuperTrend regime + ML directional edge
        eff_conf = round(min(0.94, max(0.55, 0.58 + (same_prob - opp_prob) * 0.55)), 4)

        # Optional LLM Confirmation (`supertrend_llm` or `use_llm_confirmation`)
        need_llm = strat == "supertrend_llm" or bool(self.risk_config.use_llm_confirmation)
        if need_llm:
            now = time.time()
            llm_res = self.ai_engine.llm_analyst.last_analysis
            if force_llm or llm_res is None or (now - self._last_llm_check_ts) >= 60.0:
                try:
                    llm_res = self.ai_engine.run_llm_analysis(
                        custom_question=(
                            f"Hệ thống đang xem xét mở lệnh {cand_side} XAU/USD theo SuperTrend {tf} (${st_val:.2f}). "
                            "Hãy xác nhận direction (BUY/SELL/NEUTRAL) và đánh giá rủi ro ngắn gọn."
                        )
                    )
                    self._last_llm_check_ts = now
                except Exception as e:
                    logger.warning("LLM confirmation error: %s", e)

            if llm_res:
                llm_dir = str(llm_res.get("direction", "NEUTRAL")).upper()
                llm_prov = llm_res.get("provider", "AI")
                if llm_dir != cand_side:
                    return (
                        SignalType.NEUTRAL.value,
                        float(llm_res.get("confidence", 0.5)),
                        f"SuperTrend {tf}={cand_side} nhưng {llm_prov} khuyến nghị {llm_dir} — tạm đứng ngoài chờ đồng thuận",
                    )
                eff_conf = round(min(0.96, (eff_conf + float(llm_res.get("confidence", 0.65))) / 2.0), 4)
                return (
                    cand_sig,
                    eff_conf,
                    f"Đồng thuận {cand_side}: SuperTrend {tf} (${st_val:.2f}) + ML + {llm_prov} ({eff_conf*100:.0f}%)",
                )

        return (
            cand_sig,
            eff_conf,
            f"SuperTrend {tf} {st_dir} (${st_val:.2f}) + AI Filter xác nhận {cand_side} (Conf {eff_conf*100:.0f}%)",
        )

    def set_enabled(self, enabled: bool) -> Dict[str, Any]:
        with self._lock:
            if not enabled and self.risk_config.execution_mode == ExecutionMode.MT5_IPC:
                from src.engine.ipc_bridge import IPCBridge
                if not IPCBridge.send_signal(SignalType.NEUTRAL.value, 0.0, require_mt5=True):
                    raise RuntimeError('Không thu hồi được tín hiệu IPC; kiểm tra EA trên MT5.')
            self.risk_config.enabled = bool(enabled)
            self.risk_manager.update_config(self.risk_config)
            db.set_setting(self.SETTINGS_KEY, self.risk_config.to_dict())
            state_str = "ĐÃ BẬT" if enabled else "ĐÃ TẠM DỪNG"
            self._log_decision("TOGGLE", f"AI Auto-Trading {state_str} ({self.risk_config.signal_strategy})")

        # Run an immediate step when turning Auto-Trading ON so user sees instant reaction!
        if enabled:
            try:
                self.step(force_execute=False)
            except Exception as e:
                self._log_decision("ERROR", f"Lỗi chạy chu kỳ đầu: {e}")
        return self.get_status()

    def update_config(self, patch: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            merged = self.risk_config.to_dict()
            merged.update(patch)
            updated = RiskConfig.from_dict(merged)
            routing_changed = (updated.execution_mode != self.risk_config.execution_mode or
                               updated.target_gateway_id != self.risk_config.target_gateway_id)
            if routing_changed and (self.risk_config.enabled or self.backend.get_open_positions()):
                raise ValueError('Tạm dừng và xử lý các vị thế đang mở trước khi đổi kênh thực thi.')
            self.risk_config = updated
            self.mt5_gw_backend.target_gateway_id = self.risk_config.target_gateway_id
            self.risk_manager.update_config(self.risk_config)
            db.set_setting(self.SETTINGS_KEY, self.risk_config.to_dict())
            self._log_decision(
                "CONFIG_UPDATE",
                f"Đã lưu SQLite: {self.risk_config.signal_strategy} ({self.risk_config.signal_timeframe}) | "
                f"{self.risk_config.execution_mode.value} -> {self.risk_config.target_gateway_id}",
            )
        return self.get_status()

    def step(
        self,
        prediction: Optional[Dict[str, Any]] = None,
        force_execute: bool = False,
    ) -> Dict[str, Any]:
        """
        Execute one complete XAU/USD AI Trading cycle:
        1. Fetch live quote (MT5 Gateway or CSV cache).
        2. Evaluate TP/SL & Drawdown Circuit Breaker.
        3. Compute SuperTrend + ML + optional LLM Provider signal.
        4. Auto-flip opposing positions if signal reversed.
        5. Open new position (or DCA) via Paper SQLite or Multi-MT5 Gateway!
        """
        with self._lock:
            self.cycle_count += 1
            self.last_cycle_at = datetime.now().strftime("%H:%M:%S")

            quote = (self.backend.get_quote() if isinstance(self.backend, MT5GatewayExecutionBackend)
                     else self.ai_engine.fetcher.get_latest_quote())
            validate_quote(quote, live=self.risk_config.execution_mode != ExecutionMode.PAPER)
            bid = quote["bid"]
            ask = quote["ask"]
            if bid <= 0:
                self._log_decision("NO_QUOTE", "Chưa lấy được giá XAU/USD hiện tại")
                return {"status": "no_quote", "action": "NO_QUOTE", "trader": self.get_status()}

            # 1. Evaluate TP/SL on paper positions
            tp_sl_closed = self.backend.evaluate_tp_sl(bid, ask)
            for tr in tp_sl_closed:
                msg = f"#{tr.ticket} {tr.type} đóng ({tr.reason}): {tr.pnl:+.2f} USD"
                self._log_decision("AUTO_CLOSE", msg)
                self._notify_trade("Đóng lệnh tự động", msg)

            # 2. Check Drawdown Circuit Breaker
            positions = self.backend.get_open_positions()
            balance = self.backend.get_balance()
            floating = sum(p.calc_pnl(bid, ask) for p in positions)
            breached, dd_pct = self.risk_manager.check_drawdown_breach(balance, floating)
            if breached and positions:
                self.risk_config.enabled = False
                db.set_setting(self.SETTINGS_KEY, self.risk_config.to_dict())
                self.backend.close_all(bid, ask, reason=f"DD Circuit Breaker ({dd_pct:.2f}%)")
                msg = f"Đã yêu cầu đóng lệnh do DD {dd_pct:.2f}%; dừng mở lệnh mới, cần kiểm tra vị thế còn lại"
                self._log_decision("CIRCUIT_BREAKER", msg)
                self._notify_trade("Circuit Breaker kích hoạt", msg)
                return {"status": "circuit_breaker", "action": "CIRCUIT_BREAKER", "trader": self.get_status()}

            # 3. AI Inference + Strategy Signal Resolution (SuperTrend + ML + optional LLM)
            if not (self.risk_config.enabled or force_execute):
                self._log_decision('MONITORING', 'Đang giám sát vị thế; mở lệnh mới đã tạm dừng')
                return {'status': 'paused', 'action': 'MONITORING', 'trader': self.get_status()}
            pred = prediction or self.ai_engine.predict(dispatch_ipc=False)
            if not pred:
                self._log_decision("NO_PREDICTION", "AI Engine chưa đủ nến để dự báo")
                return {"status": "no_prediction", "action": "NO_PREDICTION", "trader": self.get_status()}

            if self.risk_config.execution_mode != ExecutionMode.PAPER:
                if pred.get('data_source') not in ('MT5_NATIVE', 'MT5_GATEWAY'):
                    raise RuntimeError('AI dùng dữ liệu dự phòng; chặn mở lệnh MT5.')
                validate_candle_time(pred.get('candle_time'), 'H4')

            is_blocked = bool(pred["is_blocked"])
            eff_sig, eff_conf, sig_summary = self._evaluate_effective_signal(pred, force_llm=force_execute)
            self.last_signal_summary = sig_summary

            positions = self.backend.get_open_positions()
            buys = [p for p in positions if p.side == "BUY"]
            sells = [p for p in positions if p.side == "SELL"]
            grid_dist_usd = self.risk_config.grid_step_points * 0.01
            can_act = self.risk_config.enabled or force_execute

            action_taken = "HOLD"

            if self.risk_config.execution_mode == ExecutionMode.MT5_IPC:
                ok, reason = self.risk_manager.can_open_trade(
                    eff_sig, eff_conf, is_blocked, positions, balance, floating,
                    self.risk_config.base_lot, ignore_paused=force_execute,
                )
                if ok:
                    self.mt5_ipc_backend.submit_signal(eff_sig, eff_conf)
                    self.risk_manager.record_entry()
                    self._log_decision('SIGNAL_DISPATCHED', 'Đã phát tín hiệu; EA quản lý lot/TP/SL, chưa xác nhận khớp lệnh')
                    action_taken = 'SIGNAL_DISPATCHED'
                else:
                    # Revoke previously published direction when entries are blocked.
                    from src.engine.ipc_bridge import IPCBridge
                    if not IPCBridge.send_signal(SignalType.NEUTRAL.value, 0.0, require_mt5=True):
                        raise RuntimeError('Không thu hồi được tín hiệu IPC.')
                    self._log_decision('SKIPPED', reason)
                return {'status': 'ok', 'action': action_taken, 'fill_confirmed': False,
                        'signal_summary': sig_summary, 'prediction': pred, 'trader': self.get_status()}

            # 4a. Auto-Flip opposing positions when SuperTrend/AI reverses direction
            if can_act and self.risk_config.auto_flip_on_reverse and eff_sig in (SignalType.LONG.value, SignalType.SHORT.value):
                if eff_sig == SignalType.LONG.value and sells:
                    for sp in sells:
                        rec = self.backend.close_position(sp.ticket, bid, ask, reason="AI Signal Flip -> BUY")
                        if rec:
                            self._log_decision("FLIP_CLOSE", f"Đóng SELL #{rec.ticket} ({rec.pnl:+.2f} USD) do đảo chiều BUY")
                    positions = self.backend.get_open_positions()
                    sells = [p for p in positions if p.side == "SELL"]
                elif eff_sig == SignalType.SHORT.value and buys:
                    for bp in buys:
                        rec = self.backend.close_position(bp.ticket, bid, ask, reason="AI Signal Flip -> SELL")
                        if rec:
                            self._log_decision("FLIP_CLOSE", f"Đóng BUY #{rec.ticket} ({rec.pnl:+.2f} USD) do đảo chiều SELL")
                    positions = self.backend.get_open_positions()
                    buys = [p for p in positions if p.side == "BUY"]

            # Closing positions changes realized balance and available exposure.
            positions = self.backend.get_open_positions()
            buys = [p for p in positions if p.side == 'BUY']
            sells = [p for p in positions if p.side == 'SELL']
            balance = self.backend.get_balance()
            floating = sum(p.calc_pnl(bid, ask) for p in positions)

            # 4b. Optional Grid DCA Scaling
            if can_act and self.risk_config.enable_grid_dca:
                if buys and (buys[-1].open_price - bid) >= grid_dist_usd:
                    next_lot = round(self.risk_config.base_lot * (1.0 + 0.5 * len(buys)), 2)
                    ok, _ = self.risk_manager.can_open_trade(
                        SignalType.LONG.value, eff_conf, is_blocked, positions, balance, floating, next_lot,
                        is_dca=True, ignore_paused=force_execute,
                    )
                    if ok:
                        pos = self.backend.open_position(
                            "XAUUSD", "BUY", next_lot, bid, ask,
                            tp_points=self.risk_config.take_profit_points,
                            sl_points=self.risk_config.stop_loss_points,
                            ai_confidence=eff_conf, comment=f"AI Grid DCA #{len(buys)+1}",
                        )
                        msg = f"Mở DCA BUY #{pos.ticket} ({pos.lot} lot @ ${pos.open_price:.2f}) [{pos.gateway_name}]"
                        self._log_decision("OPEN_DCA_BUY", msg)
                        self._notify_trade("Mở lệnh DCA BUY", msg)
                        action_taken = "OPEN_DCA_BUY"
                elif sells and (ask - sells[-1].open_price) >= grid_dist_usd:
                    next_lot = round(self.risk_config.base_lot * (1.0 + 0.5 * len(sells)), 2)
                    ok, _ = self.risk_manager.can_open_trade(
                        SignalType.SHORT.value, eff_conf, is_blocked, positions, balance, floating, next_lot,
                        is_dca=True, ignore_paused=force_execute,
                    )
                    if ok:
                        pos = self.backend.open_position(
                            "XAUUSD", "SELL", next_lot, bid, ask,
                            tp_points=self.risk_config.take_profit_points,
                            sl_points=self.risk_config.stop_loss_points,
                            ai_confidence=eff_conf, comment=f"AI Grid DCA #{len(sells)+1}",
                        )
                        msg = f"Mở DCA SELL #{pos.ticket} ({pos.lot} lot @ ${pos.open_price:.2f}) [{pos.gateway_name}]"
                        self._log_decision("OPEN_DCA_SELL", msg)
                        self._notify_trade("Mở lệnh DCA SELL", msg)
                        action_taken = "OPEN_DCA_SELL"

            # 4c. Seed Entry on Effective AI Signal
            if action_taken == "HOLD" and eff_sig in (SignalType.LONG.value, SignalType.SHORT.value):
                target_side = "BUY" if eff_sig == SignalType.LONG.value else "SELL"
                has_same = bool(buys) if target_side == "BUY" else bool(sells)
                has_opp = bool(sells) if target_side == "BUY" else bool(buys)
                if has_same:
                    self._log_decision(
                        "HOLDING",
                        f"Đang giữ {len(buys) if target_side == 'BUY' else len(sells)} lệnh {target_side} đúng xu hướng — {sig_summary}",
                    )
                elif not has_opp:
                    ok, reason = self.risk_manager.can_open_trade(
                        eff_sig, eff_conf, is_blocked, positions, balance, floating,
                        self.risk_config.base_lot, is_dca=False, ignore_paused=force_execute,
                    )
                    if ok:
                        try:
                            pos = self.backend.open_position(
                                "XAUUSD", target_side, self.risk_config.base_lot, bid, ask,
                                tp_points=self.risk_config.take_profit_points,
                                sl_points=self.risk_config.stop_loss_points,
                                ai_confidence=eff_conf,
                                comment=f"AI {self.risk_config.signal_strategy} ({eff_conf*100:.0f}%)",
                            )
                            self.risk_manager.record_entry()
                            action_taken = f"OPEN_{target_side}"
                            msg = (
                                f"Vào lệnh {target_side} #{pos.ticket} ({pos.lot} lot @ ${pos.open_price:.2f}) "
                                f"[{pos.gateway_name}] — {sig_summary}"
                            )
                            self._log_decision(action_taken, msg)
                            self._notify_trade(f"AI mở lệnh {target_side}", msg)
                        except Exception as e:
                            action_taken = "EXEC_ERROR"
                            self._log_decision("EXEC_ERROR", f"Lỗi gửi lệnh {target_side}: {e}")
                    else:
                        self._log_decision("SKIPPED", f"{reason} | {sig_summary}")
                else:
                    self._log_decision("SKIPPED", f"Đang có lệnh ngược chiều (bật Auto-Flip để tự đảo lệnh) | {sig_summary}")
            elif action_taken == "HOLD":
                self._log_decision("OBSERVE", sig_summary)

            return {
                "status": "ok",
                "action": action_taken,
                "signal_summary": sig_summary,
                "prediction": pred,
                "trader": self.get_status(),
            }

    def place_manual_order(
        self,
        side: str,
        lot: Optional[float] = None,
        comment: str = "Manual XAU Portal",
        gateway_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            return self._place_manual_order(side, lot, comment, gateway_id)

    def _place_manual_order(self, side, lot, comment, gateway_id):
        side = side.upper()
        if side not in ('BUY', 'SELL'):
            raise ValueError('Side must be BUY or SELL')
        if gateway_id and gateway_id != 'PAPER':
            if (self.risk_config.execution_mode != ExecutionMode.MT5_GATEWAY or
                    gateway_id != self.mt5_gw_backend.execution_gateway_id()):
                raise ValueError('Chọn gateway này trong Risk Config để giám sát vị thế trước khi đặt lệnh.')
        backend = (self.paper_backend if gateway_id == 'PAPER' else
                   MT5GatewayExecutionBackend(target_gateway_id=gateway_id) if gateway_id else self.backend)
        if isinstance(backend, MT5IPCExecutionBackend):
            raise ValueError('IPC chỉ phát tín hiệu; đặt lệnh tay bằng Paper hoặc MT5 Gateway.')
        quote = (backend.get_quote() if isinstance(backend, MT5GatewayExecutionBackend)
                 else self.ai_engine.fetcher.get_latest_quote())
        validate_quote(quote, live=isinstance(backend, MT5GatewayExecutionBackend))
        bid, ask = quote['bid'], quote['ask']
        order_lot = self.risk_config.base_lot if lot is None else float(lot)
        positions = backend.get_open_positions()
        balance = backend.get_balance()
        floating = sum(p.calc_pnl(bid, ask) for p in positions)
        blocked, _ = self.ai_engine.news_filter.check_news_block()
        signal = SignalType.LONG.value if side == 'BUY' else SignalType.SHORT.value
        ok, reason = self.risk_manager.can_open_trade(
            signal, 1.0, blocked, positions, balance, floating, order_lot, ignore_paused=True,
        )
        if not ok:
            raise ValueError(reason)
        pos = backend.open_position(
            'XAUUSD', side, order_lot, bid, ask,
            tp_points=self.risk_config.take_profit_points,
            sl_points=self.risk_config.stop_loss_points, ai_confidence=0.0, comment=comment,
        )
        self.risk_manager.record_entry()
        self._log_decision(f'MANUAL_{side}', f'Đã mở #{pos.ticket} qua {pos.gateway_name}')
        self._notify_trade(f'Lệnh thủ công {side}', f'#{pos.ticket} {pos.lot} lot')
        out = pos.to_dict(bid, ask)
        out['gateway_results'] = getattr(backend, 'last_dispatch_results', [])
        return out

    def close_position(self, ticket: int, reason: str = "Manual Close") -> Optional[Dict[str, Any]]:
        with self._lock:
            quote = self.ai_engine.fetcher.get_latest_quote()
            rec = self.backend.close_position(ticket, quote["bid"], quote["ask"], reason=reason)
            if rec:
                self._log_decision("MANUAL_CLOSE", f"Đóng lệnh #{rec.ticket} ({rec.pnl:+.2f} USD)")
                return rec.to_dict()
            return None

    def close_all(self, reason: str = "Emergency Close All") -> List[Dict[str, Any]]:
        with self._lock:
            quote = self.ai_engine.fetcher.get_latest_quote()
            recs = self.backend.close_all(quote["bid"], quote["ask"], reason=reason)
            label = 'Đã gửi yêu cầu đóng; cần xác nhận trên MT5' if isinstance(self.backend, MT5IPCExecutionBackend) else f'Đã đóng {len(recs)} bản ghi'
            self._log_decision("CLOSE_ALL", f"{label} — {reason}")
            return [r.to_dict() for r in recs]

    def reset_paper_account(self, initial_balance: float = 10000.0) -> Dict[str, Any]:
        self.paper_backend.reset(initial_balance)
        self._log_decision("RESET", f"Reset tài khoản Paper SQLite về ${initial_balance:,.2f}")
        return self.get_status()

    def get_status(self) -> Dict[str, Any]:
        quote = self.ai_engine.fetcher.get_latest_quote()
        bid, ask = quote["bid"], quote["ask"]
        positions = self.backend.get_open_positions()
        closed = self.backend.get_closed_trades(limit=50)
        live_acc = self.backend.get_live_account_metrics() if hasattr(self.backend, "get_live_account_metrics") else None
        if live_acc:
            balance = live_acc["balance"]
            equity = live_acc["equity"]
            floating = round(equity - balance, 2)
            total_lots = round(sum(p.lot for p in positions), 2)
            init_bal = balance
            realized_pnl = 0.0
            dd_pct = round((abs(floating) / balance) * 100.0, 2) if (balance > 0 and floating < 0) else 0.0
            lev = live_acc["leverage"] if live_acc["leverage"] > 0 else max(1, int(self.risk_config.leverage or 500))
            margin_used = live_acc["margin_used"]
            free_margin = live_acc["free_margin"]
            margin_level_pct = round((equity / margin_used) * 100.0, 1) if margin_used > 0 else 0.0
        else:
            balance = self.backend.get_balance()
            floating = round(sum(p.calc_pnl(bid, ask) for p in positions), 2) if bid > 0 else 0.0
            equity = round(balance + floating, 2)
            total_lots = round(sum(p.lot for p in positions), 2)
            init_bal = getattr(self.backend, "initial_balance", 10000.0)
            realized_pnl = round(balance - init_bal, 2)
            dd_pct = round((abs(floating) / balance) * 100.0, 2) if (balance > 0 and floating < 0) else 0.0

            lev = max(1, int(self.risk_config.leverage or 500))
            margin_used = round(sum((p.lot * 100.0 * p.open_price) / lev for p in positions), 2)
            free_margin = round(equity - margin_used, 2)
            margin_level_pct = round((equity / margin_used) * 100.0, 1) if margin_used > 0 else 0.0

        wins = sum(1 for c in closed if c.pnl > 0)
        win_rate = round((wins / len(closed)) * 100.0, 1) if closed else 0.0

        return {
            "symbol": "XAUUSD",
            "quote": quote,
            "config": self.risk_config.to_dict(),
            "engine_runtime": {
                "cycle_count": self.cycle_count,
                "last_cycle_at": self.last_cycle_at,
                "last_signal_summary": self.last_signal_summary,
                "auto_trading_enabled": self.risk_config.enabled,
            },
            "account": {
                "initial_balance": round(init_bal, 2),
                "balance": round(balance, 2),
                "equity": equity,
                "floating_pnl": floating,
                "realized_pnl": realized_pnl,
                "margin_used": margin_used,
                "free_margin": free_margin,
                "margin_level_pct": margin_level_pct,
                "leverage": lev,
                "drawdown_pct": dd_pct,
                "open_positions_count": len(positions),
                "total_open_lots": total_lots,
                "closed_trades_count": len(closed),
                "win_rate_pct": win_rate,
            },
            "open_positions": [p.to_dict(bid, ask) for p in positions],
            "closed_trades": [c.to_dict() for c in closed[:30]],
            "last_decision": self.last_decision,
            "decision_log": self.decision_log[-20:][::-1],
        }
