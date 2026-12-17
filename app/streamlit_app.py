import json
import os
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

import altair as alt
import joblib
import pandas as pd
import streamlit as st

# =========================================================
# 1. 專案路徑與模組載入
# =========================================================

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.features import LEGACY_17_FEATURES, extract_features
from src.predict import predict_hybrid_url_and_html, predict_single_url
from src.validate_html_features import inspect
from src.whitelist import (
    add_custom_domain,
    check_whitelist,
    load_whitelist,
    remove_custom_domain,
)


def project_path(*parts) -> Path:
    return BASE_DIR.joinpath(*parts)


# =========================================================
# 2. 頁面設定
# =========================================================

st.set_page_config(
    page_title="智慧型釣魚網站偵測系統 (期末完整版)",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)


# =========================================================
# 3. 模型設定
# =========================================================

URL_MODELS = {
    "🏆 Hybrid Stacking Fusion (推薦主力)": "models/hybrid_fusion_model.joblib",
    "Stacking Ensemble (Tabular 56f)": "models/stacking_ensemble.pkl",
    "Soft Voting Ensemble (56f)": "models/soft_voting_ensemble.pkl",
    "LightGBM (進階集成)": "models/lightgbm.pkl",
    "XGBoost (進階集成)": "models/xgboost.pkl",
    "HistGradientBoosting (進階集成)": "models/histgradientboosting.pkl",
    "Extra Trees (進階集成)": "models/extra_trees.pkl",
    "Random Forest (56特徵優化版)": "models/random_forest.pkl",
    "Decision Tree": "models/decision_tree.pkl",
    "Logistic Regression": "models/logistic_regression.pkl",
}

HTML_MODELS = {
    "六特徵模型 (完整版)": "models/html_rf_v4_2_six_features.joblib",
    "五特徵模型 (消融實驗/無圖片)": "models/html_rf_v4_2_five_features.joblib",
}


@st.cache_resource
def load_html_model(path: str):
    if os.path.exists(path):
        artifact = joblib.load(path)
        if not isinstance(artifact, dict) or "model" not in artifact or "features" not in artifact:
            raise ValueError("HTML 模型格式錯誤或缺少必要欄位")
        return artifact
    return None


# =========================================================
# 4. HTML 靜態分析與預測
# =========================================================

def analyze_html(html_content: str, base_url: str) -> dict:
    temp_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".html", encoding="utf-8", delete=False
        ) as temp_file:
            temp_file.write(html_content)
            temp_path = Path(temp_file.name)

        result = inspect(temp_path, base_url)
        result["file"] = "使用者提供的 HTML"
        result["base_url"] = base_url
        return result
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


def predict_html_model(result: dict, artifact: dict) -> dict:
    model = artifact["model"]
    features = artifact["features"]
    html_features = result["model_six_features"]

    missing = [feature for feature in features if feature not in html_features]
    if missing:
        raise ValueError(f"HTML 特徵缺失：{missing}")

    input_df = pd.DataFrame(
        [[html_features[name] for name in features]], columns=features
    )
    if hasattr(model, "feature_names_in_"):
        input_df = input_df.reindex(columns=list(model.feature_names_in_))

    prediction = int(model.predict(input_df)[0])
    classes = list(model.classes_)
    phishing_index = classes.index(1)

    score = None
    if hasattr(model, "predict_proba"):
        probabilities = model.predict_proba(input_df)[0]
        score = float(probabilities[phishing_index] * 100)

    return {
        "prediction": prediction,
        "label": "疑似釣魚網站" if prediction == 1 else "模型判定正常",
        "phishing_score": score,
        "features": features,
    }


def display_html_report(result: dict, predictions: dict, fused_result: dict | None):
    st.markdown("---")
    st.header("📋 URL + HTML 雙模態安全分析報告")

    # Layer 3 雙模態綜合風險融合卡片
    if fused_result:
        st.subheader("🏆 Layer 3：URL + HTML 綜合風險融合判定")
        fc1, fc2, fc3, fc4 = st.columns(4)
        verdict = fused_result["verdict"]
        if verdict == "phishing":
            fc1.error(f"🚨 {fused_result['verdict_zh']}")
        elif verdict == "suspicious":
            fc1.warning(f"⚠️ {fused_result['verdict_zh']}")
        else:
            fc1.success(f"✅ {fused_result['verdict_zh']}")

        fc2.metric("綜合風險分數", f"{fused_result['risk_score']:.2f}%")
        fc3.metric("URL 集成風險 (65%)", f"{fused_result.get('url_score', 0):.2f}%")
        html_sc = fused_result.get("html_score")
        fc4.metric(
            "HTML 模型風險 (35%) + 規則加權",
            f"{html_sc:.2f}% (+{fused_result.get('html_rule_penalty', 0):.0f})"
            if html_sc is not None
            else f"規則 +{fused_result.get('html_rule_penalty', 0):.0f}",
        )

        with st.expander("📌 綜合判定依據（URL + HTML 風險說明）", expanded=True):
            for reason in fused_result.get("reasons", []):
                st.write(f"- {reason}")

    # HTML 機器學習結果
    st.markdown("---")
    st.subheader("🤖 HTML 機器學習模型預測")
    st.caption("0 = Legitimate，1 = Phishing。採用 UCI PhiUSIIL #967 預先計算特徵訓練之 Random Forest 模型。")

    model_columns = st.columns(len(predictions))
    for index, (name, output) in enumerate(predictions.items()):
        with model_columns[index]:
            st.markdown(f"**{name}**")
            if "error" in output:
                st.error(output["error"])
                continue
            if output["prediction"] == 1:
                st.error("🚨 疑似釣魚網站")
            else:
                st.success("✅ 模型判定正常")
            if output["phishing_score"] is not None:
                st.metric("釣魚類別模型分數", f"{output['phishing_score']:.2f}%")
            st.caption(f"使用特徵：{len(output['features'])} 個")

    # HTML 六項特徵
    st.markdown("---")
    st.subheader("🔍 HTML 基本特徵")
    features = result["model_six_features"]
    c1, c2, c3 = st.columns(3)
    c1.metric("iframe 數量", features["NoOfiFrame"])
    c2.metric("圖片數量", features["NoOfImage"])
    c3.metric("密碼欄位", "有" if features["HasPasswordField"] else "無")

    c4, c5, c6 = st.columns(3)
    c4.metric("網頁標題", "有" if features["HasTitle"] else "無")
    c5.metric("提交按鈕", "有" if features["HasSubmitButton"] else "無")
    c6.metric("隱藏欄位", "有" if features["HasHiddenFields"] else "無")

    # HTML 規則分析
    st.markdown("---")
    st.subheader("🚨 HTML 可疑靜態特徵檢查")
    extra = result["additional_review_features"]
    risk_items = [
        ("隱藏 iframe", extra["HiddenIframes"]),
        ("跨網域表單", extra["CrossDomainForms"]),
        ("跨網域密碼表單", extra["CrossDomainPasswordForms"]),
        ("Meta Refresh", extra["MetaRefreshes"]),
    ]

    detected = []
    for name, count in risk_items:
        if count > 0:
            st.warning(f"⚠️ {name}：發現 {count} 個")
            detected.append(name)
        else:
            st.success(f"✅ {name}：未偵測到")

    # 表單分析
    st.markdown("---")
    st.subheader("📝 表單分析")
    forms = result.get("forms", [])
    if forms:
        form_df = pd.DataFrame(forms).rename(
            columns={
                "action": "表單 Action",
                "destination": "提交目的地",
                "cross_domain": "是否跨網域",
                "password": "是否包含密碼欄位",
            }
        )
        st.dataframe(form_df, use_container_width=True)
    else:
        st.info("沒有發現 HTML 表單。")

    # JSON 匯出
    st.markdown("---")
    report = dict(result)
    report["html_model_predictions"] = predictions
    if fused_result:
        report["hybrid_url_html_fusion"] = {
            k: v for k, v in fused_result.items() if k != "features_dict"
        }
    st.download_button(
        "📥 下載完整 URL + HTML 融合分析報告 (JSON)",
        data=json.dumps(report, ensure_ascii=False, indent=2),
        file_name="hybrid_security_report.json",
        mime="application/json",
        use_container_width=True,
    )


# =========================================================
# 5. 側邊欄導覽
# =========================================================

st.sidebar.title("🛡️ 智慧型釣魚網站偵測系統")
st.sidebar.caption("期末升級版 v2.0 • 進階集成 + 防偽白名單 + 即時外掛")

app_mode = st.sidebar.selectbox(
    "選擇功能模組",
    [
        "🔍 URL 即時偵測",
        "🧩 HTML 與雙模態融合分析",
        "🛡️ 白名單與誤判優化管理",
        "📊 模型效能與消融實驗",
        "🌐 瀏覽器即時攔截外掛",
        "📖 專案介紹",
    ],
)

st.sidebar.markdown("---")
st.sidebar.markdown("### 🔧 URL 預測引擎設定")

url_model_choice = st.sidebar.selectbox(
    "選擇 URL 模型",
    list(URL_MODELS.keys()),
)
use_whitelist_guard = st.sidebar.toggle(
    "啟用防偽白名單保護 (Layer 1)",
    value=True,
    help="開啟後，通過可註冊網域防偽驗證之白名單網站將自動放行（共用託管平台例外）。",
)


# =========================================================
# 頁面一：URL 即時偵測
# =========================================================

if app_mode == "🔍 URL 即時偵測":
    st.title("🔍 URL 釣魚網站即時偵測（進階集成融合引擎）")
    st.markdown(
        "整合 **56 項優化 URL 特徵**、**Hybrid Stacking Fusion（XGBoost + LightGBM + RF + Extra Trees + Char N-gram TF-IDF）** "
        "與 **防偽白名單守門員**，精準辨識品牌偽裝與混淆釣魚連結，並大幅降低正常網站誤判率。"
    )

    # 快速測試範例列（方便課堂 Demo）
    st.caption("⚡ 一鍵載入展示測試範例：")
    ex_cols = st.columns(4)
    sample_cases = [
        ("✅ 暨大官網 (白名單)", "https://www.ncnu.edu.tw/"),
        ("🚨 品牌偽裝釣魚", "http://paypal-login-security-verify.account-check.tk/webscr/cmd=_login-run&id=982374"),
        ("🚨 子網域白名單偽裝", "http://www.google.com.security-update-portal.xyz/signin/confirm"),
        ("🚨 期中漏判修復案例", "digilander.libero.it/facebookit/"),
    ]
    for col, (label, sample_url) in zip(ex_cols, sample_cases):
        if col.button(label, use_container_width=True):
            st.session_state["demo_url_input"] = sample_url

    col1, col2 = st.columns([3.5, 1])
    with col1:
        url_input = st.text_input(
            "輸入要分析的網址",
            value=st.session_state.get("demo_url_input", ""),
            placeholder="https://example.com/login",
        )
    with col2:
        st.write("")
        st.write("")
        submit = st.button("開始 URL 分析 🚀", type="primary", use_container_width=True)

    if submit:
        if not url_input.strip():
            st.warning("請輸入網址。")
        else:
            model_path = project_path(URL_MODELS[url_model_choice])
            if not model_path.exists():
                st.error(f"找不到模型檔案：{model_path}，請先執行 `python src/train_models.py`。")
            else:
                try:
                    with st.spinner("正在執行多模型特徵萃取與集成推論..."):
                        res = predict_single_url(
                            url_input.strip(),
                            model_path=model_path,
                            use_whitelist=use_whitelist_guard,
                        )

                    st.markdown("---")
                    st.subheader("📋 URL 即時分析結果")

                    c1, c2, c3, c4 = st.columns(4)
                    if res["verdict"] == "phishing":
                        c1.error(f"🚨 {res['verdict_zh']}")
                    elif res["verdict"] == "suspicious":
                        c1.warning(f"⚠️ {res['verdict_zh']}")
                    else:
                        c1.success(f"✅ {res['verdict_zh']}")

                    c2.metric("釣魚風險分數", f"{res['risk_score']:.2f}%", delta=f"閾值 {res['threshold']*100:.1f}%", delta_color="off")
                    c3.metric("防偽白名單狀態", "已認證放行" if res["whitelisted"] else "未命中")
                    c4.metric("推論耗時", f"{res['latency_ms']:.2f} ms")

                    st.info(
                        f"**使用模型**：{res['model_name']} ｜ "
                        f"**可註冊主網域**：`{res['whitelist_info']['registrable_domain'] or '無'}` ｜ "
                        f"**白名單檢查**：{res['whitelist_info']['reason']}"
                    )

                    # 風險判定說明與基學習器投票明細並列顯示
                    left_col, right_col = st.columns([1.2, 1])
                    with left_col:
                        st.markdown("#### 🔍 風險特徵與判定說明")
                        for r in res["reasons"]:
                            st.write(f"- {r}")

                    with right_col:
                        st.markdown("#### 🤖 集成基學習器投票明細")
                        bd = res.get("model_breakdown", {})
                        if bd:
                            bd_df = pd.DataFrame(
                                [{"模型": k, "釣魚風險 (%)": v} for k, v in bd.items()]
                            )
                            bar = (
                                alt.Chart(bd_df)
                                .mark_bar(cornerRadiusEnd=4)
                                .encode(
                                    x=alt.X("釣魚風險 (%):Q", scale=alt.Scale(domain=[0, 100])),
                                    y=alt.Y("模型:N", sort="-x"),
                                    color=alt.condition(
                                        alt.datum["釣魚風險 (%)"] >= res["threshold"] * 100,
                                        alt.value("#ef4444"),
                                        alt.value("#10b981"),
                                    ),
                                    tooltip=["模型", "釣魚風險 (%)"],
                                )
                                .properties(height=210)
                            )
                            st.altair_chart(bar, use_container_width=True)

                    with st.expander("🧬 查看完整 56 項 URL 萃取特徵（含期中 17 項 + 期末優化 39 項）"):
                        feat_rows = [
                            {
                                "特徵名稱": k,
                                "數值": v,
                                "特徵來源": "期中基礎 (17f)" if k in LEGACY_17_FEATURES else "期末優化新增",
                            }
                            for k, v in res["features_dict"].items()
                        ]
                        st.dataframe(pd.DataFrame(feat_rows), use_container_width=True)

                except Exception as e:
                    st.error(f"URL 分析失敗：{e}")


# =========================================================
# 頁面二：HTML 與 URL+HTML 雙模態融合分析
# =========================================================

elif app_mode == "🧩 HTML 與雙模態融合分析":
    st.title("🧩 HTML 網頁安全與 URL+HTML 雙模態融合分析")
    st.markdown(
        "結合 **URL Hybrid Stacking Fusion (65%)**、**HTML Random Forest 模型 (35%)** 與 **HTML 靜態高危規則加權**，"
        "解決單純依賴 URL 無法辨識「遭駭正常網站 (Compromised Site)」的漏判問題。"
    )

    st.markdown("---")
    input_mode = st.radio(
        "選擇 HTML 輸入方式",
        ["📄 上傳 HTML 檔案", "📝 貼上 HTML 原始碼"],
        horizontal=True,
    )

    html_content = ""
    if input_mode == "📄 上傳 HTML 檔案":
        uploaded_file = st.file_uploader("選擇 HTML 檔案（可使用 demo_samples/ 測試檔）", type=["html", "htm"])
        if uploaded_file is not None:
            file_bytes = uploaded_file.getvalue()
            if len(file_bytes) > 2 * 1024 * 1024:
                st.error("檔案不可超過 2 MB。")
            else:
                html_content = file_bytes.decode("utf-8-sig", errors="replace")
                st.success(f"已載入：{uploaded_file.name}")
    else:
        html_content = st.text_area("HTML 原始碼", height=240, placeholder="<html>...</html>")

    st.markdown("---")
    base_url = st.text_input(
        "HTML 原始網站網址（同步供 URL 集成模型與跨網域表單比較）",
        value="https://example.com/",
        help="只用於本機分析，不會自動連線抓取遠端網站。",
    )

    analyze_btn = st.button("🔍 開始完整 URL + HTML 雙模態分析", type="primary", use_container_width=True)

    if analyze_btn:
        parsed_url = urlsplit(base_url.strip())
        if not html_content.strip():
            st.warning("請先提供 HTML 內容。")
        elif len(html_content.encode("utf-8")) > 2 * 1024 * 1024:
            st.error("HTML 內容不可超過 2 MB。")
        elif parsed_url.scheme not in ("http", "https") or not parsed_url.hostname:
            st.error("請輸入有效的網站網址（需含 http:// 或 https://）。")
        else:
            try:
                with st.spinner("正在執行 URL 集成模型、HTML 機器學習與靜態安全分析..."):
                    result = analyze_html(html_content, base_url.strip())
                    predictions = {}
                    for name, relative_path in HTML_MODELS.items():
                        path = project_path(relative_path)
                        try:
                            artifact = load_html_model(str(path))
                            if artifact is None:
                                predictions[name] = {"error": f"找不到模型：{relative_path}"}
                                continue
                            predictions[name] = predict_html_model(result, artifact)
                        except Exception as e:
                            predictions[name] = {"error": str(e)}

                    fused_result = predict_hybrid_url_and_html(
                        url=base_url.strip(),
                        html_features=result["model_six_features"],
                        html_extra=result["additional_review_features"],
                        use_whitelist=use_whitelist_guard,
                    )
                    st.session_state["html_result"] = result
                    st.session_state["html_predictions"] = predictions
                    st.session_state["html_fused_result"] = fused_result
            except Exception as e:
                st.error(f"HTML 分析失敗：{e}")
                for k in ("html_result", "html_predictions", "html_fused_result"):
                    st.session_state.pop(k, None)

    if "html_result" in st.session_state:
        display_html_report(
            st.session_state["html_result"],
            st.session_state["html_predictions"],
            st.session_state.get("html_fused_result"),
        )


# =========================================================
# 頁面三：白名單與誤判優化管理
# =========================================================

elif app_mode == "🛡️ 白名單與誤判優化管理":
    st.title("🛡️ 防偽白名單管理與誤判／漏判改善分析")

    tab1, tab2 = st.tabs(["✅ 防偽白名單管理", "🔬 期中 vs 期末錯誤分析"])

    with tab1:
        wl_data = load_whitelist(force_reload=True)
        mc1, mc2, mc3 = st.columns(3)
        mc1.metric("內建可信網域數", len(wl_data.get("trusted_domains", [])))
        mc2.metric("使用者自訂白名單", len(wl_data.get("custom_domains", [])))
        mc3.metric("共用託管排除保護數", len(wl_data.get("shared_hosting_exceptions", [])))

        st.markdown("### ➕ 管理自訂白名單網域（同步套用於 Streamlit 與瀏覽器外掛）")
        add_c1, add_c2 = st.columns([3, 1])
        new_domain = add_c1.text_input("輸入信任網域或網址", placeholder="例如：my-company.com.tw")
        if add_c2.button("新增至白名單", type="primary", use_container_width=True):
            ok, msg = add_custom_domain(new_domain)
            if ok:
                st.success(msg)
                st.rerun()
            else:
                st.error(msg)

        custom_list = wl_data.get("custom_domains", [])
        if custom_list:
            st.markdown("#### 目前使用者自訂白名單")
            for dom in custom_list:
                rc1, rc2 = st.columns([4, 1])
                rc1.code(dom)
                if rc2.button("移除", key=f"rm_{dom}"):
                    remove_custom_domain(dom)
                    st.rerun()
        else:
            st.info("目前尚未新增自訂白名單網域。")

        st.markdown("---")
        st.markdown("### 🧪 防偽白名單規則即時驗證器")
        wl_test_url = st.text_input(
            "測試防偽機制（試試 paypal.com.evil.com 或 docs.google.com/forms/...）",
            value="http://paypal.com.evil-login.tk/verify",
        )
        if wl_test_url.strip():
            wl_res = check_whitelist(wl_test_url.strip())
            st.json(wl_res)

        with st.expander("📋 檢視內建可信網域與共用託管排除清單"):
            lc1, lc2 = st.columns(2)
            lc1.write("**內建可信網域 (trusted_domains)**")
            lc1.write(wl_data.get("trusted_domains", []))
            lc2.write("**共用託管排除清單 (shared_hosting_exceptions)**")
            lc2.write(wl_data.get("shared_hosting_exceptions", []))

    with tab2:
        st.markdown("### 📉 期中 vs 期末誤判 (FP) 與漏判 (FN) 改善統計")
        imp_csv = project_path("outputs", "tables", "error_improvement_summary.csv")
        if imp_csv.exists():
            st.dataframe(pd.read_csv(imp_csv), use_container_width=True)
        else:
            st.warning("尚未產生錯誤改善報表，請先執行 `python src/error_analysis.py`。")

        fixed_csv = project_path("outputs", "tables", "fixed_error_cases.csv")
        if fixed_csv.exists():
            st.markdown("### 🎯 成功修復的期中誤判／漏判經典案例")
            st.dataframe(pd.read_csv(fixed_csv), use_container_width=True)

        rem_csv = project_path("outputs", "tables", "error_cases.csv")
        if rem_csv.exists():
            st.markdown("### 🔍 期末剩餘困難案例與自動化根因診斷")
            st.dataframe(pd.read_csv(rem_csv), use_container_width=True)


# =========================================================
# 頁面四：模型效能與消融實驗
# =========================================================

elif app_mode == "📊 模型效能與消融實驗":
    st.title("📊 模型效能評估與期末消融實驗")

    summary_json = project_path("outputs", "tables", "training_summary.json")
    if summary_json.exists():
        summary = json.loads(summary_json.read_text(encoding="utf-8"))
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(
            "最終準確率 (Accuracy)",
            f"{summary['final_hybrid_fusion']['Accuracy']*100:.2f}%",
            delta=f"+{summary['accuracy_gain_pct']:.2f}% (對比期中)",
        )
        k2.metric(
            "最終 F1-score",
            f"{summary['final_hybrid_fusion']['F1-score']*100:.2f}%",
            delta=f"ROC-AUC {summary['final_hybrid_fusion']['ROC-AUC']:.4f}",
        )
        k3.metric(
            "誤判率 FPR 降幅",
            f"{summary['final_hybrid_fusion']['FPR']*100:.2f}%",
            delta=f"-{summary['fpr_reduction_pct']:.1f}% 誤報",
            delta_color="normal",
        )
        k4.metric(
            "漏判率 FNR 降幅",
            f"{summary['final_hybrid_fusion']['FNR']*100:.2f}%",
            delta=f"-{summary['fnr_reduction_pct']:.1f}% 漏報",
            delta_color="normal",
        )

    st.markdown("---")
    st.subheader("🧪 期中基準 → 期末融合消融實驗進程 (Ablation Study)")
    ablation_csv = project_path("outputs", "tables", "ablation_study.csv")
    if ablation_csv.exists():
        st.dataframe(pd.read_csv(ablation_csv), use_container_width=True)
    else:
        st.warning("尚未產生消融實驗表。")

    st.markdown("---")
    st.subheader("🌐 全體 URL 模型效能比較表")
    url_csv = project_path("outputs", "tables", "model_comparison.csv")
    if url_csv.exists():
        st.dataframe(pd.read_csv(url_csv), use_container_width=True)
    else:
        st.warning("找不到 URL 模型比較資料。")

    st.markdown("---")
    st.subheader("📈 期末實驗視覺化圖表")
    figures = [
        ("消融實驗進程與誤判率 (FPR) 下降趨勢", "outputs/figures/ablation_progression.png"),
        ("期中 vs 期末混淆矩陣並列對照", "outputs/figures/confusion_matrix_comparison.png"),
        ("全體模型效能比較（Accuracy / F1 / ROC-AUC）", "outputs/figures/model_comparison.png"),
        ("ROC 與 Precision-Recall 曲線比較", "outputs/figures/roc_pr_curves.png"),
        ("驗證集決策閾值最佳化曲線", "outputs/figures/threshold_optimization.png"),
        ("Top 15 特徵重要度（含期末優化新增特徵標示）", "outputs/figures/feature_importance_rf.png"),
        ("資料集 Train / Valid / Test 類別分布", "outputs/figures/label_distribution.png"),
    ]

    col1, col2 = st.columns(2)
    for idx, (title, filename) in enumerate(figures):
        target_col = col1 if idx % 2 == 0 else col2
        with target_col:
            st.markdown(f"**{title}**")
            img_path = project_path(filename)
            if img_path.exists():
                st.image(str(img_path), use_container_width=True)
            else:
                st.info("尚未產生此圖表。")

    st.markdown("---")
    st.subheader("🧩 HTML 特徵消融實驗（UCI PhiUSIIL #967）")
    html_csv = project_path("outputs", "tables", "html_feature_comparison.csv")
    if html_csv.exists():
        html_df = pd.read_csv(html_csv)
        st.dataframe(html_df, use_container_width=True)

        metric_columns = ["Accuracy", "Precision_Phishing", "Recall_Phishing", "F1_Phishing"]
        if all(c in html_df.columns for c in metric_columns):
            chart_df = html_df[["Model"] + metric_columns].copy()
            chart_df[metric_columns] = chart_df[metric_columns] * 100
            chart_long = chart_df.melt(id_vars="Model", var_name="Metric", value_name="Score")
            chart_long["Metric"] = chart_long["Metric"].map({
                "Accuracy": "Accuracy 準確率",
                "Precision_Phishing": "Precision 精確率",
                "Recall_Phishing": "Recall 召回率",
                "F1_Phishing": "F1-score",
            })
            chart = (
                alt.Chart(chart_long)
                .mark_bar()
                .encode(
                    x=alt.X("Model:N", title="模型", axis=alt.Axis(labelAngle=0)),
                    xOffset=alt.XOffset("Metric:N"),
                    y=alt.Y("Score:Q", title="效能指標 (%)", scale=alt.Scale(domain=[0, 100])),
                    color=alt.Color("Metric:N", title="評估指標"),
                    tooltip=["Model", "Metric", alt.Tooltip("Score:Q", format=".2f")],
                )
                .properties(height=360)
            )
            st.altair_chart(chart, use_container_width=True)


# =========================================================
# 頁面五：瀏覽器即時攔截外掛
# =========================================================

elif app_mode == "🌐 瀏覽器即時攔截外掛":
    st.title("🌐 輕量級瀏覽器外掛（Chrome / Edge Manifest V3）")
    st.markdown(
        "本專案開發了 **Phishing Shield v2.0** 輕量級瀏覽器擴充功能，於背景串接本地 FastAPI 推論引擎 "
        "(`http://127.0.0.1:8765`)，具備 **毫秒級 URL+HTML 雙模態偵測**、**高風險即時頁面攔截**、"
        "**一鍵白名單同步** 與 **離線規則自動降級保護**。"
    )

    col_a, col_b = st.columns(2)
    with col_a:
        st.markdown("### 🚀 步驟一：啟動本地 ML 推論引擎")
        st.code(
            "cd phishing-url-project\n"
            ".venv\\Scripts\\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8765",
            language="powershell",
        )
        if st.button("🔎 檢查本地 API 引擎連線狀態"):
            import urllib.request

            try:
                with urllib.request.urlopen("http://127.0.0.1:8765/health", timeout=1.5) as resp:
                    health = json.loads(resp.read().decode("utf-8"))
                st.success("🟢 本地 FastAPI ML 推論引擎運作中！")
                st.json(health)
            except Exception:
                st.warning("🟡 尚未偵測到本地 API 服務（外掛仍可使用內建離線規則引擎展示攔截）。")

    with col_b:
        st.markdown("### 🧩 步驟二：載入 Chrome / Edge 擴充功能")
        st.markdown(
            """
            1. 開啟 Chrome 或 Edge 瀏覽器，網址列輸入 `chrome://extensions/`（或 `edge://extensions/`）。
            2. 開啟右上角的 **「開發人員模式 (Developer mode)」**。
            3. 點擊 **「載入未封裝項目 (Load unpacked)」**。
            4. 選擇專案內的 `extension/` 資料夾即可完成安裝！
            5. 開啟 `extension/demo_interception_lab.html` 或點擊外掛圖示中的 **「🚨 一鍵展示即時攔截畫面」** 即可現場展示！
            """
        )

    st.markdown("---")
    st.info(
        f"📁 外掛原始碼路徑：`{project_path('extension')}` ｜ "
        f"🧪 安全攔截展示頁：`{project_path('extension', 'demo_interception_lab.html')}`"
    )


# =========================================================
# 頁面六：專案介紹
# =========================================================

elif app_mode == "📖 專案介紹":
    st.title("📖 智慧型釣魚網站偵測系統（期末完整版）")
    st.markdown(
        """
        ## 🎯 期末五大目標達成總覽

        | 期末目標 | 系統實作成果 |
        |---|---|
        | **1. 引進進階集成演算法** | 引進 XGBoost、LightGBM、Extra Trees、HistGradientBoosting 與字元級 Char N-gram TF-IDF 模型 |
        | **2. 實施模型集成與融合，降低誤判率** | 實作 Soft Voting、Tabular Stacking 與 **Hybrid Stacking Fusion (5-Fold OOF Meta-Learner)**，並透過驗證集閾值調校顯著降低 FPR；另整合 URL+HTML 雙模態融合 |
        | **3. 針對誤判與漏判進行特徵優化（含白名單）** | 根據期中錯誤分析將特徵由 17 項擴展至 56 項（品牌偽裝、資訊熵、免費託管、路徑深度、Punycode 等），並實作具防偽保護與共用託管排除之白名單機制 |
        | **4. 完整技術手冊與專案報告書** | 撰寫 `docs/TECHNICAL_MANUAL.md`（技術手冊）與 `reports/FINAL_PROJECT_REPORT.md`（期末專案報告書） |
        | **5. 開發輕量級瀏覽器外掛，展示即時攔截** | 完成 Chrome/Edge Manifest V3 外掛 (`extension/`) + 本地 FastAPI 推論伺服器 (`api/server.py`)，支援高風險頁面即時攔截與離線降級保護 |
        """
    )

    st.markdown("---")
    st.subheader("👥 團隊成員（國立暨南國際大學資訊管理學系）")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("113213021", "陳昱維")
    c2.metric("113213065", "謝承道")
    c3.metric("113213069", "蘇資晉")
    c4.metric("113213076", "王志騰")
    c5.metric("113213077", "温佳哲")
