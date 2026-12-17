/**
 * 輕量級離線降級偵測引擎 (Offline Fallback Heuristic & Local Whitelist Engine)
 *
 * 當本地 FastAPI ML 後端 (http://127.0.0.1:8765) 尚未啟動時，
 * 外掛仍可自動切換至此離線規則引擎，提供即時網址特徵評估與釣魚攔截展示。
 */

const BUILTIN_TRUSTED_DOMAINS = [
  "google.com", "youtube.com", "gmail.com", "microsoft.com", "apple.com",
  "amazon.com", "github.com", "wikipedia.org", "stackoverflow.com", "python.org",
  "facebook.com", "instagram.com", "netflix.com", "paypal.com", "yahoo.com",
  "ncnu.edu.tw", "ntu.edu.tw", "nthu.edu.tw", "nycu.edu.tw", "ncku.edu.tw",
  "pchome.com.tw", "momoshop.com.tw", "shopee.tw", "books.com.tw", "line.me",
  "ptt.cc", "dcard.tw", "udn.com", "ltn.com.tw", "cna.com.tw",
  "cathaybk.com.tw", "ctbcbank.com", "esunbank.com.tw", "post.gov.tw", "thsrc.com.tw"
];

const SHARED_HOSTING_EXCEPTIONS = [
  "sites.google.com", "docs.google.com", "forms.gle", "github.io", "gitlab.io",
  "pages.dev", "netlify.app", "vercel.app", "herokuapp.com", "firebaseapp.com",
  "web.app", "blogspot.com", "wordpress.com", "000webhostapp.com", "ngrok.io",
  "ngrok-free.app", "trycloudflare.com"
];

const TARGET_BRANDS = [
  "paypal", "facebook", "apple", "icloud", "google", "gmail", "microsoft",
  "outlook", "amazon", "netflix", "ebay", "skype", "instagram", "dropbox",
  "chase", "hsbc", "postepay", "telenor", "dhl", "fedex", "steam", "shopee",
  "cathay", "ctbc", "esun", "fubon", "line", "binance"
];

const SUSPICIOUS_KEYWORDS = [
  "login", "signin", "verify", "verification", "secure", "security",
  "account", "update", "confirm", "banking", "password", "suspended",
  "unlock", "billing", "webscr", "cgi-bin", "auth", "wallet", "validate"
];

const SUSPICIOUS_TLDS = [
  "tk", "ml", "ga", "cf", "gq", "xyz", "top", "pw", "ws", "cc",
  "club", "click", "work", "buzz", "loan", "zip", "mov", "icu", "cfd"
];

const FREE_HOSTS = [
  "blogspot.", "wordpress.", "weebly.", "000webhost", "5gbfree.",
  "freewebs.", "tripod.", "rel7.", "libero.it", "netlify.app",
  "herokuapp.", "firebaseapp.", "web.app", "pages.dev", "github.io",
  "sites.google.com", "docs.google.com", "ngrok."
];

function calcEntropy(str) {
  if (!str) return 0;
  const freq = {};
  for (const ch of str) freq[ch] = (freq[ch] || 0) + 1;
  const len = str.length;
  let ent = 0;
  for (const k in freq) {
    const p = freq[k] / len;
    ent -= p * Math.log2(p);
  }
  return ent;
}

function matchDomain(host, target) {
  return host === target || host.endsWith("." + target);
}

function localAnalyzeUrl(rawUrl, customWhitelist = [], htmlExtra = null) {
  const t0 = performance.now();
  const cleanUrl = (rawUrl || "").trim();
  let parsed;
  try {
    parsed = new URL(cleanUrl.includes("://") ? cleanUrl : "http://" + cleanUrl);
  } catch {
    return {
      url: cleanUrl,
      model_name: "Offline Local Heuristic Engine",
      prediction_label: 0,
      verdict: "safe",
      verdict_zh: "略過非標準網址",
      risk_score: 0,
      whitelisted: false,
      reasons: ["非 HTTP/HTTPS 網頁網址"],
      fusion_mode: "offline_local",
      latency_ms: 0
    };
  }

  const host = (parsed.hostname || "").toLowerCase();
  const path = (parsed.pathname || "").toLowerCase();
  const query = (parsed.search || "").toLowerCase();
  const fullLower = cleanUrl.toLowerCase();
  const parts = host.split(".").filter(Boolean);
  const tld = parts[parts.length - 1] || "";
  const isIp = /^\d{1,3}(\.\d{1,3}){3}$/.test(host);

  const isShared = SHARED_HOSTING_EXCEPTIONS.some((exc) => matchDomain(host, exc));
  const allWhitelist = [...BUILTIN_TRUSTED_DOMAINS, ...(customWhitelist || [])];
  const matchedWl = (!isIp && !cleanUrl.includes("@") && !isShared)
    ? allWhitelist.find((d) => matchDomain(host, d))
    : null;

  if (matchedWl && !(htmlExtra && htmlExtra.CrossDomainPasswordForms > 0)) {
    return {
      url: cleanUrl,
      model_name: "Offline Local Heuristic Engine",
      prediction_label: 0,
      verdict: "safe",
      verdict_zh: "安全網站（本地白名單認證）",
      risk_score: 1.0,
      whitelisted: true,
      whitelist_reason: `命中本地白名單 (${matchedWl})`,
      registrable_domain: matchedWl,
      reasons: [`✅ 命中本地可信白名單網域 (${matchedWl})，已通過防偽驗證`],
      fusion_mode: "offline_local",
      latency_ms: Number((performance.now() - t0).toFixed(2))
    };
  }

  let score = 8;
  const reasons = [];

  if (isShared) {
    score += 18;
    reasons.push(`⚠️ '${host}' 屬共用託管平台，不套用白名單自動放行`);
  }
  if (isIp) {
    score += 38;
    reasons.push("🚨 網址直接使用 IP 位址作為主機");
  }
  if (cleanUrl.includes("@")) {
    score += 35;
    reasons.push("🚨 網址包含 '@' 符號（具高度跳轉混淆風險）");
  }
  if (host.includes("xn--")) {
    score += 30;
    reasons.push("🚨 偵測到 Punycode (xn--) 同形異義字偽裝網域");
  }

  // 品牌偽裝檢查
  const regGuess = parts.length >= 2 ? parts.slice(-2).join(".") : host;
  const regBase = regGuess.split(".")[0];
  const subAndPath = `${parts.slice(0, -2).join(".")} ${path} ${query}`;
  const spoofedBrand = TARGET_BRANDS.find((b) => subAndPath.includes(b) && !regBase.includes(b));
  if (spoofedBrand) {
    score += 34;
    reasons.push(`🚨 偵測到品牌偽裝行為：網址包含 '${spoofedBrand}' 但主網域不符`);
  }

  const kwHits = SUSPICIOUS_KEYWORDS.filter((kw) => fullLower.includes(kw));
  if (kwHits.length >= 2) {
    score += 24;
    reasons.push(`⚠️ 包含多個敏感帳密關鍵字（${kwHits.slice(0, 4).join(", ")}）`);
  } else if (kwHits.length === 1) {
    score += 10;
    reasons.push(`ℹ️ 網址包含敏感關鍵字（${kwHits[0]}）`);
  }

  if (SUSPICIOUS_TLDS.includes(tld)) {
    score += 22;
    reasons.push(`⚠️ 使用高濫用風險頂級網域 (.${tld})`);
  }
  if (FREE_HOSTS.some((fh) => host.includes(fh))) {
    score += 18;
    reasons.push("⚠️ 託管於常見免費空間或動態網域");
  }
  if (cleanUrl.length > 75) {
    score += 12;
    reasons.push(`⚠️ 網址總長度偏長 (${cleanUrl.length} 字元)`);
  }
  if (parts.length > 4) {
    score += 14;
    reasons.push(`⚠️ 子網域層級過多 (${parts.length - 2} 層)`);
  }
  if ((host.match(/-/g) || []).length >= 2) {
    score += 14;
    reasons.push("⚠️ 主網域包含多個連字號 '-'，常見於仿冒網域");
  }
  const ent = calcEntropy(fullLower);
  if (ent >= 4.45) {
    score += 14;
    reasons.push(`⚠️ 網址資訊熵偏高 (${ent.toFixed(2)})，具亂碼混淆特徵`);
  }
  if (parsed.protocol === "http:" && kwHits.length >= 1) {
    score += 12;
    reasons.push("⚠️ 登入或驗證頁面未採用 HTTPS 加密連線");
  }

  // HTML 靜態高危特徵融合
  if (htmlExtra) {
    if (htmlExtra.CrossDomainPasswordForms > 0) {
      score += 30;
      reasons.push(`🚨 網頁偵測到跨網域密碼表單 (${htmlExtra.CrossDomainPasswordForms} 個)`);
    }
    if (htmlExtra.HiddenIframes > 0) {
      score += 15;
      reasons.push(`⚠️ 網頁偵測到隱藏 iframe (${htmlExtra.HiddenIframes} 個)`);
    }
    if (htmlExtra.MetaRefreshes > 0) {
      score += 12;
      reasons.push(`⚠️ 網頁偵測到 Meta Refresh 自動跳轉`);
    }
  }

  if (host.endsWith(".gov.tw") || host.endsWith(".edu.tw") || host.endsWith(".gov") || host.endsWith(".edu")) {
    score = Math.max(2, score - 25);
    reasons.push("🛡️ 屬於政府/學術高信任網域後綴");
  }

  score = Math.min(99.5, Math.max(1, score));

  let verdict = "safe";
  let verdictZh = "正常安全網站（離線引擎）";
  let predLabel = 0;
  if (score >= 60) {
    verdict = "phishing";
    verdictZh = "高風險釣魚網站（離線引擎攔截）";
    predLabel = 1;
  } else if (score >= 38) {
    verdict = "suspicious";
    verdictZh = "可疑網站（建議提高警覺）";
  }

  if (reasons.length === 0) {
    reasons.push("✅ 未偵測到明顯可疑 URL 特徵（離線規則模式）");
  }

  return {
    url: cleanUrl,
    model_name: "Offline Local Heuristic Engine",
    prediction_label: predLabel,
    verdict,
    verdict_zh: verdictZh,
    risk_score: Number(score.toFixed(2)),
    threshold: 0.6,
    whitelisted: false,
    registrable_domain: regGuess,
    reasons,
    model_breakdown: { "Offline Rules": Number(score.toFixed(2)) },
    fusion_mode: htmlExtra ? "offline_url_html" : "offline_local",
    latency_ms: Number((performance.now() - t0).toFixed(2))
  };
}
