"""
防偽白名單與可信網域驗證模組 (Anti-Spoofing Domain Whitelist Module)

功能：
1. 精準解析網址之主機名稱 (hostname) 與可註冊網域 (registrable domain / eTLD+1)
2. 嚴格防禦子網域偽裝 (如 paypal.com.evil.com)、路徑偽裝 (evil.com/google.com) 與 @ 跳轉陷阱
3. 排除共用託管平台 (如 sites.google.com、docs.google.com、github.io)，避免遭攻擊者濫用繞過
4. 支援使用者自訂白名單 (data/whitelist_domains.json) 之動態新增、移除與持久化
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urlparse

BASE_DIR = Path(__file__).resolve().parent.parent
WHITELIST_PATH = BASE_DIR / "data" / "whitelist_domains.json"

# 常見雙層公開後綴 (Second-level public suffixes)
MULTI_PART_TLDS = {
    "com.tw", "edu.tw", "gov.tw", "org.tw", "net.tw", "idv.tw", "mil.tw",
    "co.uk", "ac.uk", "gov.uk", "org.uk", "me.uk", "net.uk",
    "co.jp", "ac.jp", "go.jp", "ne.jp", "or.jp",
    "com.au", "edu.au", "gov.au", "org.au", "net.au",
    "com.cn", "edu.cn", "gov.cn", "org.cn", "net.cn",
    "com.hk", "edu.hk", "gov.hk", "org.hk",
    "com.sg", "edu.sg", "gov.sg", "org.sg",
    "co.kr", "ac.kr", "go.kr", "or.kr",
    "com.br", "gov.br", "org.br", "net.br",
    "com.mx", "com.my", "com.vn", "co.in", "co.nz", "co.za", "co.id",
    "com.ar", "com.tr", "com.pl", "com.ua", "com.ph", "co.th",
}

IP_REGEX = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")

_WHITELIST_CACHE: dict | None = None
_WHITELIST_MTIME: float | None = None


def load_whitelist(force_reload: bool = False) -> dict:
    """讀取白名單 JSON 設定（檔案有異動時自動重新載入）"""
    global _WHITELIST_CACHE, _WHITELIST_MTIME

    if not WHITELIST_PATH.exists():
        return {
            "trusted_domains": [],
            "shared_hosting_exceptions": [],
            "trusted_tld_suffixes": [".gov.tw", ".edu.tw", ".gov", ".edu"],
            "custom_domains": [],
        }

    mtime = WHITELIST_PATH.stat().st_mtime
    if force_reload or _WHITELIST_CACHE is None or _WHITELIST_MTIME != mtime:
        with WHITELIST_PATH.open("r", encoding="utf-8") as f:
            _WHITELIST_CACHE = json.load(f)
        _WHITELIST_MTIME = mtime

    return _WHITELIST_CACHE


def save_whitelist(data: dict) -> None:
    """將白名單設定寫回 JSON 檔案並更新快取"""
    global _WHITELIST_CACHE, _WHITELIST_MTIME
    WHITELIST_PATH.parent.mkdir(parents=True, exist_ok=True)
    with WHITELIST_PATH.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    _WHITELIST_CACHE = data
    _WHITELIST_MTIME = WHITELIST_PATH.stat().st_mtime


def normalize_url_for_parsing(url: str) -> str:
    """確保 URL 具備 scheme 以利 urlparse 正確切分 netloc 與 path"""
    url_str = str(url).strip()
    if not url_str:
        return ""
    if "://" not in url_str:
        return "http://" + url_str
    return url_str


def extract_hostname(url: str) -> str:
    """從 URL 中安全萃取小寫主機名稱（不含 port 與認證資訊）"""
    normalized = normalize_url_for_parsing(url)
    if not normalized:
        return ""
    try:
        parsed = urlparse(normalized)
        host = parsed.hostname or ""
        return host.lower().strip(".")
    except Exception:
        return ""


def get_registrable_domain(hostname: str) -> str:
    """
    萃取可註冊網域 (eTLD+1)。
    範例：
      mail.google.com        -> google.com
      www.ncnu.edu.tw        -> ncnu.edu.tw
      paypal.com.evil.com    -> evil.com
    """
    host = (hostname or "").lower().strip(".")
    if not host or IP_REGEX.match(host):
        return host

    parts = [p for p in host.split(".") if p]
    if len(parts) <= 2:
        return host

    last_two = ".".join(parts[-2:])
    if last_two in MULTI_PART_TLDS and len(parts) >= 3:
        return ".".join(parts[-3:])

    return last_two


def is_domain_match(hostname: str, target_domain: str) -> bool:
    """精準比對 hostname 是否等於 target_domain 或其合法子網域"""
    host = hostname.lower().strip(".")
    target = target_domain.lower().strip(".")
    if not host or not target:
        return False
    return host == target or host.endswith("." + target)


def is_shared_hosting(hostname: str, whitelist_data: dict | None = None) -> bool:
    """判斷主機是否屬於常見共用託管平台（不可直接套用白名單放行）"""
    if not hostname:
        return False
    data = whitelist_data or load_whitelist()
    exceptions = data.get("shared_hosting_exceptions", [])
    return any(is_domain_match(hostname, exc) for exc in exceptions)


def check_whitelist(url: str) -> dict:
    """
    執行防偽白名單檢查。

    回傳欄位：
      - whitelisted (bool): 是否通過嚴格白名單驗證
      - trusted_tld (bool): 是否屬於政府/學術等高信任後綴
      - shared_hosting (bool): 是否命中共用託管排除清單
      - matched_domain (str | None): 命中的白名單網域或後綴
      - source (str | None): 命中來源
      - hostname (str): 解析出的主機名稱
      - registrable_domain (str): 解析出的可註冊網域
      - reason (str): 人類可讀的中文說明
    """
    url_str = str(url).strip()
    hostname = extract_hostname(url_str)
    reg_domain = get_registrable_domain(hostname)
    data = load_whitelist()

    base_result = {
        "whitelisted": False,
        "trusted_tld": False,
        "shared_hosting": False,
        "matched_domain": None,
        "source": None,
        "hostname": hostname,
        "registrable_domain": reg_domain,
        "reason": "未命中可信白名單",
    }

    if not hostname:
        base_result["reason"] = "無法解析有效主機名稱"
        return base_result

    # 防偽檢查 1：若網址包含 @（常用於 user@evil.com 偽裝認證），一律禁止白名單放行
    if "@" in url_str:
        base_result["reason"] = "網址包含 '@' 符號，觸發防偽保護，拒絕套用白名單"
        return base_result

    # 防偽檢查 2：純 IP 位址不套用網域白名單
    if IP_REGEX.match(hostname):
        base_result["reason"] = "網址直接使用 IP 位址，不適用網域白名單"
        return base_result

    # 防偽檢查 3：共用託管平台排除清單（例如 sites.google.com、docs.google.com、github.io）
    if is_shared_hosting(hostname, data):
        base_result["shared_hosting"] = True
        base_result["source"] = "shared_hosting_blocked"
        base_result["reason"] = f"'{hostname}' 屬共用託管/雲端表單平台，為防濫用不自動放行"
        return base_result

    # 1. 優先比對使用者自訂白名單
    for domain in data.get("custom_domains", []):
        if is_domain_match(hostname, domain):
            base_result.update({
                "whitelisted": True,
                "matched_domain": domain,
                "source": "custom_domains",
                "reason": f"命中自訂白名單網域 ({domain})",
            })
            return base_result

    # 2. 比對內建可信網域白名單（僅比對精準主機或合法子網域）
    for domain in data.get("trusted_domains", []):
        if is_domain_match(hostname, domain):
            base_result.update({
                "whitelisted": True,
                "matched_domain": domain,
                "source": "trusted_domains",
                "reason": f"命中內建可信白名單網域 ({domain})",
            })
            return base_result

    # 3. 檢查政府/學術高信任 TLD 後綴（不直接強制 0 分，但作為低風險信任訊號）
    for suffix in data.get("trusted_tld_suffixes", []):
        clean_suffix = suffix.lower().strip()
        if clean_suffix and hostname.endswith(clean_suffix):
            base_result.update({
                "trusted_tld": True,
                "matched_domain": clean_suffix,
                "source": "trusted_tld",
                "reason": f"屬於政府/學術高信任網域後綴 ({clean_suffix})",
            })
            return base_result

    return base_result


def add_custom_domain(domain_or_url: str) -> tuple[bool, str]:
    """新增使用者自訂白名單網域"""
    raw = str(domain_or_url).strip().lower()
    if not raw:
        return False, "請輸入有效的網域或網址。"

    hostname = extract_hostname(raw) if ("/" in raw or "://" in raw) else raw.strip(".")
    if not hostname or "." not in hostname or IP_REGEX.match(hostname):
        return False, f"無效的網域格式：{domain_or_url}"

    # 去除前導 www. 讓規則更通用
    if hostname.startswith("www.") and len(hostname.split(".")) >= 3:
        hostname = hostname[4:]

    data = load_whitelist(force_reload=True)
    if is_shared_hosting(hostname, data):
        return False, f"'{hostname}' 屬於共用託管平台，為避免安全風險不建議加入全域白名單。"

    custom = data.setdefault("custom_domains", [])
    trusted = data.get("trusted_domains", [])
    if hostname in custom or hostname in trusted:
        return False, f"'{hostname}' 已存在於白名單中。"

    custom.append(hostname)
    custom.sort()
    save_whitelist(data)
    return True, f"已成功將 '{hostname}' 加入自訂白名單。"


def remove_custom_domain(domain: str) -> tuple[bool, str]:
    """從使用者自訂白名單移除指定網域"""
    target = str(domain).strip().lower().strip(".")
    data = load_whitelist(force_reload=True)
    custom = data.get("custom_domains", [])
    if target not in custom:
        return False, f"自訂白名單中找不到 '{target}'。"
    custom.remove(target)
    data["custom_domains"] = custom
    save_whitelist(data)
    return True, f"已從自訂白名單移除 '{target}'。"


if __name__ == "__main__":
    samples = [
        "https://www.google.com/search?q=phishing",
        "https://www.ncnu.edu.tw/",
        "http://paypal.com.evil-login.tk/verify",
        "http://evil.com/https://www.google.com/login",
        "https://google.com@evil-site.com/login",
        "https://docs.google.com/forms/d/fake-login",
        "http://192.168.1.1/login",
    ]
    for s in samples:
        res = check_whitelist(s)
        print(f"{s}\n  -> whitelisted={res['whitelisted']}, trusted_tld={res['trusted_tld']}, reason={res['reason']}")
