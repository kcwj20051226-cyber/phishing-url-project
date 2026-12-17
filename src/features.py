"""
URL 特徵萃取與風險特徵解釋模組 (Enhanced URL Feature Extraction - Final Version)

設計原則：
1. 完整保留期中 17 項基礎特徵（LEGACY_17_FEATURES），確保期中 vs 期末可進行公平對照。
2. 針對期中錯誤分析之 False Positive（誤判）與 False Negative（漏判）根因，
   新增 34 項高辨別度進階特徵（共 51 項特徵），涵蓋：
   - 路徑與查詢結構特徵（path_length, path_depth, dot_in_path_count, dash_in_domain...）
   - 資訊熵與混淆偵測（url_entropy, domain_entropy, path_entropy, hex_token, punycode...）
   - 品牌偽裝與共用託管偵測（brand_impersonation, has_free_host, has_shortener...）
   - 網域信譽與防偽白名單訊號（is_whitelisted_domain, is_trusted_tld, is_suspicious_tld...）
"""

from __future__ import annotations

import math
import re
from collections import Counter
from urllib.parse import urlparse

try:
    from src.whitelist import (
        check_whitelist,
        extract_hostname,
        get_registrable_domain,
        normalize_url_for_parsing,
    )
except ImportError:
    from whitelist import (
        check_whitelist,
        extract_hostname,
        get_registrable_domain,
        normalize_url_for_parsing,
    )

LEGACY_17_FEATURES = [
    "url_length",
    "domain_length",
    "subdomain_count",
    "dot_count",
    "dash_count",
    "question_count",
    "equal_count",
    "at_count",
    "digit_ratio",
    "special_char_ratio",
    "has_ip",
    "has_https",
    "has_login_word",
    "has_verify_word",
    "has_secure_word",
    "has_account_word",
    "has_update_word",
]

SUSPICIOUS_KEYWORDS = [
    "login", "signin", "logon", "verify", "verification", "secure", "security",
    "account", "update", "confirm", "banking", "bank", "password", "passwd",
    "credential", "suspended", "unlock", "billing", "invoice", "support",
    "webscr", "cmd", "ebayisapi", "wp-admin", "wp-content", "wp-includes",
    "cgi-bin", "online", "auth", "recover", "wallet", "service", "validate",
    "alert", "limited", "dispatch", "redirect", "confirm", "client", "portal",
]

TARGET_BRANDS = [
    "paypal", "facebook", "apple", "icloud", "google", "gmail", "microsoft",
    "outlook", "office365", "onedrive", "amazon", "netflix", "ebay", "skype",
    "instagram", "whatsapp", "dropbox", "linkedin", "chase", "wellsfargo",
    "citibank", "hsbc", "americanexpress", "amex", "postepay", "telenor",
    "habbo", "tibia", "dhl", "fedex", "usps", "steam", "shopee", "cathay",
    "ctbc", "esun", "fubon", "chunghwa", "yahoo", "adobe", "docusign",
    "binance", "coinbase", "metamask", "blockchain", "spotify", "twitter",
    "alibaba", "aliexpress", "rakuten", "mastercard", "visa",
]

FREE_HOSTING_DOMAINS = [
    "blogspot.", "wordpress.", "weebly.", "wixsite.", "000webhost",
    "5gbfree.", "freewebs.", "tripod.", "angelfire.", "rel7.",
    "libero.it", "altervista.", "servebbs.", "no-ip.", "ddns.", "dyndns.",
    "myregisteredsite.", "interia.pl", "netlify.app", "herokuapp.",
    "firebaseapp.", "web.app", "pages.dev", "github.io", "gitlab.io",
    "sites.google.com", "docs.google.com", "workers.dev", "vercel.app",
    "azurewebsites.net", "ngrok.", "trycloudflare.com", "ucoz.", "webs.com",
    "yolasite.", "jimdo.", "byethost", "awardspace", "hostinger",
]

SHORTENER_DOMAINS = {
    "bit.ly", "tinyurl.com", "goo.gl", "t.co", "ow.ly", "is.gd", "buff.ly",
    "adf.ly", "tiny.cc", "rb.gy", "cutt.ly", "reurl.cc", "shorturl.at",
    "bit.do", "mcaf.ee", "su.pr", "v.gd", "clck.ru", "s.id", "lnkd.in",
}

SUSPICIOUS_TLDS = {
    "tk", "ml", "ga", "cf", "gq", "xyz", "top", "pw", "ws", "cc", "club",
    "click", "work", "buzz", "loan", "info", "biz", "su", "ru", "cn",
    "zip", "mov", "icu", "site", "online", "live", "vip", "shop", "cfd",
}

COMMON_TLDS = {"com", "org", "net", "edu", "gov", "mil", "int"}

SCRIPT_EXTENSIONS = (
    ".php", ".cgi", ".srf", ".exe", ".zip", ".rar", ".scr",
    ".cmd", ".bat", ".apk", ".asp", ".aspx", ".jsp", ".dll",
)

HTML_EXTENSIONS = (".htm", ".html", ".xhtml", ".shtml")

IP_PATTERN = re.compile(r"\b\d{1,3}(\.\d{1,3}){3}\b")
HEX_TOKEN_PATTERN = re.compile(r"(?:^|[^a-f0-9])[a-f0-9]{12,}(?:[^a-f0-9]|$)")
TOKEN_SPLIT_PATTERN = re.compile(r"[^a-zA-Z0-9]+")


def shannon_entropy(text: str) -> float:
    """計算字串之 Shannon 資訊熵（衡量隨機亂數與混淆程度）"""
    if not text:
        return 0.0
    length = len(text)
    counts = Counter(text)
    return -sum((c / length) * math.log2(c / length) for c in counts.values())


def extract_features(url: str) -> dict:
    """
    輸入一個 URL 字串，萃取出 51 個數值特徵（包含原期中 17 特徵 + 期末新增 34 項優化特徵）。
    """
    if not isinstance(url, str):
        url = str(url)
    url = url.strip()
    url_len = len(url)
    url_lower = url.lower()

    # 解析 URL 結構
    has_explicit_scheme = "://" in url_lower
    normalized = normalize_url_for_parsing(url)
    try:
        parsed = urlparse(normalized)
        netloc = parsed.netloc or ""
        path = parsed.path or ""
        query = parsed.query or ""
        fragment = parsed.fragment or ""
        scheme = parsed.scheme.lower() if has_explicit_scheme else ""
    except Exception:
        netloc, path, query, fragment, scheme = "", "", "", "", ""

    # 去除 http:// 或 https:// 前綴，確保線上即時推論與訓練資料集 (無 scheme) 格式 100% 一致
    canonical_url = url.split("://", 1)[1] if has_explicit_scheme else url
    canonical_lower = canonical_url.lower()
    url_len = len(canonical_url)

    domain = extract_hostname(url)
    reg_domain = get_registrable_domain(domain)
    domain_parts = [p for p in domain.split(".") if p]
    tld = domain_parts[-1] if domain_parts else ""
    subdomain_str = (
        domain[: -(len(reg_domain) + 1)]
        if reg_domain and domain.endswith("." + reg_domain)
        else ""
    )

    # 取得白名單與信譽資訊
    wl_info = check_whitelist(url)

    features: dict[str, float | int] = {}

    # =====================================================
    # 一、原有 17 項基礎特徵（保持欄位名稱 100% 相容）
    # =====================================================
    features["url_length"] = url_len
    features["domain_length"] = len(domain)
    features["subdomain_count"] = max(0, len(domain_parts) - 2)
    features["dot_count"] = canonical_url.count(".")
    features["dash_count"] = canonical_url.count("-")
    features["question_count"] = canonical_url.count("?")
    features["equal_count"] = canonical_url.count("=")
    features["at_count"] = canonical_url.count("@")

    digits = sum(c.isdigit() for c in canonical_url)
    features["digit_ratio"] = digits / url_len if url_len > 0 else 0.0

    special_chars = sum(not c.isalnum() for c in canonical_url)
    features["special_char_ratio"] = special_chars / url_len if url_len > 0 else 0.0

    features["has_ip"] = (
        1 if (IP_PATTERN.search(domain) or IP_PATTERN.search(canonical_url)) else 0
    )
    features["has_https"] = 1 if scheme == "https" else 0

    features["has_login_word"] = 1 if "login" in canonical_lower else 0
    features["has_verify_word"] = 1 if "verify" in canonical_lower else 0
    features["has_secure_word"] = 1 if "secure" in canonical_lower else 0
    features["has_account_word"] = 1 if "account" in canonical_lower else 0
    features["has_update_word"] = 1 if "update" in canonical_lower else 0

    # =====================================================
    # 二、路徑與結構細粒度特徵（改善長正常路徑 FP 與短釣魚 FN）
    # =====================================================
    path_lower = path.lower()
    path_len = len(path)
    query_len = len(query)
    path_segments = [seg for seg in path.split("/") if seg]

    url_without_scheme = canonical_lower

    features["path_length"] = path_len
    features["path_depth"] = len(path_segments)
    features["query_length"] = query_len
    features["query_param_count"] = (query.count("&") + 1) if query else 0
    features["fragment_length"] = len(fragment)
    features["slash_count"] = url_without_scheme.count("/")
    features["underscore_count"] = canonical_url.count("_")
    features["percent_count"] = canonical_url.count("%")
    features["tilde_count"] = canonical_url.count("~")
    features["dot_in_path_count"] = path.count(".")
    features["dash_in_domain"] = domain.count("-")

    domain_digits = sum(c.isdigit() for c in domain)
    path_digits = sum(c.isdigit() for c in path)
    features["digit_count_domain"] = domain_digits
    features["digit_ratio_domain"] = (
        domain_digits / len(domain) if len(domain) > 0 else 0.0
    )
    features["digit_count_path"] = path_digits
    features["domain_to_url_ratio"] = len(domain) / url_len if url_len > 0 else 0.0
    features["path_to_url_ratio"] = path_len / url_len if url_len > 0 else 0.0

    letters = sum(c.isalpha() and c.isascii() for c in canonical_url)
    features["letter_ratio"] = letters / url_len if url_len > 0 else 0.0

    non_ascii = sum(ord(c) > 127 or ord(c) < 32 for c in canonical_url)
    features["non_ascii_ratio"] = non_ascii / url_len if url_len > 0 else 0.0

    features["has_www"] = 1 if domain.startswith("www.") else 0

    # =====================================================
    # 三、資訊熵與混淆特徵（針對亂碼、Hash 與重新導向釣魚）
    # =====================================================
    features["url_entropy"] = round(shannon_entropy(canonical_lower), 5)
    features["domain_entropy"] = round(shannon_entropy(domain), 5)
    features["path_entropy"] = round(shannon_entropy(path_lower), 5)

    tokens = [t for t in TOKEN_SPLIT_PATTERN.split(url_without_scheme) if t]
    features["token_count"] = len(tokens)
    features["max_token_length"] = max((len(t) for t in tokens), default=0)
    features["avg_token_length"] = (
        round(sum(len(t) for t in tokens) / len(tokens), 4) if tokens else 0.0
    )

    features["has_hex_token"] = 1 if HEX_TOKEN_PATTERN.search(canonical_lower) else 0
    features["has_double_slash_redirect"] = 1 if "//" in url_without_scheme else 0
    features["has_punycode"] = 1 if "xn--" in domain else 0

    # =====================================================
    # 四、品牌偽裝、託管平台、副檔名與白名單信譽特徵
    # =====================================================
    features["tld_length"] = len(tld)
    features["is_common_tld"] = 1 if tld in COMMON_TLDS else 0
    features["is_trusted_tld"] = 1 if wl_info["trusted_tld"] else 0
    features["is_suspicious_tld"] = 1 if tld in SUSPICIOUS_TLDS else 0

    features["has_free_host"] = (
        1 if any(host in domain for host in FREE_HOSTING_DOMAINS) else 0
    )
    features["has_shortener"] = (
        1 if (domain in SHORTENER_DOMAINS or reg_domain in SHORTENER_DOMAINS) else 0
    )

    features["has_script_ext"] = (
        1 if any(ext in path_lower for ext in SCRIPT_EXTENSIONS) else 0
    )
    features["has_html_ext"] = (
        1 if any(path_lower.endswith(ext) for ext in HTML_EXTENSIONS) else 0
    )

    features["suspicious_keyword_count"] = sum(
        1 for kw in SUSPICIOUS_KEYWORDS if kw in url_lower
    )

    # 品牌偽裝特徵：知名品牌字樣出現在「子網域」或「路徑」，但可註冊主網域本身並非該品牌
    reg_base = reg_domain.split(".")[0] if reg_domain else ""
    non_root_text = f"{subdomain_str} {path_lower} {query.lower()}"
    brand_spoof = 0
    for brand in TARGET_BRANDS:
        if brand in non_root_text and brand not in reg_base:
            brand_spoof = 1
            break
    features["brand_impersonation"] = brand_spoof

    # 白名單訊號（經防偽驗證）
    features["is_whitelisted_domain"] = 1 if wl_info["whitelisted"] else 0

    return features


def extract_legacy_features(url: str) -> dict:
    """僅回傳期中 17 項特徵（供舊版模型相容或消融實驗使用）"""
    full = extract_features(url)
    return {k: full[k] for k in LEGACY_17_FEATURES}


def explain_url_features(url: str, features: dict | None = None, wl_info: dict | None = None) -> list[str]:
    """
    根據萃取出的特徵與白名單結果，產生可讀性高之中文風險／安全說明清單。
    供 Streamlit 介面、FastAPI 與 Chrome 瀏覽器外掛即時顯示。
    """
    feat = features or extract_features(url)
    wl = wl_info or check_whitelist(url)
    reasons: list[str] = []

    if wl["whitelisted"]:
        reasons.append(f"✅ {wl['reason']}，已通過防偽網域驗證")
        return reasons

    if wl["shared_hosting"]:
        reasons.append(f"⚠️ {wl['reason']}")

    if feat.get("has_ip"):
        reasons.append("🚨 網址直接使用 IP 位址作為主機，屬典型釣魚與惡意站點特徵")
    if feat.get("at_count", 0) > 0:
        reasons.append("🚨 網址包含 '@' 符號，常用於混淆真實跳轉目的地")
    if feat.get("brand_impersonation"):
        reasons.append("🚨 偵測到「品牌偽裝」行為：知名品牌字樣出現於子網域或路徑，但主網域不相符")
    if feat.get("has_punycode"):
        reasons.append("🚨 網域包含 Punycode (xn--)，可能為國際化網域同形異義字偽裝攻擊")
    if feat.get("has_double_slash_redirect"):
        reasons.append("⚠️ 網址路徑中含有 '//' 重新導向結構")
    if feat.get("has_free_host"):
        reasons.append("⚠️ 託管於常見免費空間／共用平台，易遭釣魚網站濫用")
    if feat.get("has_shortener"):
        reasons.append("⚠️ 使用短網址服務，無法直接檢視最終目的地")
    if feat.get("is_suspicious_tld"):
        reasons.append("⚠️ 使用高濫用風險之頂級網域 (TLD)")
    if feat.get("has_hex_token"):
        reasons.append("⚠️ 網址包含長十六進位雜湊／隨機混淆字串")
    if feat.get("url_entropy", 0) >= 4.4:
        reasons.append(f"⚠️ 網址資訊熵偏高 ({feat['url_entropy']:.2f})，呈現高度隨機或混淆特徵")
    if feat.get("suspicious_keyword_count", 0) >= 2:
        reasons.append(f"⚠️ 網址包含多個敏感帳號／驗證關鍵字（共 {int(feat['suspicious_keyword_count'])} 個）")
    elif feat.get("suspicious_keyword_count", 0) == 1:
        reasons.append("ℹ️ 網址包含帳號或登入相關關鍵字")
    if feat.get("subdomain_count", 0) >= 3:
        reasons.append(f"⚠️ 子網域層級過深（{int(feat['subdomain_count'])} 層）")
    if feat.get("url_length", 0) > 80:
        reasons.append(f"⚠️ 網址總長度偏長（{int(feat['url_length'])} 字元）")
    if feat.get("has_script_ext"):
        reasons.append("ℹ️ 路徑指向動態腳本或可執行副檔名（如 .php / .cgi / .srf）")
    if feat.get("dash_in_domain", 0) >= 2:
        reasons.append(f"⚠️ 主網域包含多個連字號 '-'（{int(feat['dash_in_domain'])} 個），常見於仿冒網域")
    if wl["trusted_tld"]:
        reasons.append(f"🛡️ {wl['reason']}（低風險信任訊號）")

    if not reasons:
        reasons.append("✅ 未偵測到明顯可疑 URL 結構或品牌偽裝特徵")

    return reasons


if __name__ == "__main__":
    samples = [
        "http://paypal-login-security-check.com/verify?id=12345",
        "digilander.libero.it/facebookit/",
        "https://www.ncnu.edu.tw/",
        "https://www.google.com/search?q=machine+learning",
    ]
    for s in samples:
        f = extract_features(s)
        print(f"\n網址: {s} (共 {len(f)} 項特徵)")
        for r in explain_url_features(s, f):
            print("  ", r)
