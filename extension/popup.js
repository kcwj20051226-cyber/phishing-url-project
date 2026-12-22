document.addEventListener("DOMContentLoaded", async () => {
  const backendStatusEl = document.getElementById("backendStatus");
  const toggleEl = document.getElementById("toggleProtection");
  const verdictBadgeEl = document.getElementById("verdictBadge");
  const riskScoreEl = document.getElementById("riskScoreText");
  const currentUrlEl = document.getElementById("currentUrl");
  const currentReasonsEl = document.getElementById("currentReasons");
  const btnAddWl = document.getElementById("btnAddCurrentWl");
  const manualInput = document.getElementById("manualUrlInput");
  const btnManualTest = document.getElementById("btnManualTest");
  const btnDemoIntercept = document.getElementById("btnDemoIntercept");
  const manualResultEl = document.getElementById("manualResult");
  const logListEl = document.getElementById("logList");

  const [activeTab] = await chrome.tabs.query({ active: true, currentWindow: true });
  const activeTabId = activeTab ? activeTab.id : null;
  const activeUrl = activeTab ? activeTab.url || "" : "";

  function renderVerdict(result, fallbackUrl) {
    currentUrlEl.textContent = (result && result.url) || fallbackUrl || "無作用中網頁";
    if (!result) {
      verdictBadgeEl.className = "badge safe";
      verdictBadgeEl.textContent = "系統頁面";
      riskScoreEl.textContent = "--";
      currentReasonsEl.innerHTML =
        "<li>目前為瀏覽器內部頁面或本機檔案；可使用下方「即時網址快篩」或「一鍵展示即時攔截畫面」測試！</li>";
      return;
    }

    const v = result.verdict || "safe";
    verdictBadgeEl.className = `badge ${v}`;
    verdictBadgeEl.textContent = result.verdict_zh || v;
    riskScoreEl.textContent = `${Number(result.risk_score).toFixed(1)}% 風險`;

    currentReasonsEl.innerHTML = "";
    (result.reasons || []).slice(0, 3).forEach((r) => {
      const li = document.createElement("li");
      li.textContent = r;
      currentReasonsEl.appendChild(li);
    });
  }

  function renderStatsAndLogs(settings) {
    const s = settings.stats || { totalScanned: 0, blockedCount: 0, warnedCount: 0 };
    document.getElementById("statScanned").textContent = s.totalScanned || 0;
    document.getElementById("statBlocked").textContent = s.blockedCount || 0;
    document.getElementById("statWarned").textContent = s.warnedCount || 0;

    const logs = settings.recentLogs || [];
    if (logs.length === 0) {
      logListEl.innerHTML = '<div class="empty-msg">尚無偵測紀錄</div>';
      return;
    }
    logListEl.innerHTML = "";
    logs.slice(0, 8).forEach((item) => {
      const div = document.createElement("div");
      div.className = "log-item";
      const color =
        item.verdict === "phishing"
          ? "#f87171"
          : item.verdict === "suspicious"
          ? "#fbbf24"
          : "#34d399";
      div.innerHTML = `
        <span class="log-url" title="${item.url}">${item.time} ${item.url}</span>
        <span class="log-score" style="color:${color}">${Number(item.risk_score).toFixed(0)}%</span>
      `;
      logListEl.appendChild(div);
    });
  }

  function refreshPopup() {
    chrome.runtime.sendMessage(
      { type: "GET_POPUP_STATE", tabId: activeTabId, tabUrl: activeUrl },
      (resp) => {
        if (chrome.runtime.lastError || !resp) {
          backendStatusEl.textContent = "⚠️ 正在初始化背景服務，請再點一次圖示";
          return;
        }
        toggleEl.checked = Boolean(resp.settings.protectionEnabled);
        if (resp.backendHealth && resp.backendHealth.online) {
          backendStatusEl.textContent = "🟢 ML 後端已連線 (Hybrid Stacking)";
          backendStatusEl.style.color = "#34d399";
        } else {
          backendStatusEl.textContent = "🟡 離線規則模式（雙擊「啟動系統.bat」啟用 ML）";
          backendStatusEl.style.color = "#fbbf24";
        }
        renderVerdict(resp.tabResult, activeUrl);
        renderStatsAndLogs(resp.settings);
      }
    );
  }

  refreshPopup();

  toggleEl.addEventListener("change", () => {
    chrome.runtime.sendMessage({ type: "TOGGLE_PROTECTION", enabled: toggleEl.checked });
  });

  btnAddWl.addEventListener("click", () => {
    try {
      const parsed = new URL(activeUrl);
      if (parsed.protocol !== "http:" && parsed.protocol !== "https:") throw new Error("not web");
      const host = parsed.hostname;
      if (!host) throw new Error("invalid");
      chrome.runtime.sendMessage({ type: "ADD_WHITELIST", domain: host, url: activeUrl }, (resp) => {
        btnAddWl.textContent = resp && resp.ok ? `✅ 已加入白名單 (${resp.domain})` : "加入失敗";
        refreshPopup();
      });
    } catch {
      btnAddWl.textContent = "此分頁非一般網站，無需加入白名單";
    }
  });

  function runManualCheck() {
    const u = manualInput.value.trim();
    if (!u) {
      manualInput.focus();
      return;
    }
    manualResultEl.style.display = "block";
    manualResultEl.textContent = "分析中...";
    chrome.runtime.sendMessage({ type: "MANUAL_TEST_URL", url: u }, (resp) => {
      if (chrome.runtime.lastError || !resp || !resp.result) {
        manualResultEl.textContent = "分析失敗，請稍後再試。";
        return;
      }
      const r = resp.result;
      const color =
        r.verdict === "phishing"
          ? "#f87171"
          : r.verdict === "suspicious"
          ? "#fbbf24"
          : "#34d399";
      const engineTag = r.backendOnline ? "Hybrid Stacking ML" : "離線規則引擎";
      manualResultEl.innerHTML = `
        <div style="font-weight:700;color:${color};margin-bottom:4px;">
          ${r.verdict_zh}（風險 ${Number(r.risk_score).toFixed(2)}%）
        </div>
        <div style="color:#94a3b8;font-size:11px;margin-bottom:4px;">引擎：${engineTag} • ${r.latency_ms} ms</div>
        <div>${(r.reasons || []).slice(0, 3).join("<br>")}</div>
      `;
      refreshPopup();
    });
  }

  btnManualTest.addEventListener("click", runManualCheck);
  manualInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter") runManualCheck();
  });

  btnDemoIntercept.addEventListener("click", () => {
    btnDemoIntercept.disabled = true;
    btnDemoIntercept.textContent = "🚨 啟動即時攔截示範中...";
    chrome.runtime.sendMessage(
      {
        type: "DEMO_INTERCEPT_URL",
        url: manualInput.value.trim(),
        tabId: activeTabId,
        tabUrl: activeUrl
      },
      (response) => {
        if (!chrome.runtime.lastError && response?.ok) {
          window.close();
          return;
        }
        manualResultEl.textContent = "目前未判定為高風險或外掛服務無回應，請重新測試。";
        btnDemoIntercept.disabled = false;
        btnDemoIntercept.textContent = "🚨 一鍵展示即時攔截畫面";
      }
    );
  });
});
