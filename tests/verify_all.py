r"""
期末完整端對端整合驗證測試腳本 (End-to-End Integration Verification Suite)
執行方式：.venv\Scripts\python.exe tests/verify_all.py
"""

import json
import py_compile
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))


def main():
    print("🧪 開始執行期末完整端對端整合測試...\n")

    # 1. Python 語法編譯檢查
    py_files = (
        list((BASE / "src").glob("*.py"))
        + [BASE / "api/server.py", BASE / "app/streamlit_app.py"]
    )
    for pyfile in py_files:
        py_compile.compile(str(pyfile), doraise=True)
    print(f"✅ [1/6] 全部 {len(py_files)} 支 Python 程式碼語法編譯通過")

    # 2. 瀏覽器外掛 Manifest V3 與圖示檢查
    manifest = json.loads((BASE / "extension/manifest.json").read_text(encoding="utf-8"))
    wl = json.loads((BASE / "data/whitelist_domains.json").read_text(encoding="utf-8"))
    for icon in manifest["icons"].values():
        assert (BASE / "extension" / icon).exists(), f"Missing icon: {icon}"
    for req_file in [
        "background.js", "content.js", "detector_local.js",
        "popup.html", "popup.css", "popup.js",
        "blocked.html", "blocked.css", "blocked.js",
        "demo_interception_lab.html",
    ]:
        assert (BASE / "extension" / req_file).exists(), f"Missing extension file: {req_file}"
    print(
        f"✅ [2/6] Chrome MV3 外掛設定檔、圖示與檔案完整 "
        f"(內建白名單 {len(wl['trusted_domains'])} 筆、共用託管排除 {len(wl['shared_hosting_exceptions'])} 筆)"
    )

    # 3. 防偽白名單單元驗證
    from src.whitelist import check_whitelist

    assert check_whitelist("https://www.ncnu.edu.tw/")["whitelisted"] is True
    assert check_whitelist("https://mail.google.com/")["whitelisted"] is True
    assert check_whitelist("http://paypal.com.evil-login.tk/verify")["whitelisted"] is False
    assert check_whitelist("http://evil.com/https://www.google.com")["whitelisted"] is False
    assert check_whitelist("https://google.com@evil.com/login")["whitelisted"] is False
    assert check_whitelist("https://docs.google.com/forms/d/fake")["whitelisted"] is False
    assert check_whitelist("https://docs.google.com/forms/d/fake")["shared_hosting"] is True
    assert check_whitelist("http://192.168.1.1/login")["whitelisted"] is False
    print("✅ [3/6] 防偽白名單 8 項安全測試全部通過（含子網域/路徑/@/共用託管/IP 偽裝防堵）")

    # 4. Hybrid Stacking Fusion URL 推論測試
    from src.predict import predict_hybrid_url_and_html, predict_single_url
    from src.validate_html_features import inspect

    r_safe = predict_single_url("https://www.ncnu.edu.tw/")
    r_phish1 = predict_single_url(
        "http://paypal-login-security-verify.account-check.tk/webscr/cmd=_login-run&id=982374"
    )
    r_phish2 = predict_single_url("digilander.libero.it/facebookit/")
    r_spoof = predict_single_url(
        "http://www.google.com.security-update-portal.xyz/signin/confirm-password"
    )

    assert r_safe["verdict"] == "safe" and r_safe["whitelisted"] is True
    assert r_phish1["verdict"] == "phishing"
    assert r_phish2["verdict"] == "phishing"
    assert r_spoof["verdict"] == "phishing"
    print(
        f"✅ [4/6] Hybrid Stacking Fusion 即時推論通過：\n"
        f"        - 暨大官網 (白名單)        : {r_safe['verdict']} ({r_safe['risk_score']}%, {r_safe['latency_ms']}ms)\n"
        f"        - PayPal 品牌偽裝釣魚      : {r_phish1['verdict']} ({r_phish1['risk_score']}%, {r_phish1['latency_ms']}ms)\n"
        f"        - 期中漏判案例修復 (FB)    : {r_phish2['verdict']} ({r_phish2['risk_score']}%, {r_phish2['latency_ms']}ms)\n"
        f"        - Google 子網域偽裝攻擊    : {r_spoof['verdict']} ({r_spoof['risk_score']}%, {r_spoof['latency_ms']}ms)"
    )

    # 5. Layer 3 URL + HTML 雙模態融合測試
    html_ok = inspect(BASE / "demo_samples/01_normal_demo.html", "https://www.bbc.com/news")
    html_bad = inspect(BASE / "demo_samples/03_phishing_warnings_demo.html", "https://example.com/")

    f_ok = predict_hybrid_url_and_html(
        "https://www.bbc.com/news", html_ok["model_six_features"], html_ok["additional_review_features"], use_whitelist=False
    )
    f_bad = predict_hybrid_url_and_html(
        "https://example.com/", html_bad["model_six_features"], html_bad["additional_review_features"]
    )
    assert f_ok["html_score"] is not None and f_ok["verdict"] == "safe", f"Expected safe for normal HTML, got {f_ok}"
    assert f_bad["html_score"] is not None and f_bad["verdict"] == "phishing", f"Expected phishing for bad HTML, got {f_bad}"
    print(
        f"✅ [5/6] Layer 3 URL+HTML 雙模態融合通過：\n"
        f"        - 01_normal_demo.html           : {f_ok['verdict']} (融合風險 {f_ok['risk_score']}%, HTML={f_ok['html_score']}%)\n"
        f"        - 03_phishing_warnings_demo.html: {f_bad['verdict']} (融合風險 {f_bad['risk_score']}%, HTML={f_bad['html_score']}%, 規則加權 +{f_bad['html_rule_penalty']})"
    )

    # 6. FastAPI 推論伺服器端點測試
    from api.server import AnalyzeRequest, analyze_url, get_stats, health_check, warmup_models

    warmup_models()
    h = health_check()
    assert h["status"] == "ok"
    resp = analyze_url(
        AnalyzeRequest(
            url="http://paypal-login-security-verify.account-check.tk/webscr/cmd=_login-run"
        )
    )
    assert resp["verdict"] == "phishing"
    st_info = get_stats()
    assert st_info["stats"]["total_scanned"] >= 1
    print(
        f"✅ [6/6] FastAPI 本地推論 API 驗證通過：status={h['status']}, "
        f"/api/analyze={resp['verdict']} ({resp['risk_score']}%, {resp['latency_ms']}ms)"
    )

    # 確認所有報表、圖表與文件均存在
    for artifact in [
        "outputs/tables/model_comparison.csv",
        "outputs/tables/ablation_study.csv",
        "outputs/tables/error_improvement_summary.csv",
        "outputs/tables/fixed_error_cases.csv",
        "outputs/tables/error_cases.csv",
        "outputs/figures/model_comparison.png",
        "outputs/figures/ablation_progression.png",
        "outputs/figures/confusion_matrix_comparison.png",
        "outputs/figures/roc_pr_curves.png",
        "outputs/figures/threshold_optimization.png",
        "outputs/figures/feature_importance_rf.png",
        "outputs/figures/label_distribution.png",
        "docs/TECHNICAL_MANUAL.md",
        "reports/FINAL_PROJECT_REPORT.md",
    ]:
        assert (BASE / artifact).exists(), f"Missing deliverable: {artifact}"

    print("\n🎉 所有期末專案模組、模型、API、外掛與報表文件 100% 通過驗證！")


if __name__ == "__main__":
    main()
