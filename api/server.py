"""
本地即時釣魚網站偵測 API 伺服器 (FastAPI Local Inference Engine)

提供 Chrome / Edge 瀏覽器外掛即時呼叫：
  - GET  /health         : 檢查後端引擎狀態、載入模型名稱與統計資訊
  - POST /api/analyze    : 即時執行 Layer 1 (白名單) + Layer 2 (Hybrid Stacking Fusion) + Layer 3 (URL+HTML 融合)
  - GET  /api/whitelist  : 查詢內建與自訂白名單
  - POST /api/whitelist  : 新增使用者自訂白名單網域
  - DELETE /api/whitelist: 移除使用者自訂白名單網域
  - GET  /api/stats      : 取得今日掃描與攔截統計與最近偵測紀錄

啟動方式：
  uvicorn api.server:app --host 127.0.0.1 --port 8765
"""

from __future__ import annotations

import sys
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.predict import load_best_model, predict_hybrid_url_and_html
from src.whitelist import add_custom_domain, load_whitelist, remove_custom_domain

app = FastAPI(
    title="Phishing Shield Local ML Inference API",
    description="基於 Hybrid Stacking Fusion 與防偽白名單之即時釣魚網站偵測引擎",
    version="2.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

STATS = {
    "total_scanned": 0,
    "phishing_blocked": 0,
    "suspicious_warned": 0,
    "whitelisted_passed": 0,
    "safe_passed": 0,
}
RECENT_LOGS: deque[dict[str, Any]] = deque(maxlen=50)
LOADED_MODEL_INFO: dict[str, Any] = {"loaded": False, "model_name": None, "optimal_threshold": 0.5}


class AnalyzeRequest(BaseModel):
    url: str = Field(..., min_length=1, description="要分析的完整網址")
    html_features: dict[str, Any] | None = Field(default=None, description="瀏覽器端擷取之 HTML 六項基礎特徵")
    html_extra: dict[str, Any] | None = Field(default=None, description="瀏覽器端擷取之 HTML 靜態可疑特徵")
    use_whitelist: bool = Field(default=True, description="是否啟用 Layer 1 防偽白名單")
    record_log: bool = Field(default=True, description="是否計入偵測統計紀錄")


class DomainRequest(BaseModel):
    domain: str = Field(..., min_length=1, description="網域或完整網址")


@app.on_event("startup")
def warmup_models():
    """啟動時預先載入融合模型，降低首次推論延遲"""
    try:
        model = load_best_model()
        if isinstance(model, dict):
            LOADED_MODEL_INFO["loaded"] = True
            LOADED_MODEL_INFO["model_name"] = model.get("model_name", "Hybrid Stacking Fusion")
            LOADED_MODEL_INFO["optimal_threshold"] = model.get("optimal_threshold", 0.5)
        else:
            LOADED_MODEL_INFO["loaded"] = True
            LOADED_MODEL_INFO["model_name"] = type(model).__name__
    except Exception as exc:
        LOADED_MODEL_INFO["loaded"] = False
        LOADED_MODEL_INFO["error"] = str(exc)


@app.get("/health")
def health_check():
    wl = load_whitelist()
    return {
        "status": "ok" if LOADED_MODEL_INFO.get("loaded") else "degraded",
        "engine": LOADED_MODEL_INFO,
        "whitelist_count": len(wl.get("trusted_domains", [])) + len(wl.get("custom_domains", [])),
        "stats": STATS,
    }


@app.post("/api/analyze")
def analyze_url(req: AnalyzeRequest):
    try:
        result = predict_hybrid_url_and_html(
            url=req.url,
            html_features=req.html_features,
            html_extra=req.html_extra,
            use_whitelist=req.use_whitelist,
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"推論失敗：{exc}") from exc

    if req.record_log:
        STATS["total_scanned"] += 1
        if result["whitelisted"]:
            STATS["whitelisted_passed"] += 1
        elif result["verdict"] == "phishing":
            STATS["phishing_blocked"] += 1
        elif result["verdict"] == "suspicious":
            STATS["suspicious_warned"] += 1
        else:
            STATS["safe_passed"] += 1

        RECENT_LOGS.appendleft({
            "timestamp": datetime.now().strftime("%H:%M:%S"),
            "url": result["url"],
            "verdict": result["verdict"],
            "verdict_zh": result["verdict_zh"],
            "risk_score": result["risk_score"],
            "whitelisted": result["whitelisted"],
            "fusion_mode": result.get("fusion_mode", "url_only"),
            "latency_ms": result["latency_ms"],
        })

    # 精簡回應酬載（省略龐大 56 項 raw features 以維持外掛毫秒級效能）
    return {
        "url": result["url"],
        "model_name": result["model_name"],
        "prediction_label": result["prediction_label"],
        "verdict": result["verdict"],
        "verdict_zh": result["verdict_zh"],
        "risk_score": result["risk_score"],
        "url_score": result.get("url_score", result["risk_score"]),
        "html_score": result.get("html_score"),
        "html_rule_penalty": result.get("html_rule_penalty", 0.0),
        "threshold": result["threshold"],
        "whitelisted": result["whitelisted"],
        "whitelist_matched": result["whitelist_matched"],
        "whitelist_reason": result["whitelist_info"]["reason"] if result["whitelisted"] else "",
        "registrable_domain": result["whitelist_info"]["registrable_domain"],
        "fusion_mode": result.get("fusion_mode", "url_only"),
        "model_breakdown": result["model_breakdown"],
        "reasons": result["reasons"],
        "latency_ms": result["latency_ms"],
    }


@app.get("/api/whitelist")
def get_whitelist():
    wl = load_whitelist(force_reload=True)
    return {
        "trusted_domains": wl.get("trusted_domains", []),
        "custom_domains": wl.get("custom_domains", []),
        "shared_hosting_exceptions": wl.get("shared_hosting_exceptions", []),
        "trusted_tld_suffixes": wl.get("trusted_tld_suffixes", []),
    }


@app.post("/api/whitelist")
def post_whitelist(req: DomainRequest):
    ok, msg = add_custom_domain(req.domain)
    if not ok:
        raise HTTPException(status_code=400, detail=msg)
    return {"ok": True, "message": msg, "custom_domains": load_whitelist(force_reload=True).get("custom_domains", [])}


@app.delete("/api/whitelist")
def delete_whitelist(req: DomainRequest):
    ok, msg = remove_custom_domain(req.domain)
    if not ok:
        raise HTTPException(status_code=404, detail=msg)
    return {"ok": True, "message": msg, "custom_domains": load_whitelist(force_reload=True).get("custom_domains", [])}


@app.get("/api/stats")
def get_stats():
    return {
        "stats": STATS,
        "recent_logs": list(RECENT_LOGS),
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("api.server:app", host="127.0.0.1", port=8765, reload=False)
