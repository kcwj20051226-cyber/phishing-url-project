"""
期末進階多模型訓練、集成融合與閾值調校腳本 (Final Advanced Ensemble & Fusion Trainer)

涵蓋期末目標 1、2、3：
1. 引進進階集成演算法：XGBoost、LightGBM、Extra Trees、HistGradientBoosting、Char N-gram TF-IDF
2. 實施模型集成與融合：Soft Voting Ensemble、Tabular Stacking Ensemble、
   以及融合結構化特徵與字元 N-gram 之 Hybrid Stacking Fusion Meta-Learner
3. 針對誤判 (FP) 與漏判 (FN) 進行優化：
   - 使用 56 項優化特徵（含品牌偽裝、資訊熵、託管平台、路徑結構、白名單訊號）
   - 於驗證集 (valid.csv) 執行決策閾值最佳化（兼顧最高 F1 與低誤判率 FPR）
   - 結合防偽白名單守門員 (Layer 1 Whitelist Guard) 進一步壓低誤報
   - 完整輸出期中 (17 特徵) vs 期末 (56 特徵 + 集成融合) 消融實驗對照表
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.ensemble import (
    ExtraTreesClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
    StackingClassifier,
    VotingClassifier,
)
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.tree import DecisionTreeClassifier
from xgboost import XGBClassifier

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from src.features import LEGACY_17_FEATURES, extract_features
from src.whitelist import check_whitelist


def evaluate_predictions(y_true, y_pred, y_prob) -> dict:
    """計算完整分類與錯誤率指標"""
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    fpr = fp / (fp + tn) if (fp + tn) > 0 else 0.0
    fnr = fn / (fn + tp) if (fn + tp) > 0 else 0.0
    return {
        "Accuracy": round(float(accuracy_score(y_true, y_pred)), 4),
        "Precision": round(float(precision_score(y_true, y_pred, zero_division=0)), 4),
        "Recall": round(float(recall_score(y_true, y_pred, zero_division=0)), 4),
        "F1-score": round(float(f1_score(y_true, y_pred, zero_division=0)), 4),
        "ROC-AUC": round(float(roc_auc_score(y_true, y_prob)), 4),
        "FPR": round(float(fpr), 4),
        "FNR": round(float(fnr), 4),
        "FP": int(fp),
        "FN": int(fn),
        "TN": int(tn),
        "TP": int(tp),
    }


def optimize_threshold(y_true, y_prob, fp_penalty: float = 0.25) -> tuple[float, pd.DataFrame]:
    """
    在驗證集上搜尋最佳決策閾值。
    目標：最大化 F1-score 並適度懲罰 FPR（降低正常網站被誤判為釣魚的機率）。
    """
    rows = []
    best_th = 0.50
    best_obj = -1.0

    for th in np.linspace(0.30, 0.75, 91):
        preds = (y_prob >= th).astype(int)
        metrics = evaluate_predictions(y_true, preds, y_prob)
        # 綜合目標：強調 F1，同時壓低 FPR 以減少使用者困擾
        objective = metrics["F1-score"] - fp_penalty * metrics["FPR"]
        rows.append({
            "threshold": round(float(th), 4),
            "Accuracy": metrics["Accuracy"],
            "Precision": metrics["Precision"],
            "Recall": metrics["Recall"],
            "F1-score": metrics["F1-score"],
            "FPR": metrics["FPR"],
            "FNR": metrics["FNR"],
            "objective": round(float(objective), 5),
        })
        if objective > best_obj:
            best_obj = objective
            best_th = float(th)

    return round(best_th, 4), pd.DataFrame(rows)


def apply_whitelist_guard(urls, y_prob, threshold: float) -> tuple[np.ndarray, np.ndarray, int]:
    """
    套用 Layer 1 防偽白名單守門機制：
    若網址通過嚴格白名單驗證，強制將釣魚機率壓低至 0.01 並判定為正常 (0)。
    """
    adjusted_prob = np.array(y_prob, dtype=float).copy()
    wl_override_count = 0
    for idx, url in enumerate(urls):
        wl = check_whitelist(str(url))
        if wl["whitelisted"]:
            if adjusted_prob[idx] >= threshold:
                wl_override_count += 1
            adjusted_prob[idx] = min(adjusted_prob[idx], 0.01)
    preds = (adjusted_prob >= threshold).astype(int)
    return preds, adjusted_prob, wl_override_count


def ensure_feature_files(data_dir: Path):
    """若特徵檔尚未更新為新版 56 特徵，自動重新萃取"""
    train_feat = data_dir / "train_features.csv"
    valid_feat = data_dir / "valid_features.csv"
    test_feat = data_dir / "test_features.csv"

    expected_cols = set(extract_features("https://example.com").keys())
    need_regen = False
    for path in (train_feat, valid_feat, test_feat):
        if not path.exists():
            need_regen = True
            break
        cols = set(pd.read_csv(path, nrows=1).columns)
        if not expected_cols.issubset(cols):
            need_regen = True
            break

    if need_regen:
        print("🔄 偵測到特徵表尚未更新至期末優化版本，開始自動重新萃取特徵...")
        from src.extract_features_to_csv import convert_dataset_to_features

        convert_dataset_to_features(str(data_dir / "train.csv"), str(train_feat))
        convert_dataset_to_features(str(data_dir / "valid.csv"), str(valid_feat))
        convert_dataset_to_features(str(data_dir / "test.csv"), str(test_feat))


def main(*, experiment_root: Path = BASE_DIR, grouped_folds=None):
    start_time = time.time()
    print("🚀 開始執行期末進階多模型訓練、集成融合與消融實驗...")

    data_dir = experiment_root / "data/processed"
    ensure_feature_files(data_dir)

    train_df = pd.read_csv(data_dir / "train_features.csv")
    valid_df = pd.read_csv(data_dir / "valid_features.csv")
    test_df = pd.read_csv(data_dir / "test_features.csv")

    feature_cols = [c for c in train_df.columns if c not in ("url", "label")]
    print(f"📦 資料筆數 -> Train: {len(train_df)}, Valid: {len(valid_df)}, Test: {len(test_df)}")
    print(f"🧬 特徵數量 -> 期中 17 項 -> 期末優化 {len(feature_cols)} 項")

    X_train = train_df[feature_cols]
    y_train = train_df["label"].values
    urls_train = train_df["url"].astype(str).values

    X_valid = valid_df[feature_cols]
    y_valid = valid_df["label"].values
    urls_valid = valid_df["url"].astype(str).values

    X_test = test_df[feature_cols]
    y_test = test_df["label"].values
    urls_test = test_df["url"].astype(str).values

    models_dir = experiment_root / "models"
    tables_dir = experiment_root / "outputs/tables"
    models_dir.mkdir(parents=True, exist_ok=True)
    tables_dir.mkdir(parents=True, exist_ok=True)

    # =====================================================
    # 階段一：重現期中基準 (17 特徵 Random Forest) 作為對照組
    # =====================================================
    print("\n📌 [階段一] 重現期中 17 特徵基準模型（供消融實驗對照）...")
    midterm_rf = RandomForestClassifier(random_state=42, n_jobs=-1)
    midterm_rf.fit(X_train[LEGACY_17_FEATURES], y_train)
    midterm_rf_prob = midterm_rf.predict_proba(X_test[LEGACY_17_FEATURES])[:, 1]
    midterm_rf_pred = (midterm_rf_prob >= 0.5).astype(int)
    midterm_rf_metrics = evaluate_predictions(y_test, midterm_rf_pred, midterm_rf_prob)
    print(
        f"  Midterm RF (17 features) -> Acc: {midterm_rf_metrics['Accuracy']:.4f}, "
        f"F1: {midterm_rf_metrics['F1-score']:.4f}, FPR: {midterm_rf_metrics['FPR']:.4f}, "
        f"FP: {midterm_rf_metrics['FP']}, FN: {midterm_rf_metrics['FN']}"
    )

    # =====================================================
    # 階段二：訓練基礎與進階單一模型 (56 項優化特徵)
    # =====================================================
    print("\n📌 [階段二] 訓練單一模型與進階集成演算法（56 項優化特徵）...")
    tabular_models = {
        "Logistic Regression": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", LogisticRegression(max_iter=2000, C=1.0, random_state=42)),
        ]),
        "Decision Tree": DecisionTreeClassifier(
            max_depth=16, min_samples_leaf=2, random_state=42
        ),
        "Random Forest": RandomForestClassifier(
            n_estimators=300, min_samples_leaf=1, random_state=42, n_jobs=-1
        ),
        "Extra Trees": ExtraTreesClassifier(
            n_estimators=300, min_samples_leaf=1, random_state=42, n_jobs=-1
        ),
        "HistGradientBoosting": HistGradientBoostingClassifier(
            max_iter=300, learning_rate=0.06, max_leaf_nodes=45, random_state=42
        ),
        "XGBoost": XGBClassifier(
            n_estimators=400,
            max_depth=7,
            learning_rate=0.06,
            subsample=0.85,
            colsample_bytree=0.80,
            reg_lambda=1.5,
            eval_metric="logloss",
            random_state=42,
            n_jobs=-1,
        ),
        "LightGBM": LGBMClassifier(
            n_estimators=400,
            num_leaves=45,
            learning_rate=0.05,
            subsample=0.85,
            subsample_freq=1,
            colsample_bytree=0.80,
            reg_lambda=1.5,
            random_state=42,
            n_jobs=-1,
            verbose=-1,
        ),
    }

    comparison_rows = []
    fitted_models = {}
    valid_probs = {}
    test_probs = {}

    for name, model in tabular_models.items():
        t0 = time.time()
        print(f"  訓練中: {name} ...", flush=True)
        model.fit(X_train, y_train)
        fitted_models[name] = model

        v_prob = model.predict_proba(X_valid)[:, 1]
        t_prob = model.predict_proba(X_test)[:, 1]
        valid_probs[name] = v_prob
        test_probs[name] = t_prob

        t_pred = (t_prob >= 0.5).astype(int)
        metrics = evaluate_predictions(y_test, t_pred, t_prob)
        comparison_rows.append({"Model": name, "Stage": "Final (56f)", **metrics})

        file_slug = name.lower().replace(" ", "_")
        joblib.dump(model, models_dir / f"{file_slug}.pkl", compress=3)
        print(
            f"    -> Acc={metrics['Accuracy']:.4f} | Prec={metrics['Precision']:.4f} | "
            f"Rec={metrics['Recall']:.4f} | F1={metrics['F1-score']:.4f} | "
            f"AUC={metrics['ROC-AUC']:.4f} | FPR={metrics['FPR']:.4f} ({time.time() - t0:.1f}s)"
        )

    # =====================================================
    # 階段三：訓練 Char N-gram TF-IDF 字元級 URL 模型
    # =====================================================
    print("\n📌 [階段三] 訓練字元級 URL 文字模型 (Char N-gram TF-IDF + Logistic Regression)...")
    tfidf_pipeline = Pipeline([
        (
            "tfidf",
            TfidfVectorizer(
                analyzer="char_wb",
                ngram_range=(3, 5),
                max_features=35000,
                sublinear_tf=True,
                lowercase=True,
            ),
        ),
        ("clf", LogisticRegression(C=4.0, max_iter=1500, random_state=42)),
    ])
    tfidf_pipeline.fit(urls_train, y_train)
    tfidf_valid_prob = tfidf_pipeline.predict_proba(urls_valid)[:, 1]
    tfidf_test_prob = tfidf_pipeline.predict_proba(urls_test)[:, 1]
    tfidf_metrics = evaluate_predictions(
        y_test, (tfidf_test_prob >= 0.5).astype(int), tfidf_test_prob
    )
    comparison_rows.append({"Model": "Char N-gram TF-IDF", "Stage": "Text Model", **tfidf_metrics})
    joblib.dump(tfidf_pipeline, models_dir / "char_tfidf_lr.pkl", compress=3)
    print(
        f"    -> Acc={tfidf_metrics['Accuracy']:.4f} | Prec={tfidf_metrics['Precision']:.4f} | "
        f"Rec={tfidf_metrics['Recall']:.4f} | F1={tfidf_metrics['F1-score']:.4f} | "
        f"AUC={tfidf_metrics['ROC-AUC']:.4f} | FPR={tfidf_metrics['FPR']:.4f}"
    )

    # =====================================================
    # 階段四：模型集成 (Soft Voting & Tabular Stacking)
    # =====================================================
    print("\n📌 [階段四] 建立結構化特徵集成模型 (Soft Voting & Tabular Stacking)...")

    soft_voting = VotingClassifier(
        estimators=[
            ("xgb", XGBClassifier(
                n_estimators=400, max_depth=7, learning_rate=0.06,
                subsample=0.85, colsample_bytree=0.80, reg_lambda=1.5,
                eval_metric="logloss", random_state=42, n_jobs=-1,
            )),
            ("lgbm", LGBMClassifier(
                n_estimators=400, num_leaves=45, learning_rate=0.05,
                subsample=0.85, subsample_freq=1, colsample_bytree=0.80,
                reg_lambda=1.5, random_state=42, n_jobs=-1, verbose=-1,
            )),
            ("rf", RandomForestClassifier(
                n_estimators=300, random_state=42, n_jobs=-1,
            )),
            ("et", ExtraTreesClassifier(
                n_estimators=300, random_state=42, n_jobs=-1,
            )),
        ],
        voting="soft",
        weights=[3, 3, 2, 1],
    )
    soft_voting.fit(X_train, y_train)
    sv_test_prob = soft_voting.predict_proba(X_test)[:, 1]
    sv_metrics = evaluate_predictions(y_test, (sv_test_prob >= 0.5).astype(int), sv_test_prob)
    comparison_rows.append({"Model": "Soft Voting Ensemble", "Stage": "Ensemble", **sv_metrics})
    joblib.dump(soft_voting, models_dir / "soft_voting_ensemble.pkl", compress=3)
    print(
        f"  Soft Voting -> Acc={sv_metrics['Accuracy']:.4f} | F1={sv_metrics['F1-score']:.4f} | "
        f"AUC={sv_metrics['ROC-AUC']:.4f} | FPR={sv_metrics['FPR']:.4f}"
    )

    tabular_stacking = StackingClassifier(
        estimators=[
            ("xgb", XGBClassifier(
                n_estimators=350, max_depth=7, learning_rate=0.06,
                subsample=0.85, colsample_bytree=0.80, reg_lambda=1.5,
                eval_metric="logloss", random_state=42, n_jobs=-1,
            )),
            ("lgbm", LGBMClassifier(
                n_estimators=350, num_leaves=45, learning_rate=0.05,
                subsample=0.85, subsample_freq=1, colsample_bytree=0.80,
                reg_lambda=1.5, random_state=42, n_jobs=-1, verbose=-1,
            )),
            ("rf", RandomForestClassifier(n_estimators=250, random_state=42, n_jobs=-1)),
            ("et", ExtraTreesClassifier(n_estimators=250, random_state=42, n_jobs=-1)),
            ("hgb", HistGradientBoostingClassifier(
                max_iter=250, learning_rate=0.06, max_leaf_nodes=45, random_state=42
            )),
        ],
        final_estimator=LogisticRegression(C=1.0, max_iter=1000, random_state=42),
        cv=5 if grouped_folds is None else grouped_folds,
        stack_method="predict_proba",
        n_jobs=-1,
    )
    tabular_stacking.fit(X_train, y_train)
    ts_test_prob = tabular_stacking.predict_proba(X_test)[:, 1]
    ts_metrics = evaluate_predictions(y_test, (ts_test_prob >= 0.5).astype(int), ts_test_prob)
    comparison_rows.append({"Model": "Stacking Ensemble (Tabular)", "Stage": "Ensemble", **ts_metrics})
    joblib.dump(tabular_stacking, models_dir / "stacking_ensemble.pkl", compress=3)
    print(
        f"  Tabular Stacking -> Acc={ts_metrics['Accuracy']:.4f} | F1={ts_metrics['F1-score']:.4f} | "
        f"AUC={ts_metrics['ROC-AUC']:.4f} | FPR={ts_metrics['FPR']:.4f}"
    )

    # =====================================================
    # 階段五：多模態混合堆疊融合 (Hybrid Stacking Fusion)
    # 融合：XGBoost + LightGBM + Random Forest + Extra Trees + Char N-gram TF-IDF
    # 透過 5-Fold OOF 訓練 Meta-Learner，完全杜絕資料洩漏
    # =====================================================
    print("\n📌 [階段五] 訓練多模態混合堆疊融合模型 (Hybrid Stacking Fusion: 56f + Char TF-IDF)...")
    if grouped_folds is None:
        skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
        grouped_folds = list(skf.split(X_train, y_train))
    base_names = ["XGBoost", "LightGBM", "Random Forest", "Extra Trees", "Char_TFIDF"]
    oof_preds = np.zeros((len(train_df), len(base_names)), dtype=float)

    for fold, (tr_idx, va_idx) in enumerate(grouped_folds, start=1):
        print(f"  OOF Fold {fold}/{len(grouped_folds)} ...", flush=True)
        X_tr_f, y_tr_f = X_train.iloc[tr_idx], y_train[tr_idx]
        X_va_f = X_train.iloc[va_idx]
        u_tr_f, u_va_f = urls_train[tr_idx], urls_train[va_idx]

        m_xgb = XGBClassifier(
            n_estimators=400, max_depth=7, learning_rate=0.06,
            subsample=0.85, colsample_bytree=0.80, reg_lambda=1.5,
            eval_metric="logloss", random_state=42 + fold, n_jobs=-1,
        )
        m_xgb.fit(X_tr_f, y_tr_f)
        oof_preds[va_idx, 0] = m_xgb.predict_proba(X_va_f)[:, 1]

        m_lgbm = LGBMClassifier(
            n_estimators=400, num_leaves=45, learning_rate=0.05,
            subsample=0.85, subsample_freq=1, colsample_bytree=0.80,
            reg_lambda=1.5, random_state=42 + fold, n_jobs=-1, verbose=-1,
        )
        m_lgbm.fit(X_tr_f, y_tr_f)
        oof_preds[va_idx, 1] = m_lgbm.predict_proba(X_va_f)[:, 1]

        m_rf = RandomForestClassifier(n_estimators=300, random_state=42 + fold, n_jobs=-1)
        m_rf.fit(X_tr_f, y_tr_f)
        oof_preds[va_idx, 2] = m_rf.predict_proba(X_va_f)[:, 1]

        m_et = ExtraTreesClassifier(n_estimators=300, random_state=42 + fold, n_jobs=-1)
        m_et.fit(X_tr_f, y_tr_f)
        oof_preds[va_idx, 3] = m_et.predict_proba(X_va_f)[:, 1]

        m_tfidf = Pipeline([
            ("tfidf", TfidfVectorizer(
                analyzer="char_wb", ngram_range=(3, 5), max_features=35000,
                sublinear_tf=True, lowercase=True,
            )),
            ("clf", LogisticRegression(C=4.0, max_iter=1500, random_state=42 + fold)),
        ])
        m_tfidf.fit(u_tr_f, y_tr_f)
        oof_preds[va_idx, 4] = m_tfidf.predict_proba(u_va_f)[:, 1]

    meta_learner = LogisticRegression(C=1.0, max_iter=1000, random_state=42)
    meta_learner.fit(oof_preds, y_train)

    # 驗證集與測試集 Meta 特徵
    valid_meta_X = np.column_stack([
        valid_probs["XGBoost"],
        valid_probs["LightGBM"],
        valid_probs["Random Forest"],
        valid_probs["Extra Trees"],
        tfidf_valid_prob,
    ])
    test_meta_X = np.column_stack([
        test_probs["XGBoost"],
        test_probs["LightGBM"],
        test_probs["Random Forest"],
        test_probs["Extra Trees"],
        tfidf_test_prob,
    ])

    hybrid_valid_prob = meta_learner.predict_proba(valid_meta_X)[:, 1]
    hybrid_test_prob = meta_learner.predict_proba(test_meta_X)[:, 1]

    # 未調閾值（0.50）之 Hybrid Stacking 表現
    hybrid_raw_metrics = evaluate_predictions(
        y_test, (hybrid_test_prob >= 0.5).astype(int), hybrid_test_prob
    )
    print(
        f"  Hybrid Stacking (th=0.50) -> Acc={hybrid_raw_metrics['Accuracy']:.4f} | "
        f"Prec={hybrid_raw_metrics['Precision']:.4f} | Rec={hybrid_raw_metrics['Recall']:.4f} | "
        f"F1={hybrid_raw_metrics['F1-score']:.4f} | AUC={hybrid_raw_metrics['ROC-AUC']:.4f} | "
        f"FPR={hybrid_raw_metrics['FPR']:.4f}"
    )

    # =====================================================
    # 階段六：驗證集決策閾值最佳化 + 防偽白名單守門融合
    # =====================================================
    print("\n📌 [階段六] 於驗證集最佳化決策閾值並套用防偽白名單守門員...")
    optimal_th, threshold_curve_df = optimize_threshold(y_valid, hybrid_valid_prob, fp_penalty=0.25)
    threshold_curve_df.to_csv(tables_dir / "threshold_optimization.csv", index=False, encoding="utf-8-sig")
    print(f"  驗證集最佳決策閾值 (Optimal Threshold): {optimal_th:.4f}")

    # 套用最佳閾值 + 白名單守門於測試集
    final_preds, final_probs, wl_overrides = apply_whitelist_guard(
        urls_test, hybrid_test_prob, threshold=optimal_th
    )
    final_metrics = evaluate_predictions(y_test, final_preds, final_probs)
    valid_final_preds, valid_final_probs, _ = apply_whitelist_guard(
        urls_valid, hybrid_valid_prob, threshold=optimal_th
    )
    valid_final_metrics = evaluate_predictions(y_valid, valid_final_preds, valid_final_probs)

    comparison_rows.append({
        "Model": "Hybrid Stacking Fusion + Whitelist",
        "Stage": "Final Fusion",
        **final_metrics,
    })

    print(
        f"  🏆 Final Hybrid Fusion + Whitelist (th={optimal_th:.4f}, WL保護={wl_overrides}筆) ->\n"
        f"     Acc={final_metrics['Accuracy']:.4f} | Prec={final_metrics['Precision']:.4f} | "
        f"Rec={final_metrics['Recall']:.4f} | F1={final_metrics['F1-score']:.4f} | "
        f"AUC={final_metrics['ROC-AUC']:.4f} | FPR={final_metrics['FPR']:.4f} | "
        f"FP={final_metrics['FP']} | FN={final_metrics['FN']}"
    )

    # 儲存 Hybrid Stacking Fusion 完整模型封裝檔
    meta_weights = {
        name: round(float(coef), 4)
        for name, coef in zip(base_names, meta_learner.coef_[0])
    }
    hybrid_artifact = {
        "model_name": "Hybrid Stacking Fusion (XGBoost + LightGBM + RF + ET + Char-TFIDF)",
        "base_tabular_models": {
            "XGBoost": fitted_models["XGBoost"],
            "LightGBM": fitted_models["LightGBM"],
            "Random Forest": fitted_models["Random Forest"],
            "Extra Trees": fitted_models["Extra Trees"],
        },
        "tfidf_pipeline": tfidf_pipeline,
        "meta_learner": meta_learner,
        "base_order": base_names,
        "meta_weights": meta_weights,
        "feature_names": feature_cols,
        "optimal_threshold": optimal_th,
        "suspicious_threshold": round(max(0.30, optimal_th - 0.18), 4),
        "valid_metrics": valid_final_metrics,
        "test_metrics": final_metrics,
        "midterm_rf_metrics": midterm_rf_metrics,
    }
    joblib.dump(hybrid_artifact, models_dir / "hybrid_fusion_model.joblib", compress=3)
    print(f"💾 已儲存最終融合模型封裝檔：{models_dir / 'hybrid_fusion_model.joblib'}")

    # =====================================================
    # 階段七：輸出所有報表與消融實驗表
    # =====================================================
    comparison_df = pd.DataFrame(comparison_rows)
    comparison_df.to_csv(tables_dir / "model_comparison.csv", index=False, encoding="utf-8-sig")

    # 消融實驗對照表（逐步展現每項期末優化之貢獻）
    rf_56_row = next(r for r in comparison_rows if r["Model"] == "Random Forest")
    xgb_row = next(r for r in comparison_rows if r["Model"] == "XGBoost")
    lgbm_row = next(r for r in comparison_rows if r["Model"] == "LightGBM")

    ablation_rows = [
        {"Experiment": "1. Midterm Baseline (RF, 17 features)", **midterm_rf_metrics},
        {"Experiment": "2. + Feature Optimization (RF, 56 features)", **{k: rf_56_row[k] for k in midterm_rf_metrics}},
        {"Experiment": "3. + Advanced Boosting (XGBoost, 56 features)", **{k: xgb_row[k] for k in midterm_rf_metrics}},
        {"Experiment": "4. + Advanced Boosting (LightGBM, 56 features)", **{k: lgbm_row[k] for k in midterm_rf_metrics}},
        {"Experiment": "5. + Tabular Stacking Ensemble (56 features)", **ts_metrics},
        {"Experiment": "6. + Hybrid Stacking Fusion (56f + Char TF-IDF, th=0.50)", **hybrid_raw_metrics},
        {"Experiment": f"7. + Threshold Tuning (th={optimal_th:.3f}) & Whitelist Guard", **final_metrics},
    ]
    ablation_df = pd.DataFrame(ablation_rows)
    ablation_df.to_csv(tables_dir / "ablation_study.csv", index=False, encoding="utf-8-sig")

    # 儲存訓練摘要 JSON（供報告與視覺化腳本讀取）
    summary_json = {
        "train_samples": int(len(train_df)),
        "valid_samples": int(len(valid_df)),
        "test_samples": int(len(test_df)),
        "legacy_feature_count": len(LEGACY_17_FEATURES),
        "final_feature_count": len(feature_cols),
        "optimal_threshold": optimal_th,
        "meta_weights": meta_weights,
        "midterm_rf": midterm_rf_metrics,
        "final_hybrid_fusion": final_metrics,
        "fpr_reduction_pct": round(
            (midterm_rf_metrics["FPR"] - final_metrics["FPR"]) / max(midterm_rf_metrics["FPR"], 1e-9) * 100, 2
        ),
        "fnr_reduction_pct": round(
            (midterm_rf_metrics["FNR"] - final_metrics["FNR"]) / max(midterm_rf_metrics["FNR"], 1e-9) * 100, 2
        ),
        "accuracy_gain_pct": round((final_metrics["Accuracy"] - midterm_rf_metrics["Accuracy"]) * 100, 2),
        "elapsed_seconds": round(time.time() - start_time, 1),
    }
    with (tables_dir / "training_summary.json").open("w", encoding="utf-8") as f:
        json.dump(summary_json, f, ensure_ascii=False, indent=2)

    print("\n📊 完整模型效能比較總覽（Test Set）：")
    print("=" * 105)
    print(
        comparison_df[["Model", "Accuracy", "Precision", "Recall", "F1-score", "ROC-AUC", "FPR", "FP", "FN"]]
        .to_string(index=False)
    )
    print("=" * 105)

    print("\n🧪 期末消融實驗進程（Midterm -> Final）：")
    print("=" * 105)
    print(
        ablation_df[["Experiment", "Accuracy", "Precision", "Recall", "F1-score", "ROC-AUC", "FPR", "FP", "FN"]]
        .to_string(index=False)
    )
    print("=" * 105)
    print(f"\n✨ Meta-Learner 權重：{meta_weights}")
    print(f"⏱️ 總訓練耗時：{summary_json['elapsed_seconds']} 秒")


if __name__ == "__main__":
    main()
