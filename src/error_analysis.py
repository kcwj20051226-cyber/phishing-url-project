"""
期中 vs 期末錯誤分析對照腳本 (Before vs After Error Analysis)

功能：
1. 比對「期中 17 特徵 Random Forest」與「期末 Hybrid Stacking Fusion + 防偽白名單」在測試集上的誤判 (FP) 與漏判 (FN)
2. 統計成功修復的誤判/漏判案例數與具體範例（供期末報告書與 Streamlit 展示）
3. 針對剩餘困難錯誤案例進行自動化根因分類，輸出 outputs/tables/error_cases.csv 與 error_improvement_summary.csv
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.features import LEGACY_17_FEATURES, extract_features
from src.whitelist import check_whitelist


def diagnose_reason(url: str, true_label: int, pred_label: int) -> str:
    """依據實際 URL 結構與特徵自動診斷誤判/漏判根因（取代舊版寫死字串）"""
    f = extract_features(url)
    wl = check_whitelist(url)

    if true_label == 0 and pred_label == 1:
        # False Positive (正常誤判為釣魚)
        if f["non_ascii_ratio"] > 0.15:
            return "資料集原始紀錄含異常非 ASCII 亂碼字串，觸發高資訊熵警報。"
        if f["has_free_host"]:
            return "正常網站託管於免費／共用平台，其網域結構與釣魚站點高度相似。"
        if f["suspicious_keyword_count"] >= 1:
            return "正常網站路徑包含 login/online/service 等常見字詞，易引發敏感度誤判。"
        if f["url_length"] > 75 or f["path_depth"] >= 4:
            return "正常網站具有較深層目錄或長查詢參數，外觀接近複雜釣魚連結。"
        if f["digit_ratio"] > 0.15 or f["url_entropy"] > 4.2:
            return "正常網址含有編號或雜湊參數，造成資訊熵偏高而誤報。"
        return "罕見網域字元組合或短路徑結構落入決策邊界附近。"
    else:
        # False Negative (釣魚漏判為正常)
        if f["url_length"] < 35 and f["suspicious_keyword_count"] == 0:
            return "釣魚網址極短且不含敏感關鍵字或特殊符號，純靜態 URL 特徵訊號有限。"
        if f["has_free_host"] and f["brand_impersonation"] == 0:
            return "攻擊者利用合法／共用主機託管，且未於路徑明顯暴露品牌名稱。"
        if f["is_common_tld"] and f["subdomain_count"] <= 1 and f["dash_count"] == 0:
            return "遭駭客入侵之正常網站（Compromised Site），網域外觀與正常站點無異，需搭配 HTML 動態分析補強。"
        if wl["shared_hosting"]:
            return "濫用雲端共用託管服務，需進一步結合 HTML 內容與表單行為偵測。"
        return "高度偽裝之釣魚連結，缺乏典型字面異常，建議結合 HTML DOM 雙模態融合防禦。"


def main():
    print("🔍 開始執行期中 vs 期末錯誤分析 (Error Analysis)...")

    train_path = BASE_DIR / "data/processed/train_features.csv"
    test_path = BASE_DIR / "data/processed/test_features.csv"
    hybrid_path = BASE_DIR / "models/hybrid_fusion_model.joblib"

    if not test_path.exists() or not hybrid_path.exists():
        print("❌ 找不到測試集特徵或期末融合模型，請先執行 src/train_models.py！")
        sys.exit(1)

    train_df = pd.read_csv(train_path)
    test_df = pd.read_csv(test_path)
    artifact = joblib.load(hybrid_path)

    urls = test_df["url"].astype(str).values
    y_test = test_df["label"].values
    feature_names = artifact["feature_names"]
    X_test = test_df[feature_names]

    # 1. 期中 17 特徵 Random Forest 預測
    midterm_rf = RandomForestClassifier(random_state=42, n_jobs=-1)
    midterm_rf.fit(train_df[LEGACY_17_FEATURES], train_df["label"].values)
    y_pred_mid = midterm_rf.predict(test_df[LEGACY_17_FEATURES])

    # 2. 期末 Hybrid Stacking Fusion + Whitelist 預測
    meta_cols = []
    for name in artifact["base_order"]:
        if name == "Char_TFIDF":
            meta_cols.append(artifact["tfidf_pipeline"].predict_proba(urls)[:, 1])
        else:
            meta_cols.append(artifact["base_tabular_models"][name].predict_proba(X_test)[:, 1])
    meta_X = np.column_stack(meta_cols)
    probs_final = artifact["meta_learner"].predict_proba(meta_X)[:, 1]
    th = float(artifact["optimal_threshold"])

    for i, u in enumerate(urls):
        if check_whitelist(u)["whitelisted"]:
            probs_final[i] = min(probs_final[i], 0.01)
    y_pred_final = (probs_final >= th).astype(int)

    # 3. 比較期中與期末之錯誤改善狀況
    df_eval = pd.DataFrame({
        "url": urls,
        "True_Label": y_test,
        "Midterm_Pred": y_pred_mid,
        "Final_Pred": y_pred_final,
        "Final_Risk_Score": np.round(probs_final * 100, 2),
    })

    mid_fp = df_eval[(df_eval["True_Label"] == 0) & (df_eval["Midterm_Pred"] == 1)]
    mid_fn = df_eval[(df_eval["True_Label"] == 1) & (df_eval["Midterm_Pred"] == 0)]
    fin_fp = df_eval[(df_eval["True_Label"] == 0) & (df_eval["Final_Pred"] == 1)]
    fin_fn = df_eval[(df_eval["True_Label"] == 1) & (df_eval["Final_Pred"] == 0)]

    fixed_fp = df_eval[(df_eval["True_Label"] == 0) & (df_eval["Midterm_Pred"] == 1) & (df_eval["Final_Pred"] == 0)]
    fixed_fn = df_eval[(df_eval["True_Label"] == 1) & (df_eval["Midterm_Pred"] == 0) & (df_eval["Final_Pred"] == 1)]

    tables_dir = BASE_DIR / "outputs/tables"
    tables_dir.mkdir(parents=True, exist_ok=True)

    # 儲存錯誤改善總表
    summary_df = pd.DataFrame([
        {
            "Error_Category": "False Positive (正常誤判為釣魚)",
            "Midterm_Count": len(mid_fp),
            "Final_Count": len(fin_fp),
            "Fixed_Cases": len(fixed_fp),
            "Net_Reduction": len(mid_fp) - len(fin_fp),
            "Reduction_Rate_Pct": round((len(mid_fp) - len(fin_fp)) / max(len(mid_fp), 1) * 100, 2),
        },
        {
            "Error_Category": "False Negative (釣魚漏判為正常)",
            "Midterm_Count": len(mid_fn),
            "Final_Count": len(fin_fn),
            "Fixed_Cases": len(fixed_fn),
            "Net_Reduction": len(mid_fn) - len(fin_fn),
            "Reduction_Rate_Pct": round((len(mid_fn) - len(fin_fn)) / max(len(mid_fn), 1) * 100, 2),
        },
        {
            "Error_Category": "Total Errors (總錯誤數)",
            "Midterm_Count": len(mid_fp) + len(mid_fn),
            "Final_Count": len(fin_fp) + len(fin_fn),
            "Fixed_Cases": len(fixed_fp) + len(fixed_fn),
            "Net_Reduction": (len(mid_fp) + len(mid_fn)) - (len(fin_fp) + len(fin_fn)),
            "Reduction_Rate_Pct": round(
                ((len(mid_fp) + len(mid_fn)) - (len(fin_fp) + len(fin_fn)))
                / max(len(mid_fp) + len(mid_fn), 1)
                * 100,
                2,
            ),
        },
    ])
    summary_df.to_csv(tables_dir / "error_improvement_summary.csv", index=False, encoding="utf-8-sig")

    # 儲存成功修復的經典案例表（取 FP 與 FN 各前 8 筆）
    fixed_samples = pd.concat([
        fixed_fp.head(8).assign(Fix_Type="修復誤判 (FP -> TN)"),
        fixed_fn.head(8).assign(Fix_Type="修復漏判 (FN -> TP)"),
    ], ignore_index=True)
    fixed_table = pd.DataFrame({
        "URL": fixed_samples["url"],
        "True Label": fixed_samples["True_Label"].map({0: "Legitimate", 1: "Phishing"}),
        "Midterm Pred": fixed_samples["Midterm_Pred"].map({0: "Legitimate", 1: "Phishing"}),
        "Final Pred": fixed_samples["Final_Pred"].map({0: "Legitimate", 1: "Phishing"}),
        "Final Risk (%)": fixed_samples["Final_Risk_Score"],
        "Fix Type": fixed_samples["Fix_Type"],
    })
    fixed_table.to_csv(tables_dir / "fixed_error_cases.csv", index=False, encoding="utf-8-sig")

    # 儲存期末剩餘錯誤案例（各取前 10 筆，附動態根因診斷）
    rem_errors = pd.concat([fin_fp.head(10), fin_fn.head(10)], ignore_index=True)
    rem_table = pd.DataFrame({
        "URL": rem_errors["url"],
        "True Label": rem_errors["True_Label"].map({0: "Legitimate", 1: "Phishing"}),
        "Predicted": rem_errors["Final_Pred"].map({0: "Legitimate", 1: "Phishing"}),
        "Risk Score (%)": rem_errors["Final_Risk_Score"],
        "Error Type": [
            "False Positive (正常誤判為釣魚)" if t == 0 else "False Negative (釣魚漏判為正常)"
            for t in rem_errors["True_Label"]
        ],
        "Diagnosed Reason": [
            diagnose_reason(u, int(t), int(p))
            for u, t, p in zip(rem_errors["url"], rem_errors["True_Label"], rem_errors["Final_Pred"])
        ],
    })
    rem_table.to_csv(tables_dir / "error_cases.csv", index=False, encoding="utf-8-sig")

    print("\n📊 期中 vs 期末錯誤改善統計：")
    print("=" * 90)
    print(summary_df.to_string(index=False))
    print("=" * 90)
    print(f"💾 已儲存至 {tables_dir / 'error_improvement_summary.csv'}")
    print(f"💾 已儲存至 {tables_dir / 'fixed_error_cases.csv'}")
    print(f"💾 已儲存至 {tables_dir / 'error_cases.csv'}")


if __name__ == "__main__":
    main()
