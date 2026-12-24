(function () {
  const params = new URLSearchParams(window.location.search);
  let data = {
    url: "未知網址",
    risk_score: 0,
    verdict_zh: "高風險釣魚網站",
    model_name: "Hybrid Stacking Fusion",
    registrable_domain: "",
    reasons: ["偵測到高風險釣魚特徵"],
    model_breakdown: {},
    backendOnline: false,
    latency_ms: 0
  };

  try {
    const raw = params.get("data");
    if (raw) {
      data = { ...data, ...JSON.parse(raw) };
    }
  } catch (err) {
    console.error("Failed to parse blocked payload:", err);
  }

  document.getElementById("blockedUrl").textContent = data.url;
  document.getElementById("riskScore").textContent = `${Number(data.risk_score).toFixed(2)}%`;
  document.getElementById("engineMode").textContent = data.backendOnline
    ? "🟢 Hybrid Stacking ML"
    : "🟡 離線規則引擎";
  document.getElementById("latencyMs").textContent = `${data.latency_ms ?? 0} ms`;

  const reasonList = document.getElementById("reasonList");
  reasonList.innerHTML = "";
  (data.reasons || []).forEach((r) => {
    const li = document.createElement("li");
    li.textContent = r.includes("未偵測到明顯可疑") ? "網址規則未命中，請參考模型風險分數。" : r;
    reasonList.appendChild(li);
  });

  const breakdownEntries = Object.entries(data.model_breakdown || {});
  if (breakdownEntries.length > 0) {
    document.getElementById("breakdownSection").style.display = "block";
    const grid = document.getElementById("breakdownGrid");
    grid.innerHTML = "";
    breakdownEntries.forEach(([name, score]) => {
      const card = document.createElement("div");
      card.className = "model-pill";
      const label = document.createElement("div");
      label.className = "m-name";
      label.textContent = name;
      const value = document.createElement("div");
      value.className = "m-score";
      value.textContent = `${Number(score).toFixed(1)}%`;
      card.append(label, value);
      grid.appendChild(card);
    });
  }

  document.getElementById("btnGoBack").addEventListener("click", () => {
    if (window.history.length > 1) {
      window.history.back();
    } else {
      window.close();
    }
  });

  document.getElementById("btnWhitelist").addEventListener("click", () => {
    let domain = data.registrable_domain;
    if (!domain) {
      try {
        domain = new URL(data.url).hostname;
      } catch {
        domain = "";
      }
    }
    if (!domain) {
      alert("無法解析此網址之網域名稱。");
      return;
    }
    chrome.runtime.sendMessage(
      { type: "ADD_WHITELIST", domain, url: data.url },
      () => {
        window.location.href = data.url;
      }
    );
  });

  document.getElementById("btnProceed").addEventListener("click", () => {
    const ok = confirm("此網站已被 AI 引擎判定為高風險釣魚網站，確定僅於此次繼續前往？");
    if (!ok) return;
    chrome.runtime.sendMessage(
      { type: "BYPASS_ONCE", url: data.url },
      () => {
        window.location.href = data.url;
      }
    );
  });
})();
