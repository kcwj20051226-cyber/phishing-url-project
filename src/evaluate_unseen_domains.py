"""Reproduce the final URL experiment on registrable-domain holdouts."""

import argparse
import hashlib
import json
import shutil
from importlib.metadata import version
from ipaddress import ip_address
from itertools import combinations
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

import joblib
import numpy as np
import pandas as pd
import tldextract
from sklearn.model_selection import StratifiedGroupKFold

from src.predict import predict_single_url
from src.train_models import apply_whitelist_guard, evaluate_predictions, main as train
from src.whitelist import WHITELIST_PATH, check_whitelist

ROOT = Path(__file__).resolve().parents[1]
DATASET = ROOT / "data/processed/dataset_clean.csv"
OUT_DIR = ROOT / "outputs/unseen_domains"
PUBLIC_SUFFIX = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)
SPLITS = ("train", "valid", "test")


def get_domain_group(url):
    """Group DNS hosts by eTLD+1 and IP literals by canonical address."""
    if url.startswith("//"):
        url = "http:" + url
    elif "://" not in url:
        url = "http://" + url
    try:
        parsed = urlsplit(url)
        host = (parsed.hostname or "").rstrip(".")
        if parsed.scheme not in ("http", "https") or not host:
            return None
        host = host.encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return None
    try:
        return str(ip_address(host))
    except ValueError:
        if any(not (char.isalnum() or char in ".-") for char in host):
            return None
    return PUBLIC_SUFFIX(host).top_domain_under_public_suffix or None


def split_domains(data, seed):
    outer = StratifiedGroupKFold(n_splits=7, shuffle=True, random_state=seed)
    folds = list(outer.split(data, data["label"], data["group"]))
    rest, test = folds[0]
    _, valid = folds[1]
    train_rows = np.setdiff1d(rest, valid, assume_unique=True)
    partitions = dict(zip(SPLITS, (data.iloc[train_rows], data.iloc[valid], data.iloc[test])))
    groups = {name: set(part["group"]) for name, part in partitions.items()}
    for name, part in partitions.items():
        if part["label"].nunique() != 2:
            raise ValueError(f"{name} has only one class (seed={seed})")
    if sum(map(len, partitions.values())) != len(data):
        raise RuntimeError("A row was lost or duplicated by the holdout split")
    overlap = {f"{a}_{b}": len(groups[a] & groups[b]) for a, b in combinations(SPLITS, 2)}
    if any(overlap.values()):
        raise RuntimeError(f"Domains cross holdout partitions: {overlap}")

    train_set = partitions["train"]
    inner = StratifiedGroupKFold(n_splits=5, shuffle=True, random_state=seed)
    oof = list(inner.split(train_set, train_set["label"], train_set["group"]))
    for fit, heldout in oof:
        a, b = train_set.iloc[fit], train_set.iloc[heldout]
        if set(a["group"]) & set(b["group"]) or a["label"].nunique() != 2 or b["label"].nunique() != 2:
            raise RuntimeError(f"Invalid stacking fold (seed={seed})")
    return partitions, overlap, oof


def verify_artifact(workspace):
    """Replay the test metrics and compare batch scores with the runtime API."""
    test = pd.read_csv(workspace / "data/processed/test_features.csv")
    model_path = workspace / "models/hybrid_fusion_model.joblib"
    artifact = joblib.load(model_path)
    urls = test["url"].astype(str)
    x = test[artifact["feature_names"]]
    columns = [
        artifact["tfidf_pipeline"].predict_proba(urls)[:, 1]
        if name == "Char_TFIDF"
        else artifact["base_tabular_models"][name].predict_proba(x)[:, 1]
        for name in artifact["base_order"]
    ]
    raw = artifact["meta_learner"].predict_proba(np.column_stack(columns))[:, 1]
    threshold = artifact["optimal_threshold"]
    pred, scores, overrides = apply_whitelist_guard(urls, raw, threshold)
    if not np.isfinite(raw).all() or not ((0 <= raw) & (raw <= 1)).all():
        raise RuntimeError("Hybrid model returned invalid probabilities")
    if evaluate_predictions(test["label"], pred, scores) != artifact["test_metrics"]:
        raise RuntimeError("The saved model did not reproduce the test metrics")

    # Check high-, low- and near-threshold scores, plus whitelisted and explicit-scheme URLs.
    closest = np.argsort(np.abs(raw - threshold))[:12]
    whitelist_indices = [idx for idx, url in enumerate(urls) if check_whitelist(url)["whitelisted"]]
    scheme_indices = np.flatnonzero(urls.str.startswith(("http://", "https://")).to_numpy())
    indices = set([raw.argmin(), raw.argmax(), *closest, *whitelist_indices[:5], *scheme_indices[:5]])
    for idx in indices:
        result = predict_single_url(urls.iloc[idx], model_path=model_path)
        if (
            result["prediction_label"] != pred[idx]
            or abs(result["raw_phishing_probability"] - raw[idx]) > 0.000051
            or abs(result["phishing_probability"] - scores[idx]) > 0.000051
        ):
            raise RuntimeError(f"Batch and runtime predictions disagree at test row {idx}")
    return {
        "metrics_reproduced": True,
        "test_rows_replayed": len(test),
        "runtime_predictions_checked": len(indices),
        "test_rows_matching_whitelist": len(whitelist_indices),
        "test_predictions_overridden_by_whitelist": overrides,
    }


def evaluate_seed(data, seed, provenance):
    partitions, overlap, oof = split_domains(data, seed)
    with TemporaryDirectory(prefix=f"url-domain-{seed}-") as directory:
        workspace = Path(directory)
        working_data = workspace / "data/processed"
        working_data.mkdir(parents=True)
        for name, split in partitions.items():
            split[["url", "label"]].to_csv(working_data / f"{name}.csv", index=False)
        train(experiment_root=workspace, grouped_folds=oof)
        verification = verify_artifact(workspace)

        dest = OUT_DIR / f"seed_{seed}"
        dest.mkdir(parents=True, exist_ok=True)
        for filename in ("ablation_study.csv", "model_comparison.csv", "training_summary.json"):
            shutil.copyfile(workspace / "outputs/tables" / filename, dest / filename)
        metadata = {
            **provenance,
            "seed": seed,
            "split_strategy": "StratifiedGroupKFold (7 outer folds, 5 stacking folds)",
            "grouping": "ICANN public suffix eTLD+1 or canonical IP",
            "splits": {
                name: {
                    "rows": len(split),
                    "normal": int(split["label"].eq(0).sum()),
                    "phishing": int(split["label"].eq(1).sum()),
                    "groups": int(split["group"].nunique()),
                }
                for name, split in partitions.items()
            },
            "group_overlap": overlap,
            "verification": verification,
        }
        (dest / "split_summary.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        summary = json.loads((dest / "training_summary.json").read_text(encoding="utf-8"))
        ablation = pd.read_csv(dest / "ablation_study.csv")
    variants = ((0, "Midterm RF (17 features)", 0.50), (5, "Hybrid Fusion", 0.50),
                (6, "Hybrid Fusion + Whitelist", summary["optimal_threshold"]))
    return [
        {"Seed": seed, "Test rows": len(partitions["test"]), "Model": name,
         "Threshold": threshold, **ablation.iloc[index].drop("Experiment").to_dict()}
        for index, name, threshold in variants
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", nargs="+", type=int, default=[42, 43, 44])
    args = parser.parse_args()
    data = pd.read_csv(DATASET)
    data["group"] = data["url"].fillna("").map(get_domain_group)
    provenance = {
        "dataset_sha256": hashlib.sha256(DATASET.read_bytes()).hexdigest(),
        "whitelist_sha256": hashlib.sha256(WHITELIST_PATH.read_bytes()).hexdigest(),
        "source_rows": len(data),
        "excluded_rows_without_group": int(data["group"].isna().sum()),
        "versions": {name: version(name) for name in ("scikit-learn", "xgboost", "lightgbm", "tldextract")},
    }
    data = data.dropna(subset=["group"]).reset_index(drop=True)
    results = []
    for seed in dict.fromkeys(args.seeds):
        results.extend(evaluate_seed(data, seed, provenance))
    pd.DataFrame(results).to_csv(OUT_DIR / "stability.csv", index=False, encoding="utf-8-sig")
    print(f"Results written to {OUT_DIR}")


if __name__ == "__main__":
    main()
