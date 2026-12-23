"""Paired URL/HTML evaluation on UCI 967. No network requests or production model writes."""
import argparse
import hashlib
import json
from urllib.parse import urlsplit
from pathlib import Path

import numpy as np
import pandas as pd
from lightgbm import LGBMClassifier
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from threadpoolctl import threadpool_limits
from xgboost import XGBClassifier

from src.compare_v4_features import ALL_FEATURES
from src.evaluate_unseen_domains import get_domain_group, split_domains
from src.features import extract_features
from src.train_models import evaluate_predictions

OUT = Path(__file__).resolve().parents[1] / "outputs/url_html_fusion"


def prepare(path, size):
    df = pd.read_csv(path, usecols=["URL", "label", *ALL_FEATURES], encoding="utf-8-sig")
    n = len(df)
    df = df.rename(columns={"URL": "url"})
    df["url"] = df.url.str.strip()
    df = df.dropna().loc[lambda d: d.label.isin([0, 1]) & d.url.ne("")]
    # Discard ambiguous labels before retaining a single row per URL.
    df = df[df.groupby("url").label.transform("nunique") == 1].drop_duplicates("url")
    df["label"] = 1 - df.label.astype(int)
    df["group"] = df.url.map(get_domain_group)
    df = df.dropna(subset=["group"])
    info = dict(source=n, eligible=len(df), sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    if size and size < len(df):
        df, _ = train_test_split(df, train_size=size, stratify=df.label, random_state=42)
    df = df.reset_index(drop=True)
    info["sample"] = len(df)
    x = pd.DataFrame([extract_features(u) for u in df.url])
    assert len(x.columns) == 56 and x.notna().all().all()
    return df, x, info


def audit_formats(data, output):
    """Quantify source-specific URL patterns before interpreting very high scores."""
    fields = pd.DataFrame({
        "label": data.label, "rows": 1,
        "https": data.url.str.lower().str.startswith("https://"),
        "www": data.url.str.contains(r"^https?://www\.", case=False),
        "root_path": data.url.map(lambda u: urlsplit(u).path in ("", "/")),
    })
    fields.groupby("label").sum().to_csv(output / "url_formats.csv")


def base_scores(x, rows, fit, hold, seed):
    # Match the production hybrid base learners. Fit vocabulary inside each fold.
    common = dict(n_jobs=4, random_state=seed)
    boost = dict(n_estimators=400, learning_rate=.06, subsample=.85,
                 colsample_bytree=.80, reg_lambda=1.5, **common)
    models = [
        XGBClassifier(max_depth=7, eval_metric="logloss", **boost),
        LGBMClassifier(num_leaves=45, subsample_freq=1, verbose=-1, **boost),
        RandomForestClassifier(n_estimators=300, **common),
        ExtraTreesClassifier(n_estimators=300, **common),
    ]
    y = rows.label.loc[fit]
    scores = [m.fit(x.loc[fit], y).predict_proba(x.loc[hold])[:, 1] for m in models]
    text = make_pipeline(
        TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5), max_features=35000, sublinear_tf=True),
        LogisticRegression(C=4, max_iter=1500, random_state=seed))
    text.fit(rows.url.loc[fit], y)
    return np.column_stack([*scores, text.predict_proba(rows.url.loc[hold])[:, 1]])


def paired_scores(rows, x, parts, folds):
    train, valid, test = (parts[k] for k in ("train", "valid", "test"))
    oof = np.full((len(train), 5), np.nan)
    for i, (fit, hold) in enumerate(folds, 1):
        print("OOF", i, flush=True)
        oof[hold] = base_scores(x, rows, train.index[fit], train.index[hold], 42+i)
    assert np.isfinite(oof).all()
    meta = LogisticRegression(max_iter=1000, random_state=42).fit(oof, train.label)
    held = pd.concat([valid, test])
    url = meta.predict_proba(base_scores(x, rows, train.index, held.index, 42))[:, 1]
    html = RandomForestClassifier(n_estimators=120, min_samples_leaf=3, max_depth=12,
                                  random_state=42, n_jobs=4)
    html.fit(train[ALL_FEATURES], train.label)
    h = html.predict_proba(held[ALL_FEATURES])[:, 1]
    return np.split(url, [len(valid)]), np.split(h, [len(valid)])


def select_weight(y, u, h, seed):
    grid = []
    for k in range(21):
        w = k / 20
        f1 = f1_score(y, (w*u + (1-w)*h) >= .5)
        grid.append(dict(seed=seed, url_weight=w, valid_f1=f1))
    # Prefer the larger URL share on ties.
    return max(grid, key=lambda r: (r["valid_f1"], r["url_weight"]))["url_weight"], grid


def compare(y, u, h, w, seed):
    fixed = .65*u + .35*h
    tuned = w*u + (1-w)*h
    first = u >= .5
    # A first-stage block is irreversible. Otherwise use the second-stage score.
    scores = {"URL": u, "HTML": h, "Fixed65": fixed, "Tuned": tuned,
              "TwoStage65": np.where(first, u, fixed)}
    results = []
    for name, s in scores.items():
        pred = s >= .5
        metrics = evaluate_predictions(y, pred, s)
        for label, error in [(1, "FN"), (0, "FP")]:
            metrics["fixed_"+error] = int(((y == label) & (first != y) & (pred == y)).sum())
            metrics["new_"+error] = int(((y == label) & (first == y) & (pred != y)).sum())
        results.append(dict(seed=seed, model=name, rows=len(y), threshold=.5, **metrics))
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="UCI 967 CSV or single-member ZIP")
    parser.add_argument("--size", type=int, default=10000, help="0 for all eligible rows")
    parser.add_argument("--seeds", nargs="+", type=int, default=[42,43,44])
    parser.add_argument("--output", type=Path, default=OUT)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    data, x, info = prepare(args.source, args.size)
    audit_formats(data, args.output)
    print(info, flush=True)
    summary, results, grid = [], [], []
    for seed in dict.fromkeys(args.seeds):
        print("Seed", seed, flush=True)
        parts, overlap, folds = split_domains(data, seed)
        (uv, ut), (hv, ht) = paired_scores(data, x, parts, folds)
        w, search = select_weight(parts["valid"].label.to_numpy(), uv, hv, seed)
        grid.extend(search)
        results.extend(compare(parts["test"].label.to_numpy(), ut, ht, w, seed))
        summary.append(dict(seed=seed, url_weight=w, overlap=overlap, splits={
            k: dict(rows=len(v), groups=v.group.nunique(), phishing=int(v.label.sum()))
            for k,v in parts.items()}))
    table = pd.DataFrame(results)
    table.to_csv(args.output/"comparison.csv", index=False)
    pd.DataFrame(grid).to_csv(args.output/"weight_search.csv", index=False)
    table.groupby("model")[["Accuracy","Precision","Recall","F1-score","ROC-AUC","FPR","FNR"]].agg(
        ["mean","std"]).to_csv(args.output/"summary.csv")
    (args.output/"splits.json").write_text(json.dumps(dict(**info, runs=summary), indent=2), encoding="utf8")
    print(table.to_string(index=False))


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        main()
