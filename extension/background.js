/**
 * Phishing Shield - Manifest V3 Background Service Worker (強化穩定版)
 *
 * 修正重點：
 * 1. 快速探測本地 FastAPI (600ms timeout) + 10 秒離線冷卻快取，避免未開後端時卡頓 2 秒
 * 2. 同時監聽 onBeforeNavigate、tabs.onUpdated 與 onErrorOccurred，將判定高風險的分頁導向警示頁
 * 3. 開啟 Popup 時若當前分頁尚未掃描，立即即時分析並更新徽章
 * 4. 「一鍵展示即時攔截畫面」即使在 chrome:// 頁面也能開啟新分頁完整展示
 */

importScripts("detector_local.js");

const API_BASE = "http://127.0.0.1:8765";
const API_ANALYZE_TIMEOUT_MS = 650;
const API_HEALTH_TIMEOUT_MS = 600;
const OFFLINE_COOLDOWN_MS = 10000;

const tempBypassUrls = new Set();
const tabResults = new Map();
const recentChecks = new Map(); // key: `${tabId}|${url}` -> timestamp

let backendOfflineUntil = 0;

const DEFAULT_SETTINGS = {
  protectionEnabled: true,
  customWhitelist: [],
  stats: {
    totalScanned: 0,
    blockedCount: 0,
    warnedCount: 0,
    safeCount: 0
  },
  recentLogs: []
};

async function getSettings() {
  const stored = await chrome.storage.local.get(Object.keys(DEFAULT_SETTINGS));
  return {
    protectionEnabled: stored.protectionEnabled ?? DEFAULT_SETTINGS.protectionEnabled,
    customWhitelist: stored.customWhitelist ?? [],
    stats: stored.stats ?? { ...DEFAULT_SETTINGS.stats },
    recentLogs: stored.recentLogs ?? []
  };
}

function isInspectableUrl(url) {
  if (!url || typeof url !== "string") return false;
  if (
    url.startsWith("chrome://") ||
    url.startsWith("chrome-extension://") ||
    url.startsWith("edge://") ||
    url.startsWith("about:") ||
    url.startsWith("file://")
  ) {
    return false;
  }
  if (url.startsWith("http://127.0.0.1") || url.startsWith("http://localhost")) {
    return false;
  }
  return url.startsWith("http://") || url.startsWith("https://");
}

async function fetchWithTimeout(url, options = {}, timeoutMs = API_ANALYZE_TIMEOUT_MS) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const resp = await fetch(url, { ...options, signal: controller.signal });
    clearTimeout(timer);
    return resp;
  } catch (err) {
    clearTimeout(timer);
    throw err;
  }
}

async function analyzeWithBackendOrFallback(url, htmlFeatures = null, htmlExtra = null, forceTryBackend = false) {
  const settings = await getSettings();
  const now = Date.now();

  if (forceTryBackend || now >= backendOfflineUntil) {
    try {
      const resp = await fetchWithTimeout(
        `${API_BASE}/api/analyze`,
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            url,
            html_features: htmlFeatures,
            html_extra: htmlExtra,
            use_whitelist: true,
            record_log: true
          })
        },
        API_ANALYZE_TIMEOUT_MS
      );
      if (resp.ok) {
        const data = await resp.json();
        data.backendOnline = true;
        backendOfflineUntil = 0;
        return data;
      }
    } catch {
      // Fall back if the server is unreachable or returns an invalid response.
    }
    backendOfflineUntil = Date.now() + OFFLINE_COOLDOWN_MS;
  }

  const localRes = localAnalyzeUrl(url, settings.customWhitelist, htmlExtra);
  localRes.backendOnline = false;
  return localRes;
}

function updateBadge(tabId, verdict) {
  if (!tabId || tabId < 0) return;
  let text = "✓";
  let color = "#10b981";
  if (verdict === "phishing") {
    text = "危";
    color = "#ef4444";
  } else if (verdict === "suspicious") {
    text = "!";
    color = "#f59e0b";
  }
  chrome.action.setBadgeText({ tabId, text }).catch(() => {});
  chrome.action.setBadgeBackgroundColor({ tabId, color }).catch(() => {});
}

async function recordScanResult(result) {
  const settings = await getSettings();
  const stats = settings.stats;
  stats.totalScanned += 1;
  if (result.verdict === "phishing") stats.blockedCount += 1;
  else if (result.verdict === "suspicious") stats.warnedCount += 1;
  else stats.safeCount += 1;

  const entry = {
    time: new Date().toLocaleTimeString("zh-TW", { hour12: false }),
    url: result.url,
    verdict: result.verdict,
    verdict_zh: result.verdict_zh,
    risk_score: result.risk_score,
    backendOnline: Boolean(result.backendOnline)
  };

  const recentLogs = [entry, ...settings.recentLogs].slice(0, 30);
  await chrome.storage.local.set({ stats, recentLogs });
}

function buildBlockedUrl(result) {
  const payload = encodeURIComponent(
    JSON.stringify({
      url: result.url,
      risk_score: result.risk_score,
      verdict_zh: result.verdict_zh,
      model_name: result.model_name,
      registrable_domain: result.registrable_domain || "",
      reasons: result.reasons || [],
      model_breakdown: result.model_breakdown || {},
      backendOnline: Boolean(result.backendOnline),
      latency_ms: result.latency_ms || 0
    })
  );
  return chrome.runtime.getURL(`blocked.html?data=${payload}`);
}

async function redirectToBlockedPage(tabId, result, allowNewTabFallback = false) {
  const blockedUrl = buildBlockedUrl(result);
  if (tabId && tabId >= 0) {
    try {
      await chrome.tabs.update(tabId, { url: blockedUrl });
      return;
    } catch {
      // fallback below
    }
  }
  if (allowNewTabFallback) {
    await chrome.tabs.create({ url: blockedUrl });
  }
}

async function isCurrentNavigation(tabId, url) {
  const tab = await chrome.tabs.get(tabId).catch(() => null);
  return Boolean(tab && (tab.pendingUrl || tab.url) === url);
}

async function handleNavigationCheck(tabId, url, isErrorFallback = false) {
  if (!isInspectableUrl(url)) return;
  if (tempBypassUrls.has(url)) {
    updateBadge(tabId, "suspicious");
    return;
  }

  // 防短時間重複觸發（onErrorOccurred 允許補救攔截）
  const key = `${tabId}|${url}`;
  const lastTs = recentChecks.get(key) || 0;
  if (!isErrorFallback && Date.now() - lastTs < 1500) {
    return;
  }
  recentChecks.set(key, Date.now());

  const settings = await getSettings();
  const result = await analyzeWithBackendOrFallback(url);
  if (!(await isCurrentNavigation(tabId, url))) return;
  tabResults.set(tabId, result);
  updateBadge(tabId, result.verdict);

  if (!isErrorFallback) {
    await recordScanResult(result);
  }

  if (settings.protectionEnabled && result.verdict === "phishing" && !result.whitelisted &&
      await isCurrentNavigation(tabId, url)) {
    await redirectToBlockedPage(tabId, result, false);
  }
}

// 攔截點 1：頁面開始導覽前即時攔截
chrome.webNavigation.onBeforeNavigate.addListener((details) => {
  if (details.frameId !== 0) return;
  handleNavigationCheck(details.tabId, details.url, false);
});

// 攔截點 2：分頁網址變更（涵蓋 SPA、書籤、file:// 跳轉）
chrome.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (changeInfo.url) {
    handleNavigationCheck(tabId, changeInfo.url, false);
  }
});

// 攔截點 3：若模擬釣魚網域因不存在而觸發 DNS 錯誤，仍強制導向紅色攔截頁
chrome.webNavigation.onErrorOccurred.addListener((details) => {
  if (details.frameId !== 0) return;
  if (details.error && details.error.includes("ERR_ABORTED")) return;
  handleNavigationCheck(details.tabId, details.url, true);
});

chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  (async () => {
    // 1. 來自 content.js：DOM 載入完成後之 URL+HTML 雙模態二次複檢
    if (msg.type === "DOM_FEATURES_REPORT" && sender.tab && sender.tab.id) {
      const tabId = sender.tab.id;
      const url = msg.url;
      if (!isInspectableUrl(url) || tempBypassUrls.has(url)) {
        sendResponse({ action: "none" });
        return;
      }
      const settings = await getSettings();
      const result = await analyzeWithBackendOrFallback(url, msg.html_features, msg.html_extra);
      if (!(await isCurrentNavigation(tabId, url))) {
        sendResponse({ action: "none" });
        return;
      }
      tabResults.set(tabId, result);
      updateBadge(tabId, result.verdict);

      if (settings.protectionEnabled && result.verdict === "phishing" && !result.whitelisted) {
        await redirectToBlockedPage(tabId, result, false);
        sendResponse({ action: "blocked", result });
        return;
      }
      if (settings.protectionEnabled && result.verdict === "suspicious") {
        sendResponse({ action: "warn", result });
        return;
      }
      sendResponse({ action: "safe", result });
      return;
    }

    // 2. 來自 popup.js：取得狀態；若當前分頁尚未掃描則立即即時分析
    if (msg.type === "GET_POPUP_STATE") {
      const settings = await getSettings();
      let backendHealth = { online: false };
      try {
        const resp = await fetchWithTimeout(`${API_BASE}/health`, {}, API_HEALTH_TIMEOUT_MS);
        const data = resp.ok ? await resp.json() : null;
        if (data?.status === "ok" && data.engine?.loaded === true) {
          backendHealth = { ...data, online: true };
          backendOfflineUntil = 0;
        } else {
          backendOfflineUntil = Date.now() + OFFLINE_COOLDOWN_MS;
        }
      } catch {
        backendHealth = { online: false };
        backendOfflineUntil = Date.now() + OFFLINE_COOLDOWN_MS;
      }

      let tabResult = msg.tabId ? tabResults.get(msg.tabId) || null : null;
      if (
        msg.tabId &&
        msg.tabUrl &&
        isInspectableUrl(msg.tabUrl) &&
        (!tabResult || tabResult.url !== msg.tabUrl ||
          Boolean(tabResult.backendOnline) !== backendHealth.online)
      ) {
        tabResult = await analyzeWithBackendOrFallback(msg.tabUrl, null, null, backendHealth.online);
        tabResults.set(msg.tabId, tabResult);
        updateBadge(msg.tabId, tabResult.verdict);
      }

      sendResponse({ settings, backendHealth, tabResult });
      return;
    }

    // 3. 來自 popup.js：手動快速檢測任意網址
    if (msg.type === "MANUAL_TEST_URL") {
      const result = await analyzeWithBackendOrFallback(msg.url, null, null, true);
      await recordScanResult(result);
      sendResponse({ result });
      return;
    }

    // 4. 來自 popup.js：一鍵展示即時攔截畫面（若當前分頁為系統頁則開新分頁）
    if (msg.type === "DEMO_INTERCEPT_URL") {
      const fallbackDemoUrl =
        "http://198.51.100.42/apple-icloud/verify-account/login.php?session=70ffb52d079109dca566";
      let targetUrl = (msg.url || "").trim() || fallbackDemoUrl;
      let result = await analyzeWithBackendOrFallback(targetUrl, null, null, true);

      // 若使用者未填釣魚網址導致非高風險，改以標準模擬釣魚連結展示攔截頁
      if ((result.verdict !== "phishing" || result.whitelisted) && targetUrl !== fallbackDemoUrl) {
        targetUrl = fallbackDemoUrl;
        result = await analyzeWithBackendOrFallback(targetUrl, null, null, true);
      }
      if (result.verdict !== "phishing" || result.whitelisted) {
        sendResponse({ ok: false, result });
        return;
      }

      await recordScanResult(result);

      let targetTabId = msg.tabId || null;
      const tabUrl = msg.tabUrl || "";
      const isSpecialTab =
        !targetTabId ||
        tabUrl.startsWith("chrome://") ||
        tabUrl.startsWith("edge://") ||
        tabUrl.startsWith("chrome-extension://");

      if (isSpecialTab) {
        await chrome.tabs.create({ url: buildBlockedUrl(result) });
      } else {
        await redirectToBlockedPage(targetTabId, result, true);
      }

      sendResponse({ ok: true, result });
      return;
    }

    // 5. 加入自訂白名單
    if (msg.type === "ADD_WHITELIST") {
      const domain = (msg.domain || "").trim().toLowerCase().replace(/^www\./, "");
      const settings = await getSettings();
      if (domain && !settings.customWhitelist.includes(domain)) {
        settings.customWhitelist.push(domain);
        settings.customWhitelist.sort();
        await chrome.storage.local.set({ customWhitelist: settings.customWhitelist });
      }
      let apiSynced = false;
      try {
        const resp = await fetchWithTimeout(
          `${API_BASE}/api/whitelist`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ domain })
          },
          800
        );
        apiSynced = resp.ok;
      } catch {
        apiSynced = false;
      }
      if (msg.url) tempBypassUrls.add(msg.url);
      sendResponse({ ok: true, domain, apiSynced });
      return;
    }

    // 6. 單次略過攔截
    if (msg.type === "BYPASS_ONCE") {
      if (msg.url) tempBypassUrls.add(msg.url);
      sendResponse({ ok: true });
      return;
    }

    // 7. 切換保護開關
    if (msg.type === "TOGGLE_PROTECTION") {
      await chrome.storage.local.set({ protectionEnabled: Boolean(msg.enabled) });
      sendResponse({ ok: true, enabled: Boolean(msg.enabled) });
      return;
    }

    sendResponse({ ok: false, error: "Unknown message type" });
  })();
  return true;
});

chrome.tabs.onRemoved.addListener((tabId) => {
  tabResults.delete(tabId);
});
