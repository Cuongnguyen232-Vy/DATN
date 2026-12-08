# -*- coding: utf-8 -*-
"""
Module: Dynamic Multi-Provider AI Registry (100% SQLite-Backed)
Author: Nguyễn Mạnh Cường_B22DCCN099
Project: VQuant Quantitative Trading System (XAU/USD Only)
"""

import json
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional

from src.core.logger import get_logger
from src.db.database import Database, db

logger = get_logger("ai.providers")

SUPPORTED_PROTOCOLS = {
    "openai_compatible": {
        "label": "OpenAI-Compatible (/v1/chat/completions)",
        "default_base_url": "https://api.openai.com/v1",
        "models_endpoint": "/models",
        "hint": "OpenAI, OpenRouter, DeepSeek, Groq, LM Studio, vLLM, OneAPI/NewAPI proxies.",
    },
    "gemini": {
        "label": "Google Gemini Native API",
        "default_base_url": "https://generativelanguage.googleapis.com/v1beta",
        "models_endpoint": "/models",
        "hint": "Google AI Studio Gemini REST API.",
    },
    "anthropic": {
        "label": "Anthropic Claude Messages API",
        "default_base_url": "https://api.anthropic.com/v1",
        "models_endpoint": "/models",
        "hint": "Anthropic /v1/messages & /v1/models API.",
    },
    "ollama": {
        "label": "Ollama Local API",
        "default_base_url": "http://127.0.0.1:11434",
        "models_endpoint": "/api/tags",
        "hint": "Local Ollama server (no API key needed).",
    },
}

DEFAULT_SYSTEM_PROMPT = (
    "Bạn là chuyên gia phân tích định lượng chuyên biệt cho Vàng giao ngay (XAU/USD). "
    "Dựa trên dữ liệu nến, SuperTrend, RSI, EMA, MACD, ATR, mẫu hình KNN và tin tức vĩ mô USD, "
    "hãy đưa ra nhận định khách quan, thực tế bằng tiếng Việt theo đúng cấu trúc JSON yêu cầu."
)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower().strip()).strip("-")
    return slug or f"provider-{uuid.uuid4().hex[:6]}"


@dataclass
class ProviderEntry:
    """Single user-configured AI provider record persisted in SQLite."""
    id: str
    name: str
    api_format: str = "openai_compatible"
    base_url: str = ""
    api_key: str = ""
    models: List[str] = field(default_factory=list)
    active_model: str = ""
    temperature: float = 0.2
    max_tokens: int = 700
    timeout_seconds: int = 25
    ensemble_weight: float = 0.20
    system_prompt: str = DEFAULT_SYSTEM_PROMPT

    def resolved_base_url(self) -> str:
        if self.base_url.strip():
            return self.base_url.strip().rstrip("/")
        proto = SUPPORTED_PROTOCOLS.get(self.api_format, {})
        return str(proto.get("default_base_url", "")).rstrip("/")

    def masked_api_key(self) -> str:
        k = self.api_key.strip()
        if not k:
            return ""
        if len(k) <= 8:
            return "*" * len(k)
        return f"{k[:4]}{'*' * min(16, len(k) - 8)}{k[-4:]}"

    def to_public_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["api_key"] = ""
        d["has_api_key"] = bool(self.api_key.strip())
        d["api_key_masked"] = self.masked_api_key()
        d["resolved_base_url"] = self.resolved_base_url()
        return d

    def to_storage_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any]) -> "ProviderEntry":
        valid = {k: v for k, v in payload.items() if k in cls.__dataclass_fields__}
        if "models" in valid and isinstance(valid["models"], list):
            valid["models"] = list(dict.fromkeys(str(m).strip() for m in valid["models"] if str(m).strip()))
        return cls(**valid)


@dataclass
class ProviderRegistry:
    enabled: bool = True
    active_provider_id: Optional[str] = None
    providers: List[ProviderEntry] = field(default_factory=list)

    def get_provider(self, provider_id: Optional[str]) -> Optional[ProviderEntry]:
        if not provider_id:
            return None
        for p in self.providers:
            if p.id == provider_id:
                return p
        return None

    def get_active(self) -> Optional[ProviderEntry]:
        if not self.enabled:
            return None
        return self.get_provider(self.active_provider_id)

    def to_public_dict(self) -> Dict[str, Any]:
        active = self.get_provider(self.active_provider_id)
        return {
            "enabled": self.enabled,
            "active_provider_id": self.active_provider_id,
            "active_provider": active.to_public_dict() if active else None,
            "providers": [p.to_public_dict() for p in self.providers],
            "protocols": SUPPORTED_PROTOCOLS,
        }


class ProviderRegistryStore:
    """SQLite-backed storage for user-defined AI providers (zero .env / JSON clutter)."""

    def __init__(self, database: Database = db):
        self.db = database

    def load(self) -> ProviderRegistry:
        enabled = bool(self.db.get_setting("ai_providers_enabled", True))
        active_id: Optional[str] = None
        entries: List[ProviderEntry] = []

        with self.db.connect() as conn:
            rows = conn.execute("SELECT * FROM ai_providers ORDER BY created_at ASC").fetchall()
            for r in rows:
                d = dict(r)
                try:
                    models = json.loads(d.pop("models_json", "[]"))
                except Exception:
                    models = []
                is_act = bool(d.pop("is_active", 0))
                d.pop("created_at", None)
                d["models"] = models
                entry = ProviderEntry.from_dict(d)
                entries.append(entry)
                if is_act:
                    active_id = entry.id

        return ProviderRegistry(enabled=enabled, active_provider_id=active_id, providers=entries)

    def upsert_provider(self, payload: Dict[str, Any], set_active: bool = False) -> ProviderEntry:
        reg = self.load()
        api_format = str(payload.get("api_format", "openai_compatible")).strip().lower()
        if api_format not in SUPPORTED_PROTOCOLS:
            raise ValueError(f"Unsupported api_format '{api_format}'.")

        name = str(payload.get("name", "")).strip()
        if not name:
            raise ValueError("Provider name cannot be empty.")

        pid = str(payload.get("id") or "").strip()
        existing = reg.get_provider(pid) if pid else None
        if existing:
            data = existing.to_storage_dict()
        else:
            base_slug = _slugify(name)
            existing_ids = {p.id for p in reg.providers}
            pid = base_slug if base_slug not in existing_ids else f"{base_slug}-{uuid.uuid4().hex[:4]}"
            data = ProviderEntry(id=pid, name=name, api_format=api_format).to_storage_dict()

        if payload.get("clear_api_key"):
            data["api_key"] = ""
        elif payload.get("api_key") and str(payload["api_key"]).strip():
            data["api_key"] = str(payload["api_key"]).strip()

        for k in (
            "name", "api_format", "base_url", "models", "active_model",
            "temperature", "max_tokens", "timeout_seconds", "ensemble_weight", "system_prompt",
        ):
            if k in payload and payload[k] is not None:
                data[k] = payload[k]

        active_m = str(data.get("active_model", "")).strip()
        models_list = [str(m).strip() for m in (data.get("models") or []) if str(m).strip()]
        if active_m and active_m not in models_list:
            models_list.insert(0, active_m)
        elif not active_m and models_list:
            active_m = models_list[0]
        data["models"] = list(dict.fromkeys(models_list))
        data["active_model"] = active_m

        entry = ProviderEntry.from_dict(data)
        make_active = 1 if (set_active or not reg.active_provider_id) else (1 if reg.active_provider_id == entry.id else 0)

        with self.db.connect() as conn:
            if make_active:
                conn.execute("UPDATE ai_providers SET is_active = 0")
            if existing:
                conn.execute(
                    """
                    UPDATE ai_providers
                    SET name=?, api_format=?, base_url=?, api_key=?, models_json=?, active_model=?,
                        temperature=?, max_tokens=?, timeout_seconds=?, ensemble_weight=?, system_prompt=?, is_active=?
                    WHERE id=?
                    """,
                    (
                        entry.name, entry.api_format, entry.base_url, entry.api_key,
                        json.dumps(entry.models, ensure_ascii=False), entry.active_model,
                        entry.temperature, entry.max_tokens, entry.timeout_seconds,
                        entry.ensemble_weight, entry.system_prompt, make_active, entry.id,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO ai_providers (
                        id, name, api_format, base_url, api_key, models_json, active_model,
                        temperature, max_tokens, timeout_seconds, ensemble_weight, system_prompt, is_active, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        entry.id, entry.name, entry.api_format, entry.base_url, entry.api_key,
                        json.dumps(entry.models, ensure_ascii=False), entry.active_model,
                        entry.temperature, entry.max_tokens, entry.timeout_seconds,
                        entry.ensemble_weight, entry.system_prompt, make_active,
                        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    ),
                )
        return entry

    def delete_provider(self, provider_id: str) -> bool:
        with self.db.connect() as conn:
            cur = conn.execute("DELETE FROM ai_providers WHERE id = ?", (provider_id,))
            return cur.rowcount > 0

    def set_active(self, provider_id: Optional[str], enabled: Optional[bool] = None) -> ProviderRegistry:
        if enabled is not None:
            self.db.set_setting("ai_providers_enabled", bool(enabled))
        if provider_id is not None:
            with self.db.connect() as conn:
                if provider_id == "":
                    conn.execute("UPDATE ai_providers SET is_active = 0")
                else:
                    exists = conn.execute("SELECT id FROM ai_providers WHERE id = ?", (provider_id,)).fetchone()
                    if not exists:
                        raise ValueError(f"Provider '{provider_id}' not found.")
                    conn.execute("UPDATE ai_providers SET is_active = 0")
                    conn.execute("UPDATE ai_providers SET is_active = 1 WHERE id = ?", (provider_id,))
        return self.load()
