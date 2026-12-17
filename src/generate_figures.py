"""
期末視覺化圖表產生腳本 (Final Publication-Grade Visualization Suite)

輸出圖表至 outputs/figures/：
  1. model_comparison.png            - 完整模型效能比較（Accuracy / Precision / Recall / F1 / ROC-AUC）
  2. ablation_progression.png        - 期中基準 -> 期末最終融合之消融實驗進程（含 FPR 下降趨勢）
  3. confusion_matrix_comparison.png - 期中 Random Forest vs 期末 Hybrid Fusion 並列混淆矩陣
  4. confusion_matrix_rf.png         - 期末主力 Hybrid Fusion 模型混淆矩陣（向下相容舊路徑）
  5. roc_pr_curves.png               - 各主力模型 ROC 與 Precision-Recall 曲線比較
  6. threshold_optimization.png      - 驗證集決策閾值最佳化曲線（F1 / Precision / Recall / FPR）
  7. feature_importance_rf.png       - Top 15 特徵重要度排行（標註期中既有 vs 期末新增特徵）
  8. label_distribution.png          - 資料集 Train/Valid/Test 類別分布圖
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    auc,
    confusion_matrix,
    precision_recall_curve,
    roc_curve,
)

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.features import LEGACY_17_FEATURES
from src.whitelist import check_whitelist

plt.rcParams["font.sans-serif"] = ["DejaVu Sans", "Arial"]
plt.rcParams["axes.unicode_minus"] = False
sns.set_theme(style="whitegrid")


def main():
    print("🎨 開始繪製期末完整視覺化圖表...")

    figures_dir = BASE_DIR / "outputs/figures"
    tables_dir = BASE_DIR / "outputs/tables"
    figures_dir.mkdir(parents=True, exist_ok=True)

    train_df = pd.read_csv(BASE_DIR / "data/processed/train_features.csv")
    valid_df = pd.read_csv(BASE_DIR / "data/processed/valid_features.csv")
    test_df = pd.read_csv(BASE_DIR / "data/processed/test_features.csv")

    hybrid_artifact = joblib.load(BASE_DIR / "models/hybrid_fusion_model.joblib")
    feature_names = hybrid_artifact["feature_names"]
    X_test = test_df[feature_names]
    y_test = test_df["label"].values
    urls_test = test_df["url"].astype(str).values

    # 計算期中基準 RF (17f) 與期末 Hybrid Fusion 預測
    midterm_rf = RandomForestClassifier(random_state=42, n_jobs=-1)
    midterm_rf.fit(train_df[LEGACY_17_FEATURES], train_df["label"].values)
    mid_prob = midterm_rf.predict_proba(test_df[LEGACY_17_FEATURES])[:, 1]
    mid_pred = (mid_prob >= 0.5).astype(int)

    base_probs = {}
    meta_cols = []
    for name in hybrid_artifact["base_order"]:
        if name == "Char_TFIDF":
            p = hybrid_artifact["tfidf_pipeline"].predict_proba(urls_test)[:, 1]
            base_probs["Char N-gram TF-IDF"] = p
        else:
            p = hybrid_artifact["base_tabular_models"][name].predict_proba(X_test)[:, 1]
            base_probs[name] = p
        meta_cols.append(p)

    fin_prob = hybrid_artifact["meta_learner"].predict_proba(np.column_stack(meta_cols))[:, 1]
    th = float(hybrid_artifact["optimal_threshold"])
    for i, u in enumerate(urls_test):
        if check_whitelist(u)["whitelisted"]:
            fin_prob[i] = min(fin_prob[i], 0.01)
    fin_pred = (fin_prob >= th).astype(int)

    # ---------------------------------------------------------
    # 圖表 1：完整模型效能比較圖 (model_comparison.png)
    # ---------------------------------------------------------
    comp_csv = tables_dir / "model_comparison.csv"
    if comp_csv.exists():
        print("  1/8 繪製 model_comparison.png ...")
        df_comp = pd.read_csv(comp_csv)
        df_comp = df_comp.sort_values("F1-score", ascending=True)

        fig, ax = plt.subplots(figsize=(11, 6.5))
        y_pos = np.arange(len(df_comp))
        bar_h = 0.25

        ax.barh(y_pos - bar_h, df_comp["Accuracy"], height=bar_h, label="Accuracy", color="#3b82f6")
        ax.barh(y_pos, df_comp["F1-score"], height=bar_h, label="F1-score", color="#10b981")
        ax.barh(y_pos + bar_h, df_comp["ROC-AUC"], height=bar_h, label="ROC-AUC", color="#8b5cf6")

        for idx, row in enumerate(df_comp.itertuples()):
            ax.text(row._6 + 0.004, idx, f"{row._6:.4f}", va="center", fontsize=8.5, fontweight="bold", color="#065f46")

        ax.set_yticks(y_pos)
        ax.set_yticklabels(df_comp["Model"], fontsize=10)
        ax.set_xlim(0.70, 1.03)
        ax.set_xlabel("Score", fontsize=11)
        ax.set_title("Model Performance Comparison (Final 56 Features & Ensembles)", fontsize=14, fontweight="bold", pad=14)
        ax.legend(loc="lower right", frameon=True)
        plt.tight_layout()
        plt.savefig(figures_dir / "model_comparison.png", dpi=300)
        plt.close()

    # ---------------------------------------------------------
    # 圖表 2：期中 -> 期末消融實驗進程圖 (ablation_progression.png)
    # ---------------------------------------------------------
    ablation_csv = tables_dir / "ablation_study.csv"
    if ablation_csv.exists():
        print("  2/8 繪製 ablation_progression.png ...")
        df_ab = pd.read_csv(ablation_csv)
        short_labels = [
            "1. Midterm RF\n(17 feat)",
            "2. +Feat Opt\n(RF 56f)",
            "3. +XGBoost\n(56f)",
            "4. +LightGBM\n(56f)",
            "5. +Tabular\nStacking",
            "6. +Hybrid\nFusion",
            "7. +Threshold\n& Whitelist",
        ][: len(df_ab)]

        fig, ax1 = plt.subplots(figsize=(12, 6))
        x = np.arange(len(df_ab))
        bars = ax1.bar(x - 0.16, df_ab["Accuracy"] * 100, width=0.32, label="Accuracy (%)", color="#2563eb", alpha=0.9)
        bars2 = ax1.bar(x + 0.16, df_ab["F1-score"] * 100, width=0.32, label="F1-score (%)", color="#10b981", alpha=0.9)

        ax1.set_ylabel("Accuracy & F1-score (%)", fontsize=11, fontweight="bold")
        ax1.set_ylim(84, 101)
        ax1.set_xticks(x)
        ax1.set_xticklabels(short_labels, fontsize=9.5)

        for b in bars2:
            h = b.get_height()
            ax1.text(b.get_x() + b.get_width() / 2, h + 0.3, f"{h:.2f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#047857")

        ax2 = ax1.twinx()
        ax2.plot(x, df_ab["FPR"] * 100, color="#ef4444", marker="o", linewidth=2.5, markersize=8, label="False Positive Rate (%)")
        ax2.set_ylabel("False Positive Rate - FPR (%)", fontsize=11, fontweight="bold", color="#dc2626")
        ax2.set_ylim(0, max(df_ab["FPR"] * 100) * 1.45 + 1)
        ax2.tick_params(axis="y", labelcolor="#dc2626")
        ax2.grid(False)

        for i, fpr_val in enumerate(df_ab["FPR"] * 100):
            ax2.text(i, fpr_val + 0.45, f"{fpr_val:.2f}%", ha="center", fontsize=8.5, fontweight="bold", color="#b91c1c")

        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", frameon=True)
        plt.title("Ablation Study: Midterm Baseline to Final Hybrid Fusion + Whitelist", fontsize=14, fontweight="bold", pad=14)
        plt.tight_layout()
        plt.savefig(figures_dir / "ablation_progression.png", dpi=300)
        plt.close()

    # ---------------------------------------------------------
    # 圖表 3 & 4：並列混淆矩陣對照 & 最終模型混淆矩陣
    # ---------------------------------------------------------
    print("  3/8 繪製 confusion_matrix_comparison.png & confusion_matrix_rf.png ...")
    cm_mid = confusion_matrix(y_test, mid_pred)
    cm_fin = confusion_matrix(y_test, fin_pred)

    fig, axes = plt.subplots(1, 2, figsize=(13, 5.5))
    sns.heatmap(
        cm_mid, annot=True, fmt="d", cmap="Oranges", cbar=False, ax=axes[0],
        xticklabels=["Legitimate", "Phishing"], yticklabels=["Legitimate", "Phishing"],
        annot_kws={"size": 15, "weight": "bold"},
    )
    axes[0].set_title(f"Midterm Random Forest (17 Features)\nFP={cm_mid[0,1]} | FN={cm_mid[1,0]}", fontsize=12.5, fontweight="bold")
    axes[0].set_xlabel("Predicted Label")
    axes[0].set_ylabel("True Label")

    sns.heatmap(
        cm_fin, annot=True, fmt="d", cmap="Blues", cbar=False, ax=axes[1],
        xticklabels=["Legitimate", "Phishing"], yticklabels=["Legitimate", "Phishing"],
        annot_kws={"size": 15, "weight": "bold"},
    )
    axes[1].set_title(f"Final Hybrid Stacking Fusion + Whitelist\nFP={cm_fin[0,1]} | FN={cm_fin[1,0]}", fontsize=12.5, fontweight="bold")
    axes[1].set_xlabel("Predicted Label")
    axes[1].set_ylabel("True Label")

    plt.suptitle("Confusion Matrix Improvement: Midterm vs Final", fontsize=15, fontweight="bold", y=1.02)
    plt.tight_layout()
    plt.savefig(figures_dir / "confusion_matrix_comparison.png", dpi=300, bbox_inches="tight")
    plt.close()

    # 同步更新 confusion_matrix_rf.png（保留舊檔名相容）
    plt.figure(figsize=(7, 6))
    sns.heatmap(
        cm_fin, annot=True, fmt="d", cmap="Blues", cbar=False,
        xticklabels=["Legitimate", "Phishing"], yticklabels=["Legitimate", "Phishing"],
        annot_kws={"size": 15, "weight": "bold"},
    )
    plt.title("Final Hybrid Stacking Fusion - Confusion Matrix", fontsize=14, fontweight="bold", pad=14)
    plt.xlabel("Predicted Label", fontsize=12)
    plt.ylabel("True Label", fontsize=12)
    plt.tight_layout()
    plt.savefig(figures_dir / "confusion_matrix_rf.png", dpi=300)
    plt.close()

    # ---------------------------------------------------------
    # 圖表 5：ROC 與 Precision-Recall 曲線比較 (roc_pr_curves.png)
    # ---------------------------------------------------------
    print("  4/8 繪製 roc_pr_curves.png ...")
    curve_models = [
        ("Midterm RF (17f)", mid_prob, "--", "#94a3b8"),
        ("Random Forest (56f)", base_probs["Random Forest"], "-", "#3b82f6"),
        ("XGBoost (56f)", base_probs["XGBoost"], "-", "#f59e0b"),
        ("LightGBM (56f)", base_probs["LightGBM"], "-", "#10b981"),
        ("Char N-gram TF-IDF", base_probs["Char N-gram TF-IDF"], "-.", "#8b5cf6"),
        ("Final Hybrid Fusion", fin_prob, "-", "#dc2626"),
    ]

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.8))
    for label, probs, style, color in curve_models:
        fpr_c, tpr_c, _ = roc_curve(y_test, probs)
        roc_val = auc(fpr_c, tpr_c)
        lw = 2.8 if "Final" in label else 1.8
        axes[0].plot(fpr_c, tpr_c, linestyle=style, color=color, linewidth=lw, label=f"{label} (AUC={roc_val:.4f})")

        prec_c, rec_c, _ = precision_recall_curve(y_test, probs)
        pr_val = auc(rec_c, prec_c)
        axes[1].plot(rec_c, prec_c, linestyle=style, color=color, linewidth=lw, label=f"{label} (AP={pr_val:.4f})")

    axes[0].plot([0, 1], [0, 1], "k:", alpha=0.4)
    axes[0].set_title("ROC Curve Comparison", fontsize=13, fontweight="bold")
    axes[0].set_xlabel("False Positive Rate (FPR)")
    axes[0].set_ylabel("True Positive Rate (Recall)")
    axes[0].legend(loc="lower right", fontsize=9)

    axes[1].set_title("Precision-Recall Curve Comparison", fontsize=13, fontweight="bold")
    axes[1].set_xlabel("Recall")
    axes[1].set_ylabel("Precision")
    axes[1].legend(loc="lower left", fontsize=9)

    plt.tight_layout()
    plt.savefig(figures_dir / "roc_pr_curves.png", dpi=300)
    plt.close()

    # ---------------------------------------------------------
    # 圖表 6：驗證集決策閾值最佳化曲線 (threshold_optimization.png)
    # ---------------------------------------------------------
    th_csv = tables_dir / "threshold_optimization.csv"
    if th_csv.exists():
        print("  5/8 繪製 threshold_optimization.png ...")
        df_th = pd.read_csv(th_csv)
        plt.figure(figsize=(10, 5.8))
        plt.plot(df_th["threshold"], df_th["F1-score"], label="F1-score", linewidth=2.4, color="#10b981")
        plt.plot(df_th["threshold"], df_th["Precision"], label="Precision", linewidth=2.0, color="#3b82f6")
        plt.plot(df_th["threshold"], df_th["Recall"], label="Recall", linewidth=2.0, color="#f59e0b")
        plt.plot(df_th["threshold"], df_th["FPR"], label="FPR (False Positive Rate)", linewidth=2.4, linestyle="--", color="#ef4444")
        plt.axvline(th, color="#111827", linestyle=":", linewidth=2.0, label=f"Optimal Threshold = {th:.2f}")
        plt.title("Validation Set Decision Threshold Calibration", fontsize=14, fontweight="bold", pad=12)
        plt.xlabel("Decision Threshold", fontsize=11)
        plt.ylabel("Metric Value", fontsize=11)
        plt.ylim(0, 1.05)
        plt.legend(loc="center left", frameon=True)
        plt.tight_layout()
        plt.savefig(figures_dir / "threshold_optimization.png", dpi=300)
        plt.close()

    # ---------------------------------------------------------
    # 圖表 7：Top 15 特徵重要度排行（標示期末新增優化特徵）
    # ---------------------------------------------------------
    print("  6/8 繪製 feature_importance_rf.png ...")
    xgb_model = hybrid_artifact["base_tabular_models"]["XGBoost"]
    rf_model = hybrid_artifact["base_tabular_models"]["Random Forest"]
    # 結合 XGBoost 與 Random Forest 正規化重要度，避免單一模型偏差
    imp_xgb = xgb_model.feature_importances_ / max(xgb_model.feature_importances_.sum(), 1e-9)
    imp_rf = rf_model.feature_importances_ / max(rf_model.feature_importances_.sum(), 1e-9)
    avg_imp = 0.5 * imp_xgb + 0.5 * imp_rf

    feat_df = pd.DataFrame({
        "Feature": feature_names,
        "Importance": avg_imp,
        "Source": ["Midterm (17f)" if f in LEGACY_17_FEATURES else "Final Optimized (New)" for f in feature_names],
    }).sort_values("Importance", ascending=False).head(15)

    plt.figure(figsize=(10.5, 6.8))
    palette = {"Midterm (17f)": "#64748b", "Final Optimized (New)": "#10b981"}
    sns.barplot(data=feat_df, x="Importance", y="Feature", hue="Source", dodge=False, palette=palette)
    plt.title("Top 15 Feature Importances (XGBoost + RF Average)", fontsize=14, fontweight="bold", pad=12)
    plt.xlabel("Normalized Importance Score", fontsize=11)
    plt.ylabel("Feature Name", fontsize=11)
    plt.legend(title="Feature Origin", loc="lower right")
    plt.tight_layout()
    plt.savefig(figures_dir / "feature_importance_rf.png", dpi=300)
    plt.close()

    # ---------------------------------------------------------
    # 圖表 8：資料集切分與類別分布圖 (label_distribution.png)
    # ---------------------------------------------------------
    print("  7/8 繪製 label_distribution.png ...")
    split_stats = pd.DataFrame({
        "Split": ["Train (70%)", "Valid (15%)", "Test (15%)"],
        "Legitimate (0)": [
            int((train_df["label"] == 0).sum()),
            int((valid_df["label"] == 0).sum()),
            int((test_df["label"] == 0).sum()),
        ],
        "Phishing (1)": [
            int((train_df["label"] == 1).sum()),
            int((valid_df["label"] == 1).sum()),
            int((test_df["label"] == 1).sum()),
        ],
    })
    split_melted = split_stats.melt(id_vars="Split", var_name="Class", value_name="Count")
    plt.figure(figsize=(8.5, 5.2))
    ax = sns.barplot(data=split_melted, x="Split", y="Count", hue="Class", palette=["#3b82f6", "#ef4444"])
    for container in ax.containers:
        ax.bar_label(container, fmt="%d", padding=3, fontsize=9.5, fontweight="bold")
    plt.title("Dataset Split & Class Distribution (Balanced 50/50)", fontsize=14, fontweight="bold", pad=12)
    plt.ylabel("Number of URLs")
    plt.xlabel("")
    plt.tight_layout()
    plt.savefig(figures_dir / "label_distribution.png", dpi=300)
    plt.close()

    print("\n🎉 全部 8 張期末高解析視覺化圖表已成功輸出至 outputs/figures/！")


if __name__ == "__main__":
    main()
