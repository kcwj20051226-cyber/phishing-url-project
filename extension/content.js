/**
 * Phishing Shield - Content Script (即時 DOM 特徵擷取 & 可疑網頁頂部警示條)
 *
 * 與後端 src/validate_html_features.py 保持完全一致的特徵定義：
 *   - model_six_features: HasTitle, NoOfiFrame, HasSubmitButton, HasHiddenFields, HasPasswordField, NoOfImage
 *   - additional_review_features: CrossDomainForms, CrossDomainPasswordForms, HiddenIframes, MetaRefreshes
 */

(function () {
  if (window.top !== window.self) return;

  function extractDomFeatures() {
    const title = (document.title || "").trim();
    const iframes = Array.from(document.querySelectorAll("iframe"));
    let hiddenIframes = 0;
    for (const f of iframes) {
      const style = window.getComputedStyle(f);
      const w = f.getAttribute("width");
      const h = f.getAttribute("height");
      if (
        f.hidden ||
        f.getAttribute("aria-hidden") === "true" ||
        style.display === "none" ||
        style.visibility === "hidden" ||
        w === "0" ||
        h === "0"
      ) {
        hiddenIframes += 1;
      }
    }

    const images = document.querySelectorAll("img").length;
    const passwordInputs = document.querySelectorAll('input[type="password"]').length;
    const hiddenInputs = document.querySelectorAll('input[type="hidden"]').length;
    const submitButtons = document.querySelectorAll(
      'input[type="submit"], input[type="image"], button[type="submit"], button:not([type])'
    ).length;

    let metaRefreshes = 0;
    for (const m of document.querySelectorAll("meta[http-equiv]")) {
      if ((m.getAttribute("http-equiv") || "").toLowerCase() === "refresh") {
        metaRefreshes += 1;
      }
    }

    const baseHost = (window.location.hostname || "").toLowerCase();
    let crossDomainForms = 0;
    let crossDomainPasswordForms = 0;

    for (const form of document.querySelectorAll("form")) {
      const action = form.getAttribute("action") || "";
      let isCross = false;
      try {
        const targetUrl = new URL(action || window.location.href, window.location.href);
        const destHost = (targetUrl.hostname || "").toLowerCase();
        isCross = Boolean(baseHost && destHost && baseHost !== destHost);
      } catch {
        isCross = false;
      }
      const hasPass = form.querySelector('input[type="password"]') !== null;
      if (isCross) {
        crossDomainForms += 1;
        if (hasPass) crossDomainPasswordForms += 1;
      }
    }

    return {
      html_features: {
        HasTitle: title ? 1 : 0,
        NoOfiFrame: iframes.length,
        HasSubmitButton: submitButtons > 0 ? 1 : 0,
        HasHiddenFields: hiddenInputs > 0 ? 1 : 0,
        HasPasswordField: passwordInputs > 0 ? 1 : 0,
        NoOfImage: images
      },
      html_extra: {
        CrossDomainForms: crossDomainForms,
        CrossDomainPasswordForms: crossDomainPasswordForms,
        HiddenIframes: hiddenIframes,
        MetaRefreshes: metaRefreshes
      }
    };
  }

  function showWarningBanner(result) {
    if (document.getElementById("phishing-shield-warn-banner")) return;
    const banner = document.createElement("div");
    banner.id = "phishing-shield-warn-banner";
    banner.style.cssText = [
      "position: fixed",
      "top: 0",
      "left: 0",
      "right: 0",
      "z-index: 2147483647",
      "background: linear-gradient(90deg, #92400e, #b45309)",
      "color: #ffffff",
      "font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
      "font-size: 13px",
      "padding: 10px 16px",
      "display: flex",
      "align-items: center",
      "justify-content: space-between",
      "box-shadow: 0 4px 12px rgba(0,0,0,0.3)"
    ].join(";");

    const topReason = (result.reasons && result.reasons[0]) ? result.reasons[0] : "偵測到異常特徵，請勿輕易輸入帳密";
    banner.innerHTML = `
      <div style="display:flex;align-items:center;gap:10px;">
        <span style="font-size:18px;">⚠️</span>
        <div>
          <strong>Phishing Shield 安全提醒（風險分數：${result.risk_score}%）</strong>
          <span style="opacity:0.92;margin-left:8px;">${topReason}</span>
        </div>
      </div>
      <button id="ps-dismiss-btn" style="background:rgba(255,255,255,0.2);color:#fff;border:1px solid rgba(255,255,255,0.4);border-radius:6px;padding:4px 10px;cursor:pointer;font-size:12px;">關閉提醒</button>
    `;
    document.documentElement.prepend(banner);
    const btn = document.getElementById("ps-dismiss-btn");
    if (btn) btn.addEventListener("click", () => banner.remove());
  }

  try {
    const { html_features, html_extra } = extractDomFeatures();
    chrome.runtime.sendMessage(
      {
        type: "DOM_FEATURES_REPORT",
        url: window.location.href,
        html_features,
        html_extra
      },
      (resp) => {
        if (chrome.runtime.lastError) return;
        if (resp && resp.action === "warn" && resp.result) {
          showWarningBanner(resp.result);
        }
      }
    );
  } catch {
    // 忽略受限頁面錯誤
  }
})();
