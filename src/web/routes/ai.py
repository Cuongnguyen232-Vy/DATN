# -*- coding: utf-8 -*-
"""AI Model Status, Dynamic Provider CRUD, Live Model Loader, Test Connect & Benchmark API."""

import os
import threading
from typing import Any, Dict, List, Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from src.config import DATA_DIR
from src.data.features import FeatureEngine
from src.models.gru_model import HAS_TF
from src.web.deps import get_current_user, require_admin
from src.web.state import portal_state

router = APIRouter(
    prefix="/api/ai",
    tags=["ai"],
    dependencies=[Depends(get_current_user)],
)


class TrainRequest(BaseModel):
    prefer_dl: bool = True
    epochs: int = 35


class ProviderUpsertRequest(BaseModel):
    id: Optional[str] = None
    name: str
    api_format: str = "openai_compatible"
    base_url: str = ""
    api_key: Optional[str] = None
    clear_api_key: bool = False
    models: List[str] = Field(default_factory=list)
    active_model: str = ""
    temperature: float = Field(0.2, ge=0.0, le=1.5)
    max_tokens: int = Field(700, ge=100, le=8192)
    timeout_seconds: int = Field(25, ge=5, le=120)
    ensemble_weight: float = Field(0.20, ge=0.0, le=0.5)
    system_prompt: Optional[str] = None
    set_active: bool = True


class ActiveProviderRequest(BaseModel):
    provider_id: Optional[str] = None
    enabled: Optional[bool] = None


class FetchModelsRequest(BaseModel):
    provider_id: Optional[str] = None
    api_format: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None


class TestConnectionRequest(BaseModel):
    provider_id: Optional[str] = None
    api_format: Optional[str] = None
    base_url: Optional[str] = None
    api_key: Optional[str] = None
    model: Optional[str] = None


class AnalyzeRequest(BaseModel):
    question: Optional[str] = None


@router.get("/status")
def ai_status() -> Dict[str, Any]:
    eng = portal_state.ai_engine
    active_p = eng.llm_analyst.active_provider
    return {
        "model_loaded": eng.model is not None,
        "model_backend": eng.model_backend,
        "tensorflow_available": HAS_TF,
        "is_training": portal_state.is_training,
        "is_benchmarking": getattr(portal_state, "is_benchmarking", False),
        "last_train_error": portal_state.last_train_error,
        "feature_count": len(eng.feature_columns),
        "feature_columns": eng.feature_columns,
        "stationary_spec": FeatureEngine.FEATURE_COLUMNS,
        "metadata": eng.metadata,
        "pattern_db_size": len(eng.pattern_matcher.patterns) if eng.pattern_matcher else 0,
        "nlp_engine": eng.nlp_analyzer.model_name,
        "supertrend": eng.last_supertrend,
        "provider_summary": active_p.to_public_dict() if active_p else None,
    }


# ----------------------------------------------------------------------
# Dynamic AI Provider CRUD + Live Model Discovery + Test Connect
# ----------------------------------------------------------------------
@router.get("/providers")
def list_providers() -> Dict[str, Any]:
    return portal_state.ai_engine.llm_analyst.get_public_state()


@router.post("/providers", dependencies=[Depends(require_admin)])
def upsert_provider(req: ProviderUpsertRequest) -> Dict[str, Any]:
    analyst = portal_state.ai_engine.llm_analyst
    payload = req.model_dump()
    set_active = bool(payload.pop("set_active", True))
    try:
        saved = analyst.store.upsert_provider(payload, set_active=set_active)
        analyst.reload()
        return {
            "provider": saved.to_public_dict(),
            "state": analyst.get_public_state(),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/providers/{provider_id}", dependencies=[Depends(require_admin)])
def delete_provider(provider_id: str) -> Dict[str, Any]:
    analyst = portal_state.ai_engine.llm_analyst
    deleted = analyst.store.delete_provider(provider_id)
    if not deleted:
        raise HTTPException(status_code=404, detail=f"Provider '{provider_id}' not found.")
    analyst.reload()
    return {"deleted": True, "state": analyst.get_public_state()}


@router.post("/providers/active", dependencies=[Depends(require_admin)])
def set_active_provider(req: ActiveProviderRequest) -> Dict[str, Any]:
    analyst = portal_state.ai_engine.llm_analyst
    try:
        analyst.store.set_active(req.provider_id, enabled=req.enabled)
        analyst.reload()
        return analyst.get_public_state()
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/providers/models", dependencies=[Depends(require_admin)])
def fetch_provider_models(req: FetchModelsRequest) -> Dict[str, Any]:
    """Dynamically query provider's /models or /api/tags endpoint."""
    return portal_state.ai_engine.llm_analyst.fetch_models(
        provider_id=req.provider_id,
        api_format=req.api_format,
        base_url=req.base_url,
        api_key=req.api_key,
    )


@router.post("/providers/test", dependencies=[Depends(require_admin)])
def test_provider_connection(req: TestConnectionRequest) -> Dict[str, Any]:
    """Live test connection against saved or draft provider & model."""
    return portal_state.ai_engine.llm_analyst.test_connection(
        provider_id=req.provider_id,
        api_format=req.api_format,
        base_url=req.base_url,
        api_key=req.api_key,
        model=req.model,
    )


@router.post("/analyze", dependencies=[Depends(require_admin)])
def run_llm_market_analysis(req: AnalyzeRequest) -> Dict[str, Any]:
    analysis = portal_state.ai_engine.run_llm_analysis(custom_question=req.question)
    pred = portal_state.ai_engine.predict(dispatch_ipc=False)
    return {
        "analysis": analysis,
        "prediction": pred,
        "chat_history": portal_state.ai_engine.llm_analyst.chat_history[-20:],
    }


@router.get("/chat-history")
def get_ai_chat_history() -> Dict[str, Any]:
    analyst = portal_state.ai_engine.llm_analyst
    return {
        "last_analysis": analyst.last_analysis,
        "chat_history": analyst.chat_history[-20:],
    }


@router.post("/predict", dependencies=[Depends(require_admin)])
def trigger_prediction() -> Dict[str, Any]:
    res = portal_state.ai_engine.predict(dispatch_ipc=False)
    return {"status": "ok" if res else "error", "prediction": res}


@router.post("/train", dependencies=[Depends(require_admin)])
def trigger_training(req: TrainRequest) -> Dict[str, Any]:
    if portal_state.is_training:
        return {"status": "already_running", "message": "Model training is already in progress."}

    def _run():
        portal_state.is_training = True
        portal_state.last_train_error = ""
        try:
            portal_state.ai_engine.train_model(prefer_dl=req.prefer_dl, epochs=req.epochs)
            portal_state.ai_engine.predict(dispatch_ipc=False)
        except Exception as e:
            portal_state.last_train_error = str(e)
        finally:
            portal_state.is_training = False

    threading.Thread(target=_run, name="VQuant-ModelTrainer", daemon=True).start()
    return {"status": "started", "message": "Leakage-free model training started in background."}


@router.get("/benchmark")
def get_benchmark_results() -> Dict[str, Any]:
    csv_path = os.path.join(DATA_DIR, "model_benchmark_results.csv")
    rows = []
    if os.path.exists(csv_path):
        try:
            df = pd.read_csv(csv_path)
            rows = df.fillna("").to_dict(orient="records")
        except Exception:
            rows = []
    return {
        "is_benchmarking": getattr(portal_state, "is_benchmarking", False),
        "rows": rows,
    }


@router.post("/benchmark", dependencies=[Depends(require_admin)])
def trigger_benchmark() -> Dict[str, Any]:
    if getattr(portal_state, "is_benchmarking", False):
        return {"status": "already_running", "message": "Benchmark suite is already running."}

    def _run_bench():
        portal_state.is_benchmarking = True
        try:
            from src.models.benchmark_models import run_benchmark
            run_benchmark(n_splits=5, horizon=4)
        finally:
            portal_state.is_benchmarking = False

    threading.Thread(target=_run_bench, name="VQuant-Benchmark", daemon=True).start()
    return {"status": "started", "message": "5-Fold Purged Walk-Forward CV Benchmark started in background."}
