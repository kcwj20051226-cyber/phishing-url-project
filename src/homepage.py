"""Train a homepage-only classifier. Run from repository root with python -m src.homepage."""
import re
from pathlib import Path
import joblib
import pandas as pd
import numpy as np
from src.features import extract_features

MODEL = Path(__file__).resolve().parents[1] / "models/homepage.joblib"


def homepage(url):
    match = re.fullmatch(r"(?i)(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,63})/?", url)
    return match[1].lower().removeprefix("www.") + "/" if match else None


def matrix(urls):
    return pd.DataFrame(map(extract_features, urls)).drop(columns=["is_whitelisted_domain"])


def train():
    import tldextract
    from src.whitelist import extract_hostname
    from lightgbm import LGBMClassifier
    from sklearn.model_selection import GroupShuffleSplit
    from sklearn.pipeline import make_pipeline
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_curve
    ext = tldextract.TLDExtract(suffix_list_urls=(), cache_dir=None)
    def group(u):
        host = extract_hostname(u)
        return ext(host).top_domain_under_public_suffix or host
    exclude = set(pd.read_csv("data/processed/dataset_clean.csv").url.map(group))
    raw = pd.read_csv("data/raw/phishing_site_urls.csv").dropna()
    raw["url"] = raw.URL.map(homepage)
    raw = raw.dropna(subset=["url"])
    raw = raw[raw.groupby("url").Label.transform("nunique")==1].drop_duplicates("url")
    raw["domain"] = raw.url.map(group)
    raw = raw[~raw.domain.isin(exclude)]
    def split(d, size):
        i,j = next(GroupShuffleSplit(n_splits=1, test_size=size, random_state=42).split(d, groups=d.domain))
        return d.iloc[i], d.iloc[j]
    tr, hold = split(raw, .30)
    va, te = split(hold, .50)
    assert not (set(tr.domain)&set(hold.domain) or set(va.domain)&set(te.domain))
    for d in (tr,va,te):
        print(len(d),d.Label.value_counts().to_dict(),flush=True)
    tree = LGBMClassifier(n_estimators=220,learning_rate=.06,num_leaves=24,n_jobs=3,verbosity=-1,random_state=42)
    char = make_pipeline(TfidfVectorizer(analyzer="char",ngram_range=(2,5),min_df=3,sublinear_tf=True),
                         LogisticRegression(C=10,max_iter=400,solver="liblinear",random_state=42))
    y = tr.Label.eq("bad").astype(int)
    tree.fit(matrix(tr.url),y)
    char.fit(tr.url,y)
    scores = (tree.predict_proba(matrix(va.url))[:,1]+char.predict_proba(va.url)[:,1])/2
    fp,tp,th = roc_curve(va.Label.eq("bad"),scores)
    threshold = float(th[np.where(tp>=.999)[0][0]])
    print("threshold",threshold, "validation FPR",fp[np.where(tp>=.999)[0][0]])
    joblib.dump(dict(tree=tree,char=char,threshold=threshold),MODEL,compress=3)
    te[["url","Label"]].to_csv("outputs/homepage_test.csv",index=False)


if __name__ == "__main__":
    train()



def review_scores(model, urls):
    return (model["tree"].predict_proba(matrix(urls))[:, 1] +
            model["char"].predict_proba(urls)[:, 1]) / 2


def eligible(reasons):
    return all(r.startswith(("網址規則未命中", "🛡")) for r in reasons)
