# -*- coding: utf-8 -*-
import os
import csv
import json
import time
from datetime import datetime
from src.config import SIGNAL_FILE, LOG_FILE, DATA_DIR, LOGS_DIR


class IPCBridge:
    @staticmethod
    def send_signal(signal_string: str, confidence: float, audit_info: dict = None):
        """Xuất Data Predict ra file TXT cho MQL5 đọc (CSV format: SIGNAL,CONFIDENCE,TIMESTAMP)"""
        now_ts = int(time.time())
        data = {
            "signal": signal_string,
            "confidence": round(confidence, 4),
            "timestamp": now_ts
        }
        if audit_info:
            data.update(audit_info)
        content = f"{signal_string},{confidence:.4f},{now_ts}"
        symbols = ["XAUUSD", "XAUUSDm", "GOLD"]

        # 1. Thử ghi vào thư mục chung của MetaQuotes Terminal
        written_primary = False
        try:
            target_dir = os.path.dirname(SIGNAL_FILE)
            os.makedirs(target_dir, exist_ok=True)
            for s in symbols:
                fpath = os.path.join(target_dir, f"vc_signal_{s}.txt")
                with open(fpath, 'w', encoding='utf-8') as f:
                    f.write(content)
            written_primary = True
        except Exception as e:
            # Ghi nhận cảnh báo và chuyển fallback sang local signals
            pass

        # 2. Luôn ghi bản sao vào thư mục local data/signals để lưu trữ và kiểm thử
        try:
            local_sig_dir = os.path.join(DATA_DIR, "signals")
            os.makedirs(local_sig_dir, exist_ok=True)
            for s in symbols:
                fpath = os.path.join(local_sig_dir, f"vc_signal_{s}.txt")
                with open(fpath, 'w', encoding='utf-8') as f:
                    f.write(content)
        except Exception as e:
            print(f"[IPC Bridge] Loi ghi local signal: {e}")

        # 3. Ghi log lịch sử hệ thống
        try:
            os.makedirs(os.path.dirname(LOG_FILE), exist_ok=True)
            with open(LOG_FILE, 'a', encoding='utf-8') as f:
                f.write(json.dumps(data, ensure_ascii=False) + "\n")
        except Exception as e:
            print(f"[IPC Bridge] Loi ghi Log: {e}")

        # 4. Ghi bảng đối chiếu thay đổi xu hướng (CSV dễ mở bằng Excel đối chiếu với MT5)
        if audit_info and audit_info.get("signal_changed"):
            try:
                os.makedirs(LOGS_DIR, exist_ok=True)
                audit_csv = os.path.join(LOGS_DIR, "signal_audit_log.csv")
                file_exists = os.path.exists(audit_csv)
                with open(audit_csv, 'a', newline='', encoding='utf-8-sig') as f:
                    writer = csv.writer(f)
                    if not file_exists:
                        writer.writerow([
                            "Timestamp", "Symbol", "Close_Price", "Prev_Signal", "New_Signal",
                            "Confidence", "DL_Buy", "DL_Sell", "DL_Hold",
                            "Pattern_Bias", "Sentiment", "RSI_14", "Reason"
                        ])
                    writer.writerow([
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        audit_info.get("symbol", ""),
                        audit_info.get("price", ""),
                        audit_info.get("prev_signal", ""),
                        audit_info.get("display_signal", signal_string),
                        f"{confidence:.4f}",
                        f"{audit_info.get('dl_buy', 0.0):.4f}",
                        f"{audit_info.get('dl_sell', 0.0):.4f}",
                        f"{audit_info.get('dl_hold', 0.0):.4f}",
                        f"{audit_info.get('pattern_bias', 0.0):+.2f}",
                        f"{audit_info.get('sentiment', 0.0):+.4f}",
                        f"{audit_info.get('rsi', 0.0):.2f}",
                        audit_info.get("reason", "")
                    ])
            except Exception as e:
                print(f"[IPC Bridge] Loi ghi Audit CSV: {e}")
