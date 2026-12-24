"""
統一釣魚網站推論與多層次風險融合引擎 (Unified Inference & Multi-Layer Risk Fusion Engine)

多層防禦融合流程：
  Layer 1: Anti-Spoofing Whitelist Guard（防偽白名單守門員）
  Layer 2: Hybrid Stacking Fusion（XGBoost + LightGBM + Random Forest + Extra Trees + Char N-gram TF-IDF）
           結合驗證集最佳化決策閾值，輸出精準 URL 風險分數與各基學習器投票明細
  Layer 3: URL + HTML 雙模態風險融合（當具備 HTML 內容或即時 DOM 特徵時啟用）
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.homepage import MODEL, homepage, review_scores, eligible
from src.explanation import explain_tree
from src.features import explain_url_features, extract_features
from src.whitelist import check_whitelist

_MODEL_CACHE: dict[str, object] = {}

DEFAULT_HYBRID_PATH = BASE_DIR / "models" / "hybrid_fusion_model.joblib"
DEFAULT_HTML_MODEL_PATH = BASE_DIR / "models" / "html_rf_v4_2_six_features.joblib"


def load_cached_model(model_path: str | Path):
    """載入並快取模型物件"""
    path_str = str(Path(model_path).resolve())
    if path_str not in _MODEL_CACHE:
        if not os.path.exists(path_str):
            return None
        _MODEL_CACHE[path_str] = joblib.load(path_str)
    return _MODEL_CACHE[path_str]


def load_best_model(model_path: str | Path | None = None):
    """載入預設最佳模型（優先 Hybrid Stacking Fusion，其次 Random Forest）"""
    if model_path is not None and os.path.exists(model_path):
        return load_cached_model(model_path)
    if DEFAULT_HYBRID_PATH.exists():
        return load_cached_model(DEFAULT_HYBRID_PATH)
    for fallback in ("models/stacking_ensemble.pkl", "models/random_forest.pkl", "models/decision_tree.pkl"):
        p = BASE_DIR / fallback
        if p.exists():
            return load_cached_model(p)
    raise FileNotFoundError("找不到任何已訓練之模型檔案，請先執行 src/train_models.py。")


def _predict_with_hybrid_artifact(url: str, features_dict: dict, artifact: dict) -> tuple[float, dict[str, float]]:
    """使用 Hybrid Stacking Fusion 封裝模型進行預測，回傳融合機率與各基模型分數"""
    feature_names = artifact["feature_names"]
    input_df = pd.DataFrame([[features_dict[f] for f in feature_names]], columns=feature_names)

    base_scores: dict[str, float] = {}
    meta_vector = []

    for name in artifact["base_order"]:
        if name == "Char_TFIDF":
            # The TF-IDF pipeline is fitted on the complete URL from the dataset.
            prob = float(artifact["tfidf_pipeline"].predict_proba([url])[0, 1])
            base_scores["Char N-gram TF-IDF"] = round(prob * 100, 2)
            meta_vector.append(prob)
        else:
            model = artifact["base_tabular_models"][name]
            prob = float(model.predict_proba(input_df)[0, 1])
            base_scores[name] = round(prob * 100, 2)
            meta_vector.append(prob)

    meta_prob = float(artifact["meta_learner"].predict_proba(np.array([meta_vector]))[0, 1])
    return meta_prob, base_scores


def predict_single_url(
    url: str,
    model_path: str | Path | None = None,
    use_whitelist: bool = True,
) -> dict:
    """
    對單一網址進行完整多層偵測，回傳結構化結果：
      - prediction_label: 0 (正常) / 1 (釣魚)
      - verdict: "safe" | "suspicious" | "phishing"
      - verdict_zh: 中文風險等級
      - phishing_probability: 0.0 ~ 1.0
      - risk_score: 0.0 ~ 100.0
      - prediction_proba: 該判定類別的信心度（向下相容舊介面）
      - threshold: 使用之決策閾值
      - whitelisted: bool
      - whitelist_info: dict
      - model_breakdown: 各基模型釣魚分數 (%)
      - reasons: list[str]
      - features_dict: dict
      - latency_ms: float
    """
    t0 = time.perf_counter()
    clean_url = str(url).strip()

    wl_info = check_whitelist(clean_url)
    features_dict = extract_features(clean_url)
    active_info = {**wl_info, "whitelisted": use_whitelist and wl_info["whitelisted"]}
    reasons = explain_url_features(clean_url, features_dict, active_info)

    model = load_best_model(model_path)
    base_scores: dict[str, float] = {}
    threshold = 0.50
    suspicious_th = 0.35
    model_name = "Unknown"

    if isinstance(model, dict) and "meta_learner" in model:
        model_name = model.get("model_name", "Hybrid Stacking Fusion")
        threshold = float(model.get("optimal_threshold", 0.50))
        suspicious_th = float(model.get("suspicious_threshold", max(0.30, threshold - 0.18)))
        raw_phishing_prob, base_scores = _predict_with_hybrid_artifact(clean_url, features_dict, model)
    else:
        model_name = type(model).__name__
        input_df = pd.DataFrame([features_dict])
        if hasattr(model, "feature_names_in_"):
            cols = list(model.feature_names_in_)
            input_df = input_df.reindex(columns=cols, fill_value=0)
        if hasattr(model, "predict_proba"):
            probs = model.predict_proba(input_df)[0]
            classes = list(model.classes_)
            phishing_idx = classes.index(1) if 1 in classes else 1
            raw_phishing_prob = float(probs[phishing_idx])
        else:
            raw_phishing_prob = float(model.predict(input_df)[0])
        base_scores[model_name] = round(raw_phishing_prob * 100, 2)

    # Layer 1: 防偽白名單守門員
    final_prob = raw_phishing_prob
    whitelisted_override = False
    if use_whitelist and wl_info["whitelisted"]:
        final_prob = min(raw_phishing_prob, 0.01)
        whitelisted_override = True

    # 判定最終類別與三段式風險分級
    if whitelisted_override:
        pred_label = 0
        verdict = "safe"
        verdict_zh = "安全網站（白名單認證）"
    elif final_prob >= threshold:
        pred_label = 1
        verdict = "phishing"
        verdict_zh = "高風險釣魚網站"
    elif final_prob >= suspicious_th:
        pred_label = 0
        verdict = "suspicious"
        verdict_zh = "可疑網站（建議提高警覺）"
    else:
        pred_label = 0
        verdict = "safe"
        verdict_zh = "正常安全網站"

    review_warning = False
    home = homepage(clean_url)
    if (home and verdict == "phishing" and base_scores and eligible(reasons)
            and (model_path is None or Path(model_path).resolve() == DEFAULT_HYBRID_PATH)):
        reviewer = load_cached_model(MODEL)
        if reviewer is not None:
            score = float(review_scores(reviewer, [home])[0])
            review_warning = score < reviewer["threshold"]
            reasons.append(f"首頁複核分數 {score:.3%}（低於 {reviewer['threshold']:.3%} 才改為警告）。")
            if review_warning:
                pred_label, verdict, verdict_zh = 0, "suspicious", "首頁模型意見不一致，請提高警覺"
                reasons.insert(0, "原模型判定高風險，首頁複核未支持攔截。請勿輸入敏感資料。")
    if not whitelisted_override and base_scores:
        tree = model.get("base_tabular_models", {}).get("LightGBM")
        if tree is not None:
            reasons.extend(explain_tree(tree, pd.DataFrame([features_dict])[model["feature_names"]]))
    if verdict == "phishing":
        reasons.insert(0, f"網址風險分數 {final_prob:.2%}，達到攔截門檻 {threshold:.1%}。")
    confidence = max(final_prob, 1.0-final_prob) if review_warning else (final_prob if pred_label == 1 else 1.0-final_prob)
    latency_ms = round((time.perf_counter() - t0) * 1000, 2)

    return {
        "url": clean_url,
        "model_name": model_name,
        "prediction_label": int(pred_label),
        "verdict": verdict,
        "verdict_zh": verdict_zh,
        "phishing_probability": round(float(final_prob), 4),
        "raw_phishing_probability": round(float(raw_phishing_prob), 4),
        "risk_score": round(float(final_prob * 100), 2),
        "prediction_proba": round(float(confidence), 4),
        "threshold": round(threshold, 4),
        "whitelisted": whitelisted_override,
        "whitelist_matched": bool(wl_info["whitelisted"]),
        "whitelist_info": wl_info,
        "model_breakdown": base_scores,
        "reasons": reasons,
        "homepage_warning": review_warning,
        "features_dict": features_dict,
        "latency_ms": latency_ms,
    }


def predict_hybrid_url_and_html(
    url: str,
    html_features: dict | None = None,
    html_extra: dict | None = None,
    use_whitelist: bool = True,
) -> dict:
    """
    Layer 3：URL + HTML 雙模態綜合風險融合。
    - 當僅提供 URL 時，直接回傳 URL Hybrid Stacking Fusion 結果。
    - 當同時提供 HTML 特徵（來自 Streamlit 或 Chrome 外掛 content.js 即時 DOM 擷取）時：
      融合：
        1. URL Stacking Fusion 風險分數 (權重 65%)
        2. HTML Random Forest 六特徵模型風險分數 (權重 35%)
        3. HTML 高危靜態規則加權（跨網域密碼表單 +25、隱藏 iframe +12、Meta Refresh +10、跨網域表單 +8）
    """
    started = time.perf_counter()
    # A cross-domain password form cancels automatic trust before the URL score is capped.
    allow_override = use_whitelist and not (html_extra or {}).get("CrossDomainPasswordForms", 0)
    url_res = predict_single_url(url, use_whitelist=allow_override)
    reasons = list(url_res["reasons"])

    if not html_features and not html_extra:
        url_res["html_score"] = None
        url_res["html_rule_penalty"] = 0.0
        url_res["fusion_mode"] = "url_only"
        return url_res

    html_score = None
    if html_features and DEFAULT_HTML_MODEL_PATH.exists():
        try:
            artifact = load_cached_model(DEFAULT_HTML_MODEL_PATH)
            if isinstance(artifact, dict) and "model" in artifact and "features" in artifact:
                req_feats = artifact["features"]
                if all(k in html_features for k in req_feats):
                    h_df = pd.DataFrame([[html_features[k] for k in req_feats]], columns=req_feats)
                    h_model = artifact["model"]
                    if hasattr(h_model, "feature_names_in_"):
                        h_df = h_df.reindex(columns=list(h_model.feature_names_in_), fill_value=0)
                    h_probs = h_model.predict_proba(h_df)[0]
                    p_idx = list(h_model.classes_).index(1)
                    html_score = round(float(h_probs[p_idx] * 100), 2)
        except Exception:
            html_score = None

    # HTML 靜態高危訊號規則加分
    rule_penalty = 0.0
    extra = html_extra or {}
    if extra.get("CrossDomainPasswordForms", 0) > 0:
        rule_penalty += 25.0
        reasons.append(f"🚨 網頁偵測到跨網域密碼提交表單 ({extra['CrossDomainPasswordForms']} 個)")
    elif extra.get("CrossDomainForms", 0) > 0:
        rule_penalty += 8.0
        reasons.append(f"⚠️ 網頁包含跨網域表單 ({extra['CrossDomainForms']} 個)")

    if extra.get("HiddenIframes", 0) > 0:
        rule_penalty += 12.0
        reasons.append(f"⚠️ 網頁包含隱藏式 iframe ({extra['HiddenIframes']} 個)")

    if extra.get("MetaRefreshes", 0) > 0:
        rule_penalty += 10.0
        reasons.append(f"⚠️ 網頁使用 Meta Refresh 自動重新導向 ({extra['MetaRefreshes']} 個)")

    url_score = url_res["risk_score"]

    # 若命中嚴格白名單且無跨網域密碼表單等極高危異常，維持安全
    if url_res["whitelisted"]:
        fused_score = min(url_score, 2.0)
    else:
        if html_score is not None:
            base_fused = 0.65 * url_score + 0.35 * html_score
        else:
            base_fused = url_score
        fused_score = round(min(100.0, base_fused + rule_penalty), 2)

    th_score = url_res["threshold"] * 100.0
    if url_res["whitelisted"] and fused_score < 20.0:
        pred_label, verdict, verdict_zh = 0, "safe", "安全網站（白名單認證）"
    elif fused_score >= th_score:
        pred_label, verdict, verdict_zh = 1, "phishing", "高風險釣魚網站（URL+HTML 綜合攔截）"
    elif fused_score >= max(35.0, th_score - 18.0):
        pred_label, verdict, verdict_zh = 0, "suspicious", "可疑網站（建議提高警覺）"
    else:
        pred_label, verdict, verdict_zh = 0, "safe", "正常安全網站"

    if url_res.get("homepage_warning"):
        if rule_penalty == 0 and (html_score is None or html_score < th_score):
            pred_label, verdict, verdict_zh = 0, "suspicious", url_res["verdict_zh"]
        else:
            reasons.pop(0)
            reasons.append("網頁有額外風險訊號，取消首頁降級。")
    if reasons and reasons[0].startswith("網址風險分數"):
        reasons.pop(0)
    if verdict == "phishing":
        reasons.insert(0, f"綜合風險分數 {fused_score:.2f}%，達到攔截門檻 {th_score:.1f}%。網址 {url_score:.2f}%，" +
                       (f"網頁 {html_score:.2f}%" if html_score is not None else "未取得網頁模型分數") +
                       f"，規則加分 {rule_penalty:g}。")
    result = dict(url_res)
    result.update({
        "prediction_label": pred_label,
        "verdict": verdict,
        "verdict_zh": verdict_zh,
        "homepage_warning": bool(url_res.get("homepage_warning") and not rule_penalty and (html_score is None or html_score < th_score)),
        "url_score": url_score,
        "html_score": html_score,
        "html_rule_penalty": rule_penalty,
        "risk_score": fused_score,
        "phishing_probability": round(fused_score / 100.0, 4),
        "reasons": reasons,
        "fusion_mode": "url_and_html",
        "prediction_proba": round((fused_score if pred_label else 100 - fused_score) / 100, 4),
        "latency_ms": round((time.perf_counter() - started) * 1000, 2),
    })
    return result


if __name__ == "__main__":
    for test_url in [
        "https://www.ncnu.edu.tw/",
        "https://www.google.com/search?q=phishing",
        "http://paypal-login-security-check.com/verify?id=12345",
        "digilander.libero.it/facebookit/",
        "http://paypal.com.evil-login.tk/account/update",
    ]:
        r = predict_single_url(test_url)
        print(
            f"\n[{r['verdict'].upper():10s}] Score={r['risk_score']:5.2f}% | "
            f"WL={r['whitelisted']} | {r['latency_ms']}ms | {test_url}"
        )
        print("  基模型投票:", r["model_breakdown"])
        for reason in r["reasons"]:
            print("   ", reason)
