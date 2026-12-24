"""Compare URL-only decisions using the same production feature extraction and whitelist."""
from src.predict import load_best_model, check_whitelist, explain_url_features
from src.homepage import homepage, MODEL, review_scores, eligible, extract_features
import pandas as pd
import numpy as np
import joblib

def evaluate(urls, labels):
    model = load_best_model()
    review = joblib.load(MODEL)
    rows = [extract_features(u) for u in urls]
    frame = pd.DataFrame(rows)[model["feature_names"]]
    votes = [model["tfidf_pipeline"].predict_proba(urls)[:,1] if name == "Char_TFIDF" else
             model["base_tabular_models"][name].predict_proba(frame)[:,1] for name in model["base_order"]]
    scores = model["meta_learner"].predict_proba(np.column_stack(votes))[:,1]
    orig = scores >= model["optimal_threshold"]
    candidates = {}
    for i,u in enumerate(urls):
        wl = check_whitelist(u)
        if wl["whitelisted"]:
            orig[i] = False
        if orig[i] and homepage(u) and eligible(explain_url_features(u,rows[i],wl)):
            candidates[i] = homepage(u)
    new = orig.copy()
    if candidates:
        new[list(candidates)] = review_scores(review,list(candidates.values())) >= review["threshold"]
    for p in (orig,new):
        print(dict(normal=int(sum(~labels)),bad=int(sum(labels)),FP=int(sum(p & ~labels)),FN=int(sum(~p & labels))), flush=True)
    if (orig!=new).any():
        print("example index",np.where(orig!=new)[0][0])

if __name__ == "__main__":
    d = pd.read_csv("data/processed/test.csv")
    evaluate(d.url.tolist(),d.label.to_numpy()==1)
    d = pd.read_csv("outputs/homepage_test.csv")
    evaluate(("https://"+d.url).tolist(),d.Label.to_numpy()=="bad")
