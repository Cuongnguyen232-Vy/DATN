# -*- coding: utf-8 -*-
"""
Module: Dynamic Multi-Provider LLM Analyst, Market Chat & Live Model Discovery
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)
"""

import json
import re
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import requests

from src.ai.providers import (
    DEFAULT_SYSTEM_PROMPT,
    ProviderEntry,
    ProviderRegistry,
    ProviderRegistryStore,
)
from src.core.logger import get_logger

logger = get_logger("ai.llm_analyst")


class LLMAnalyst:
    """Dynamic user-configured AI Provider executor, model fetcher, and XAU/USD market chat analyst."""

    def __init__(self, store: Optional[ProviderRegistryStore] = None):
        self.store = store or ProviderRegistryStore()
        self.registry: ProviderRegistry = self.store.load()
        self.last_analysis: Optional[Dict[str, Any]] = None
        self.chat_history: List[Dict[str, Any]] = []

    def reload(self) -> ProviderRegistry:
        self.registry = self.store.load()
        return self.registry

    @property
    def active_provider(self) -> Optional[ProviderEntry]:
        return self.registry.get_active()

    def get_public_state(self) -> Dict[str, Any]:
        self.reload()
        out = self.registry.to_public_dict()
        out["last_analysis"] = self.last_analysis
        out["chat_history"] = self.chat_history[-20:]
        return out

    def _resolve_runtime_entry(
        self,
        provider_id: Optional[str] = None,
        api_format: Optional[str] = None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        timeout_seconds: int = 25,
    ) -> ProviderEntry:
        self.reload()
        saved = self.registry.get_provider(provider_id) if provider_id else self.registry.get_active()

        eff_format = (api_format or (saved.api_format if saved else "openai_compatible")).strip().lower()
        eff_url = (base_url if base_url is not None and base_url.strip() else (saved.base_url if saved else "")).strip()
        eff_key = (api_key if api_key is not None and api_key.strip() else (saved.api_key if saved else "")).strip()
        eff_model = (model if model is not None and model.strip() else (saved.active_model if saved else "")).strip()
        eff_name = saved.name if saved else eff_format

        return ProviderEntry(
            id=saved.id if saved else "draft",
            name=eff_name,
            api_format=eff_format,
            base_url=eff_url,
            api_key=eff_key,
            active_model=eff_model,
            temperature=saved.temperature if saved else 0.2,
            max_tokens=saved.max_tokens if saved else 800,
            timeout_seconds=timeout_seconds,
            ensemble_weight=saved.ensemble_weight if saved else 0.20,
            system_prompt=saved.system_prompt if saved else DEFAULT_SYSTEM_PROMPT,
        )

    # ------------------------------------------------------------------
    # Live Model Discovery (GET /models or /api/tags)
    # ------------------------------------------------------------------
    def fetch_models(
        self,
        provider_id: Optional[str] = None,
        api_format: Optional[str] = None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
    ) -> Dict[str, Any]:
        entry = self._resolve_runtime_entry(
            provider_id=provider_id,
            api_format=api_format,
            base_url=base_url,
            api_key=api_key,
            timeout_seconds=15,
        )
        url_root = entry.resolved_base_url()
        if not url_root:
            return {"ok": False, "models": [], "message": "Base URL không được để trống."}

        t0 = time.perf_counter()
        try:
            models: List[str] = []

            if entry.api_format == "gemini":
                if not entry.api_key:
                    return {"ok": False, "models": [], "message": "Google Gemini yêu cầu API Key để tải danh sách model."}
                resp = requests.get(f"{url_root}/models", params={"key": entry.api_key, "pageSize": 100}, timeout=15)
                if resp.status_code != 200:
                    return {"ok": False, "models": [], "message": f"Gemini HTTP {resp.status_code}: {resp.text[:220]}"}
                for m in resp.json().get("models", []):
                    methods = m.get("supportedGenerationMethods", [])
                    if not methods or "generateContent" in methods:
                        mid = str(m.get("name", "")).replace("models/", "").strip()
                        if mid:
                            models.append(mid)

            elif entry.api_format == "anthropic":
                if not entry.api_key:
                    return {"ok": False, "models": [], "message": "Anthropic yêu cầu API Key để tải danh sách model."}
                resp = requests.get(
                    f"{url_root}/models",
                    headers={"x-api-key": entry.api_key, "anthropic-version": "2023-06-01"},
                    timeout=15,
                )
                if resp.status_code != 200:
                    return {"ok": False, "models": [], "message": f"Anthropic HTTP {resp.status_code}: {resp.text[:220]}"}
                for m in resp.json().get("data", []):
                    mid = str(m.get("id", "")).strip()
                    if mid:
                        models.append(mid)

            elif entry.api_format == "ollama":
                resp = requests.get(f"{url_root}/api/tags", timeout=10)
                if resp.status_code != 200:
                    return {"ok": False, "models": [], "message": f"Ollama HTTP {resp.status_code}: {resp.text[:220]}"}
                for m in resp.json().get("models", []):
                    mid = str(m.get("name") or m.get("model") or "").strip()
                    if mid:
                        models.append(mid)

            else:  # openai_compatible
                headers = {"Content-Type": "application/json"}
                if entry.api_key:
                    headers["Authorization"] = f"Bearer {entry.api_key}"
                resp = requests.get(f"{url_root}/models", headers=headers, timeout=15)
                if resp.status_code != 200:
                    return {"ok": False, "models": [], "message": f"HTTP {resp.status_code}: {resp.text[:220]}"}
                body = resp.json()
                raw_list = body.get("data") if isinstance(body, dict) else body
                if isinstance(raw_list, list):
                    for m in raw_list:
                        mid = str(m.get("id") if isinstance(m, dict) else m).strip()
                        if mid:
                            models.append(mid)

            models = sorted(list(dict.fromkeys(models)))
            latency = round((time.perf_counter() - t0) * 1000.0, 1)

            if provider_id and self.registry.get_provider(provider_id) and models:
                saved = self.registry.get_provider(provider_id)
                merged = list(dict.fromkeys((saved.models or []) + models))
                self.store.upsert_provider({
                    "id": saved.id,
                    "name": saved.name,
                    "api_format": saved.api_format,
                    "models": merged,
                    "active_model": saved.active_model or models[0],
                })
                self.reload()

            return {
                "ok": True,
                "count": len(models),
                "models": models,
                "latency_ms": latency,
                "message": f"Đã tải thành công {len(models)} model từ {url_root} ({latency:.0f}ms).",
            }
        except Exception as e:
            return {
                "ok": False,
                "count": 0,
                "models": [],
                "latency_ms": 0.0,
                "message": f"Không thể tải danh sách model từ {url_root}: {e}",
            }

    # ------------------------------------------------------------------
    # Low-Level Chat Completion Transport
    # ------------------------------------------------------------------
    @staticmethod
    def _clean_model_text(text: str) -> str:
        """Strip <think>...</think> reasoning tags so users only ever see the final answer."""
        if not text:
            return ""
        cleaned = re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL | re.IGNORECASE)
        # Also remove unclosed trailing <think> blocks if truncated
        cleaned = re.sub(r"<think>.*$", "", cleaned, flags=re.DOTALL | re.IGNORECASE)
        return cleaned.strip()

    def _invoke(self, entry: ProviderEntry, system_prompt: str, user_prompt: str) -> Tuple[str, float]:
        url_root = entry.resolved_base_url()
        if not url_root:
            raise ValueError("Chưa có Base URL cho provider.")
        if not entry.active_model:
            raise ValueError("Chưa chọn hoặc nhập Model ID.")
        if entry.api_format in ("gemini", "anthropic") and not entry.api_key:
            raise ValueError(f"Provider '{entry.name}' yêu cầu API Key.")

        timeout = max(15, int(entry.timeout_seconds))
        # Ensure enough output budget for reasoning models (DeepSeek/Gemini-thinking/o-series)
        eff_max_tokens = max(2400, int(entry.max_tokens or 700))
        t0 = time.perf_counter()

        if entry.api_format == "gemini":
            url = f"{url_root}/models/{entry.active_model}:generateContent"
            payload = {
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
                "generationConfig": {
                    "temperature": float(entry.temperature),
                    "maxOutputTokens": eff_max_tokens,
                },
            }
            resp = requests.post(url, params={"key": entry.api_key}, json=payload, timeout=timeout)
            if resp.status_code != 200:
                raise RuntimeError(f"Gemini HTTP {resp.status_code}: {resp.text[:240]}")
            candidates = resp.json().get("candidates") or []
            if not candidates:
                raise RuntimeError("Gemini returned empty candidates.")
            parts = candidates[0].get("content", {}).get("parts", [])
            # Skip Gemini thought parts (`thought: True`)
            text = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            return self._clean_model_text(text), round((time.perf_counter() - t0) * 1000.0, 1)

        if entry.api_format == "anthropic":
            url = f"{url_root}/messages"
            headers = {
                "x-api-key": entry.api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            }
            payload = {
                "model": entry.active_model,
                "max_tokens": eff_max_tokens,
                "temperature": float(entry.temperature),
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            if resp.status_code != 200:
                raise RuntimeError(f"Anthropic HTTP {resp.status_code}: {resp.text[:240]}")
            blocks = resp.json().get("content") or []
            text = "".join(b.get("text", "") for b in blocks if b.get("type") == "text").strip()
            return self._clean_model_text(text), round((time.perf_counter() - t0) * 1000.0, 1)

        if entry.api_format == "ollama":
            url = f"{url_root}/api/chat"
            payload = {
                "model": entry.active_model,
                "stream": False,
                "options": {"temperature": float(entry.temperature)},
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            resp = requests.post(url, json=payload, timeout=timeout)
            if resp.status_code != 200:
                raise RuntimeError(f"Ollama HTTP {resp.status_code}: {resp.text[:240]}")
            text = str(resp.json().get("message", {}).get("content", "")).strip()
            return self._clean_model_text(text), round((time.perf_counter() - t0) * 1000.0, 1)

        # OpenAI-Compatible (/chat/completions) — supports reasoning models cleanly
        url = f"{url_root}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if entry.api_key:
            headers["Authorization"] = f"Bearer {entry.api_key}"

        for attempt_tokens in (eff_max_tokens, 4096):
            payload = {
                "model": entry.active_model,
                "temperature": float(entry.temperature),
                "max_tokens": attempt_tokens,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
            }
            resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:240]}")
            choices = resp.json().get("choices") or []
            if not choices:
                raise RuntimeError("Provider returned empty choices.")
            msg = choices[0].get("message") or {}
            finish = str(choices[0].get("finish_reason") or "").lower()
            content = self._clean_model_text(str(msg.get("content") or ""))
            if content:
                return content, round((time.perf_counter() - t0) * 1000.0, 1)
            # If reasoning_content exhausted max_tokens before final content, retry once with 4096 tokens
            if finish == "length" and attempt_tokens < 4096:
                continue
            break

        raise RuntimeError(
            "Model reasoning đã dùng hết token cho suy nghĩ nội bộ mà chưa xuất câu trả lời cuối "
            "(hãy thử model non-reasoning hoặc tăng max_tokens)."
        )

    # ------------------------------------------------------------------
    # Live Test Connection
    # ------------------------------------------------------------------
    def test_connection(
        self,
        provider_id: Optional[str] = None,
        api_format: Optional[str] = None,
        base_url: Optional[str] = None,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
    ) -> Dict[str, Any]:
        entry = self._resolve_runtime_entry(
            provider_id=provider_id,
            api_format=api_format,
            base_url=base_url,
            api_key=api_key,
            model=model,
            timeout_seconds=20,
        )
        if not entry.active_model:
            return {
                "ok": False,
                "provider": entry.name,
                "model": "",
                "latency_ms": 0.0,
                "message": "Vui lòng Load Models hoặc tự nhập Model ID trước khi Test Connect.",
            }
        try:
            reply, latency = self._invoke(
                entry,
                "You are a connectivity checker.",
                "Reply with exactly: VQUANT_CONNECTED",
            )
            return {
                "ok": True,
                "provider": entry.name,
                "model": entry.active_model,
                "latency_ms": latency,
                "message": f"Kết nối thành công tới {entry.name} / {entry.active_model} ({latency:.0f}ms).",
                "reply_preview": reply[:120],
            }
        except Exception as e:
            return {
                "ok": False,
                "provider": entry.name,
                "model": entry.active_model,
                "latency_ms": 0.0,
                "message": f"Kết nối thất bại ({entry.name} / {entry.active_model}): {e}",
            }

    # ------------------------------------------------------------------
    # Market Analysis & Interactive Market Chat
    # ------------------------------------------------------------------
    @staticmethod
    def _extract_json(raw_text: str) -> Optional[Dict[str, Any]]:
        if not raw_text:
            return None
        cleaned = raw_text.strip()
        fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.DOTALL)
        if fenced:
            cleaned = fenced.group(1)
        else:
            s, e = cleaned.find("{"), cleaned.rfind("}")
            if s != -1 and e != -1 and e > s:
                cleaned = cleaned[s : e + 1]
        try:
            obj = json.loads(cleaned)
            return obj if isinstance(obj, dict) else None
        except Exception:
            return None

    @staticmethod
    def _normalize_payload(raw: Dict[str, Any]) -> Dict[str, Any]:
        """Ensure consistent field aliases so both backend & frontend render reliably."""
        direction = str(raw.get("direction") or raw.get("bias") or "NEUTRAL").upper()
        if direction not in ("BUY", "SELL", "NEUTRAL"):
            direction = "NEUTRAL"
        summary_vi = str(raw.get("summary_vi") or raw.get("summary") or "").strip()
        support = round(float(raw.get("support", raw.get("key_support", 0.0)) or 0.0), 2)
        resistance = round(float(raw.get("resistance", raw.get("key_resistance", 0.0)) or 0.0), 2)
        risk_note = str(raw.get("risk_note") or "").strip()
        key_factors = raw.get("key_factors")
        if not isinstance(key_factors, list):
            key_factors = [risk_note] if risk_note else []

        out = dict(raw)
        out["direction"] = direction
        out["bias"] = direction
        out["summary_vi"] = summary_vi
        out["summary"] = summary_vi
        out["support"] = support
        out["key_support"] = support
        out["resistance"] = resistance
        out["key_resistance"] = resistance
        out["risk_note"] = risk_note
        out["key_factors"] = key_factors
        return out

    @classmethod
    def _local_quant_commentary(
        cls, ctx: Dict[str, Any], custom_question: Optional[str] = None
    ) -> Dict[str, Any]:
        price = float(ctx.get("price", 0.0))
        st_dir = str(ctx.get("supertrend_direction", "BULLISH")).upper()
        st_val = float(ctx.get("supertrend_value", price))
        rsi = float(ctx.get("rsi", 50.0))
        ema_spread = float(ctx.get("ema_spread_pct", 0.0))
        prob_buy = float(ctx.get("prob_buy", 0.33))
        prob_sell = float(ctx.get("prob_sell", 0.33))
        sent = float(ctx.get("sentiment", 0.0))
        atr = max(2.0, float(ctx.get("atr_usd", 12.0)))

        score = (0.45 if st_dir == "BULLISH" else -0.45) + (0.25 if ema_spread >= 0 else -0.25)
        score += max(-0.20, min(0.20, prob_buy - prob_sell)) + max(-0.15, min(0.15, sent * 0.25))
        score = round(max(-1.0, min(1.0, score)), 3)
        direction = "BUY" if score >= 0.20 else ("SELL" if score <= -0.20 else "NEUTRAL")
        conf = round(min(0.95, 0.52 + abs(score) * 0.43), 3)

        support = round(min(st_val, price - atr * 1.1) if st_dir == "BULLISH" else price - atr * 1.5, 2)
        resistance = round(max(st_val, price + atr * 1.1) if st_dir == "BEARISH" else price + atr * 1.5, 2)
        sl_suggest = round(price - atr * 1.4 if direction == "BUY" else price + atr * 1.4, 2)
        tp_suggest = round(price + atr * 2.4 if direction == "BUY" else price - atr * 2.4, 2)

        trend_vi = "TĂNG (Bullish)" if st_dir == "BULLISH" else "GIẢM (Bearish)"
        rsi_note = "quá mua (>70)" if rsi >= 70 else ("quá bán (<30)" if rsi <= 30 else "trung tính")
        summary = (
            f"XAU/USD tại ${price:.2f} đang nằm trong xu hướng SuperTrend {trend_vi} (ngưỡng đảo chiều ${st_val:.2f}). "
            f"RSI(14)={rsi:.1f} ({rsi_note}), chênh lệch EMA20/50={ema_spread:+.2f}%, xác suất ML BUY/SELL={prob_buy*100:.1f}%/{prob_sell*100:.1f}%. "
            f"Đề xuất định lượng: {direction} quanh ${price:.2f} | SL tham khảo ${sl_suggest:.2f} | TP tham khảo ${tp_suggest:.2f}."
        )
        if custom_question:
            summary = (
                f"[Trả lời câu hỏi: \"{custom_question}\"] " + summary
                + " (Lưu ý: Hiện chưa kích hoạt External LLM Provider trong tab AI Providers nên đang trả lời bằng Local Quant Engine.)"
            )

        key_factors = [
            f"SuperTrend: {st_dir} (ngưỡng đảo chiều ${st_val:.2f})",
            f"Động lượng: RSI(14)={rsi:.1f}, EMA20/50={ema_spread:+.2f}%, Sentiment={sent:+.2f}",
            f"Kế hoạch tham khảo ({direction}): Entry ~${price:.2f} | SL ${sl_suggest:.2f} | TP ${tp_suggest:.2f} (ATR ~${atr:.2f})",
        ]

        return cls._normalize_payload({
            "provider": "Local Quant Engine",
            "model": "vquant-supertrend-ml",
            "direction": direction,
            "confidence": conf,
            "score": score,
            "summary_vi": summary,
            "support": support,
            "resistance": resistance,
            "risk_note": f"Biên độ ATR ~${atr:.2f}/nến. Đặt SL ngoài ngưỡng SuperTrend (${st_val:.2f}).",
            "key_factors": key_factors,
            "latency_ms": 0.4,
            "used_external_llm": False,
            "question": custom_question or "",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        })

    def _record_chat(self, question: Optional[str], res: Dict[str, Any]) -> None:
        if not question:
            return
        self.chat_history.append({
            "time": res.get("timestamp", datetime.now().strftime("%H:%M:%S")),
            "question": question,
            "answer": res.get("summary_vi", ""),
            "direction": res.get("direction", "NEUTRAL"),
            "confidence": res.get("confidence", 0.5),
            "support": res.get("support", 0.0),
            "resistance": res.get("resistance", 0.0),
            "risk_note": res.get("risk_note", ""),
            "provider": res.get("provider", "Local Quant"),
            "model": res.get("model", ""),
            "latency_ms": res.get("latency_ms", 0.0),
            "used_external_llm": res.get("used_external_llm", False),
            "fallback_notice": res.get("fallback_notice", ""),
        })
        if len(self.chat_history) > 30:
            self.chat_history = self.chat_history[-30:]

    def analyze_market(
        self,
        market_context: Dict[str, Any],
        custom_question: Optional[str] = None,
    ) -> Dict[str, Any]:
        self.reload()
        entry = self.active_provider
        if entry is None or not entry.active_model:
            res = self._local_quant_commentary(market_context, custom_question)
            self.last_analysis = res
            self._record_chat(custom_question, res)
            return res

        prompt = (
            "Phân tích dữ liệu XAU/USD sau và trả về DUY NHẤT 1 JSON object hợp lệ với các key:\n"
            '{"direction": "BUY"|"SELL"|"NEUTRAL", "confidence": 0.0-1.0, "score": -1.0..1.0, '
            '"support": number, "resistance": number, "summary_vi": "nhận định tiếng Việt rõ ràng, súc tích", '
            '"risk_note": "lưu ý SL/TP & rủi ro 1-2 câu", "key_factors": ["yếu tố 1", "yếu tố 2", "yếu tố 3"]}\n\n'
            f"Dữ liệu thời gian thực XAU/USD:\n{json.dumps(market_context, ensure_ascii=False, indent=2)}"
        )
        if custom_question:
            prompt += f"\n\nCâu hỏi của trader (BẮT BUỘC trả lời trực tiếp, cụ thể trong summary_vi): {custom_question}"

        try:
            raw_text, latency = self._invoke(entry, entry.system_prompt or DEFAULT_SYSTEM_PROMPT, prompt)
            parsed = self._extract_json(raw_text)
            if parsed:
                res = self._normalize_payload({
                    "provider": entry.name,
                    "model": entry.active_model,
                    "direction": str(parsed.get("direction", "NEUTRAL")).upper(),
                    "confidence": round(max(0.0, min(1.0, float(parsed.get("confidence", 0.65)))), 3),
                    "score": round(max(-1.0, min(1.0, float(parsed.get("score", 0.0)))), 3),
                    "summary_vi": str(parsed.get("summary_vi") or parsed.get("summary") or raw_text[:700]),
                    "support": float(parsed.get("support", market_context.get("price", 0.0) - 15.0)),
                    "resistance": float(parsed.get("resistance", market_context.get("price", 0.0) + 15.0)),
                    "risk_note": str(parsed.get("risk_note", "Quản lý rủi ro theo ATR.")),
                    "key_factors": parsed.get("key_factors") if isinstance(parsed.get("key_factors"), list) else [],
                    "latency_ms": latency,
                    "used_external_llm": True,
                    "question": custom_question or "",
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                })
            else:
                # Model replied in free-form Vietnamese/text — show the actual reply cleanly!
                res = self._local_quant_commentary(market_context, custom_question)
                res["provider"] = entry.name
                res["model"] = entry.active_model
                res["summary_vi"] = raw_text[:1200]
                res["summary"] = raw_text[:1200]
                res["latency_ms"] = latency
                res["used_external_llm"] = True
            self.last_analysis = res
            self._record_chat(custom_question, res)
            return res
        except Exception as e:
            logger.warning("LLM invoke failed (%s/%s): %s — fallback to Local Quant.", entry.name, entry.active_model, e)
            res = self._local_quant_commentary(market_context, custom_question)
            res["fallback_notice"] = f"Không gọi được {entry.name}/{entry.active_model}: {e}"
            self.last_analysis = res
            self._record_chat(custom_question, res)
            return res
