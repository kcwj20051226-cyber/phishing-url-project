# 📘 智慧型釣魚網站偵測系統 — 完整技術手冊 (Technical Manual)

**版本**：v2.0（期末完整版）  
**所屬單位**：國立暨南國際大學資訊管理學系專題團隊  
**開發團隊**：第十組 — 陳昱維、謝承道、蘇資晉、王志騰  

---

## 目錄

1. [系統總覽與技術架構](#1-系統總覽與技術架構)
2. [目錄結構與核心模組說明](#2-目錄結構與核心模組說明)
3. [環境建置與啟動指南](#3-環境建置與啟動指南)
4. [特徵工程規格書（17 項 → 56 項）](#4-特徵工程規格書17-項--56-項)
5. [防偽白名單守門機制 (Layer 1)](#5-防偽白名單守門機制-layer-1)
6. [進階集成演算法與模型融合架構 (Layer 2 & Layer 3)](#6-進階集成演算法與模型融合架構-layer-2--layer-3)
7. [本地 FastAPI 推論伺服器介面規格](#7-本地-fastapi-推論伺服器介面規格)
8. [輕量級瀏覽器外掛（Manifest V3）架構與安裝](#8-輕量級瀏覽器外掛manifest-v3架構與安裝)
9. [模型重訓與實驗重現流程](#9-模型重訓與實驗重現流程)
10. [安全性、隱私設計與故障排除](#10-安全性隱私設計與故障排除)

---

## 1. 系統總覽與技術架構

本系統採用**三層式多模態防禦架構 (Three-Layer Multi-Modal Defense Architecture)**，將「規則防偽」、「進階機器學習模型融合」與「瀏覽器即時攔截」整合為一體：

```mermaid
flowchart LR
    U[使用者瀏覽網址 / 頁面 DOM] --> L1{Layer 1: 防偽白名單檢查<br/>eTLD+1 & 共用託管排除}
    L1 -- 通過嚴格驗證 --> SAFE[✅ 安全放行<br/>Risk ≤ 1%]
    L1 -- 未命中 / 共用託管 --> FE[URL 特徵萃取 56 項<br/>+ 原始字串]
    FE --> M1[XGBoost]
    FE --> M2[LightGBM]
    FE --> M3[Random Forest]
    FE --> M4[Extra Trees]
    FE --> M5[Char N-gram TF-IDF]
    M1 & M2 & M3 & M4 & M5 --> META[Layer 2: 5-Fold OOF<br/>Stacking Meta-Learner<br/>最佳化閾值 th=0.635]
    META --> FUSE[Layer 3: URL+HTML<br/>雙模態風險融合<br/>URL 65% + HTML 35% + 規則加權]
    DOM[HTML 6 特徵 + 靜態高危規則<br/>跨網域密碼表單/隱藏 iframe] --> FUSE
    FUSE --> API[FastAPI 本地推論引擎<br/>127.0.0.1:8765]
    API --> EXT[Chrome/Edge MV3 外掛<br/>即時攔截頁 / 警示條]
    API --> WEB[Streamlit 儀表板<br/>即時檢測 / 消融比較 / 白名單管理]
```

### 核心設計原則
- **本地隱私優先 (Local-First Privacy)**：所有 URL 特徵解析、模型推論與白名單比對均於使用者本機執行，絕不將瀏覽紀錄上傳第三方雲端。
- **低誤報優先 (Low-FPR Calibration)**：透過驗證集最佳化決策閾值（`threshold = 0.635`）與三段式風險分級（安全 / 可疑提醒 / 高風險攔截），避免誤封正常網站。
- **離線自動降級 (Graceful Degradation)**：即使使用者尚未啟動本地 FastAPI 後端，Chrome 外掛仍可自動切換至內建 JS 啟發式引擎 (`detector_local.js`) 提供即時保護。

---

## 2. 目錄結構與核心模組說明

```text
Phishing/
├── api/
│   └── server.py                   # FastAPI 本地推論 API（供瀏覽器外掛即時呼叫）
├── app/
│   └── streamlit_app.py            # Streamlit 互動式網頁展示與管理儀表板
├── data/
│   ├── raw/phishing_site_urls.csv  # 原始釣魚/正常網址資料集
│   ├── processed/                  # 切分後之 train / valid / test 及其 56 項特徵表
│   └── whitelist_domains.json      # 內建可信網域、共用託管排除清單與使用者自訂白名單
├── demo_samples/                   # 離線 HTML 測試案例（正常與模擬釣魚網頁）
├── docs/
│   └── TECHNICAL_MANUAL.md         # 本技術手冊
├── extension/                      # Chrome / Edge Manifest V3 輕量級即時攔截外掛
│   ├── manifest.json               # MV3 設定檔
│   ├── background.js               # Service Worker（即時導覽攔截與 API 通訊）
│   ├── content.js                  # 頁面即時 DOM 特徵擷取與可疑網頁警示條
│   ├── detector_local.js           # 離線降級規則引擎與本地白名單
│   ├── popup.html / .css / .js     # 外掛彈出儀表板（快篩、統計、開關、一鍵 Demo）
│   ├── blocked.html / .css / .js   # 高風險釣魚即時攔截警告頁面
│   ├── demo_interception_lab.html  # 離線安全模擬攔截展示頁
│   └── icons/                      # 16 / 48 / 128 px 盾牌圖示
├── models/                         # 已訓練模型檔（.joblib / .pkl）
│   ├── hybrid_fusion_model.joblib  # 期末主力：Hybrid Stacking Fusion 封裝模型
│   ├── stacking_ensemble.pkl       # 結構化特徵 Stacking Ensemble
│   ├── soft_voting_ensemble.pkl    # Soft Voting Ensemble
│   ├── xgboost.pkl / lightgbm.pkl / extra_trees.pkl / histgradientboosting.pkl
│   ├── random_forest.pkl / decision_tree.pkl / logistic_regression.pkl / char_tfidf_lr.pkl
│   └── html_rf_v4_2_*.joblib       # HTML 六特徵 / 五特徵 Random Forest 模型
├── outputs/
│   ├── figures/                    # 8 張高解析度實驗評估圖表 (.png)
│   └── tables/                     # 模型比較表、消融表、錯誤分析表與摘要 JSON
├── reports/
│   ├── FINAL_PROJECT_REPORT.md     # 期末專案報告書
│   ├── 釣魚網站偵測計畫.pdf         # 期中計畫書
│   └── 釣魚網站偵測系統_30分鐘簡報.pdf
├── src/
│   ├── whitelist.py                # 防偽白名單與 eTLD+1 解析模組
│   ├── features.py                 # 56 項優化 URL 特徵萃取與中文風險解釋器
│   ├── extract_features_to_csv.py  # 批次特徵轉換腳本
│   ├── train_models.py             # 多模型訓練、5-Fold OOF Stacking 與閾值最佳化
│   ├── predict.py                  # 統一推論與 Layer 3 URL+HTML 融合模組
│   ├── error_analysis.py           # 期中 vs 期末錯誤改善分析腳本
│   ├── generate_figures.py         # 期末 8 張視覺化圖表產生腳本
│   └── validate_html_features.py   # HTML 靜態特徵解析器
├── requirements.txt                # Python 相依套件清單
└── 使用流程.txt                     # 快速啟動指令清單
```

---

## 3. 環境建置與啟動指南

### 3.1 環境需求
- **作業系統**：Windows 10 / 11（亦相容 macOS / Linux）
- **Python 版本**：Python 3.10 ~ 3.12（本專案已於 Python 3.12.15 驗證）
- **瀏覽器**：Google Chrome 或 Microsoft Edge（支援 Manifest V3）

### 3.2 建立虛擬環境與安裝套件

**方式 A：使用專案既有 `.venv`（若直接開啟桌面 `Phishing` 資料夾）**
```powershell
cd C:\Users\user\Desktop\Phishing
# 已預先建置完成，可直接執行後續指令
```

**方式 B：從零重建虛擬環境（使用 `uv` 或 `pip`）**
```powershell
# 使用 uv（推薦，速度快）
uv venv .venv --python 3.12
uv pip install --python .venv\Scripts\python.exe -r requirements.txt

# 或使用傳統 python venv
python -m venv .venv
.venv\Scripts\pip.exe install -r requirements.txt
```

### 3.3 啟動兩大核心服務

1. **啟動本地 FastAPI ML 推論引擎**（供瀏覽器外掛即時連線，Port `8765`）：
```powershell
cd C:\Users\user\Desktop\Phishing
.venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8765
```

2. **啟動 Streamlit 互動式網頁展示介面**（另開一個終端機視窗，Port `8501`）：
```powershell
cd C:\Users\user\Desktop\Phishing
.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py
```

---

## 4. 特徵工程規格書（17 項 → 56 項）

期末版本完整保留期中 17 項基礎特徵（`LEGACY_17_FEATURES`），並依據期中錯誤分析之 FP/FN 根因，新增 **39 項高辨別度特徵**（總計 **56 項**），定義於 `src/features.py`：

| 類別 | 數量 | 代表性特徵名稱 | 針對之誤判 (FP) / 漏判 (FN) 問題 |
|---|---:|---|---|
| **一、期中基礎特徵** | 17 | `url_length`, `domain_length`, `subdomain_count`, `dot_count`, `dash_count`, `at_count`, `digit_ratio`, `special_char_ratio`, `has_ip`, `has_https`, `has_login_word` 等 | 基礎字面長度、符號計數與 5 個關鍵字 |
| **二、路徑與結構細粒度** | 19 | `path_length`, `path_depth`, `query_length`, `query_param_count`, `fragment_length`, `slash_count`, `underscore_count`, `percent_count`, `tilde_count`, `dot_in_path_count`, `dash_in_domain`, `digit_count_domain`, `digit_ratio_domain`, `digit_count_path`, `domain_to_url_ratio`, `path_to_url_ratio`, `letter_ratio`, `non_ascii_ratio`, `has_www` | 區分「主網域異常」與「合法深層路徑」，降低長網址正常網站誤判；捕捉路徑內藏網域（如 `/www.paypal.com/`） |
| **三、資訊熵與混淆偵測** | 9 | `url_entropy`, `domain_entropy`, `path_entropy`, `token_count`, `max_token_length`, `avg_token_length`, `has_hex_token`, `has_double_slash_redirect`, `has_punycode` | 偵測 DGA 亂數子網域、長十六進位雜湊參數、`//` 跳轉與 `xn--` 同形異義字偽裝 |
| **四、品牌偽裝與信譽白名單** | 11 | `tld_length`, `is_common_tld`, `is_trusted_tld`, `is_suspicious_tld`, `has_free_host`, `has_shortener`, `has_script_ext`, `has_html_ext`, `suspicious_keyword_count`, `brand_impersonation`, `is_whitelisted_domain` | 修復如 `digilander.libero.it/facebookit/` 之免費空間品牌偽裝漏判；保護 `.gov`/`.edu` 與白名單網域降低誤報 |

---

## 5. 防偽白名單守門機制 (Layer 1)

傳統白名單若僅以「字串包含 (`"google.com" in url`)」實作，極易遭子網域偽裝或路徑偽裝繞過。`src/whitelist.py` 實作四道防偽檢查：

1. **精準主機與可註冊網域解析 (eTLD+1)**：支援雙層公開後綴（`.com.tw`, `.edu.tw`, `.gov.tw`, `.co.uk`, `.co.jp` 等），僅允許完全等於或合法子網域匹配（`host == target or host.endswith("." + target)`）。
   - `www.ncnu.edu.tw` → 匹配 `ncnu.edu.tw`（✅ 通過）
   - `paypal.com.evil-login.tk` → 可註冊網域為 `evil-login.tk`（❌ 拒絕白名單）
   - `evil.com/https://google.com` → 主機為 `evil.com`（❌ 拒絕白名單）
2. **`@` 憑證混淆攔截**：凡網址含 `@`（如 `https://google.com@evil.com`），一律禁止套用白名單。
3. **純 IP 位址排除**：IPv4 網址不適用網域白名單。
4. **共用託管平台排除清單 (`shared_hosting_exceptions`)**：即使主網域受信任，仍將 `sites.google.com`、`docs.google.com`、`forms.gle`、`github.io`、`netlify.app`、`pages.dev`、`ngrok-free.app` 等 28 個常見濫用託管平台強制排除於自動放行之外，直接交由 AI 集成模型嚴格審查。

白名單設定持久化於 `data/whitelist_domains.json`，支援透過 Streamlit 網頁、FastAPI 端點或 Chrome 外掛按鈕動態新增與移除。

---

## 6. 進階集成演算法與模型融合架構 (Layer 2 & Layer 3)

### 6.1 Layer 2：Hybrid Stacking Fusion（5-Fold OOF Meta-Learner）
系統融合兩類具高度互補性之特徵表示：
- **結構化樹集成家族（56 項工程特徵）**：`XGBoost`、`LightGBM`、`Random Forest`、`Extra Trees`
- **字元級文字模型（原始 URL 字串）**：`Char N-gram TF-IDF (3~5 gram, sublinear_tf, 35,000 dims) + Logistic Regression`

訓練流程採用嚴格 **5-Fold Stratified Out-Of-Fold (OOF)** 交叉驗證產生次級特徵，訓練正規化 `LogisticRegression` 作為 Meta-Learner，完全杜絕資料洩漏。學習出之 Meta 權重全為正值：
- `Char_TFIDF`: **7.1097**
- `LightGBM`: **1.5846**
- `Extra Trees`: **1.3968**
- `Random Forest`: **1.0898**
- `XGBoost`: **0.7292**

### 6.2 驗證集決策閾值最佳化
於獨立驗證集 (`valid.csv`, 1,500 筆) 上以 0.005 步長掃描閾值 $\tau \in [0.30, 0.75]$，最大化目標函數：

$$\text{Objective}(\tau) = F_1(\tau) - 0.25 \times \text{FPR}(\tau)$$

求得最佳高風險攔截閾值為 **$\tau_{\text{block}} = 0.635$**，並設定可疑警示下界 **$\tau_{\text{warn}} = 0.455$**，形成三段式決策：
- `Risk < 45.5%` → **安全 (Safe)**
- `45.5% ≤ Risk < 63.5%` → **可疑警告 (Suspicious)**（網頁頂部顯示黃色提醒條）
- `Risk ≥ 63.5%` → **高風險釣魚 (Phishing)**（立即攔截並跳轉至紅色保護頁）

### 6.3 Layer 3：URL + HTML 雙模態綜合風險融合
當具備 HTML 內容（來自 Streamlit 上傳或外掛 `content.js` 即時 DOM 擷取）時，系統執行雙模態融合：

$$\text{Score}_{\text{fused}} = \min\!\Big(100,\; 0.65 \times S_{\text{URL}} + 0.35 \times S_{\text{HTML\_RF}} + P_{\text{static}}\Big)$$

其中靜態高危規則加權 $P_{\text{static}}$ 包含：
- 跨網域密碼表單 (`CrossDomainPasswordForms > 0`)：**+25**
- 跨網域一般表單 (`CrossDomainForms > 0`)：**+8**
- 隱藏式 iframe (`HiddenIframes > 0`)：**+12**
- Meta Refresh 自動跳轉 (`MetaRefreshes > 0`)：**+10**

---

## 7. 本地 FastAPI 推論伺服器介面規格

伺服器位址：`http://127.0.0.1:8765`（互動式 Swagger 文件：`http://127.0.0.1:8765/docs`）

| Method | Endpoint | 說明 |
|---|---|---|
| `GET` | `/health` | 回傳後端引擎健康狀態、載入模型名稱、閾值、白名單數與掃描統計 |
| `POST` | `/api/analyze` | 執行三層融合偵測，回傳風險分數、判定等級、各基模型分數與中文理由 |
| `GET` | `/api/whitelist` | 查詢所有內建白名單、自訂白名單與共用託管排除清單 |
| `POST` | `/api/whitelist` | 新增使用者自訂白名單網域（Body: `{"domain": "example.com"}`） |
| `DELETE` | `/api/whitelist` | 移除使用者自訂白名單網域（Body: `{"domain": "example.com"}`） |
| `GET` | `/api/stats` | 查詢即時掃描統計與最近 50 筆偵測紀錄 |

### `POST /api/analyze` 範例請求與回應
**Request JSON**：
```json
{
  "url": "http://paypal-login-security-verify.account-check.tk/webscr/cmd=_login-run",
  "html_features": null,
  "html_extra": null,
  "use_whitelist": true
}
```
**Response JSON（節錄）**：
```json
{
  "verdict": "phishing",
  "verdict_zh": "高風險釣魚網站",
  "risk_score": 99.64,
  "threshold": 0.635,
  "whitelisted": false,
  "model_breakdown": {
    "XGBoost": 99.71,
    "LightGBM": 99.82,
    "Random Forest": 98.33,
    "Extra Trees": 97.67,
    "Char N-gram TF-IDF": 99.41
  },
  "reasons": [
    "🚨 偵測到「品牌偽裝」行為：知名品牌字樣出現於子網域或路徑，但主網域不相符",
    "⚠️ 使用高濫用風險之頂級網域 (TLD)",
    "⚠️ 網址包含多個敏感帳號／驗證關鍵字（共 4 個）"
  ],
  "latency_ms": 24.5
}
```

---

## 8. 輕量級瀏覽器外掛（Manifest V3）架構與安裝

### 8.1 元件職責
- **`background.js`**：監聽 `chrome.webNavigation.onBeforeNavigate`，於頁面載入前即呼叫本地 FastAPI 進行風險評估；若為高風險釣魚立即重定向至 `blocked.html` 並將圖示徽章標記為紅色 `危`。
- **`content.js`**：於頁面載入後擷取即時 DOM 特徵回傳 `background.js` 進行二次 URL+HTML 雙模態複檢；若判定可疑則於頁頂注入可關閉之黃色安全警示條。
- **`detector_local.js`**：當 FastAPI 後端未開啟時自動接手的離線啟發式引擎，確保離線展示零中斷。
- **`blocked.html`**：高風險即時攔截保護頁，呈現遭攔截網址、風險分數、多模型投票明細與三個操作按鈕（返回安全頁面 / 加入白名單並放行 / 僅本次忽略前往）。
- **`popup.html`**：點擊外掛圖示即可查看連線狀態、當前頁面評分、攔截開關、手動快篩欄、一鍵攔截展示鈕與最近紀錄。

### 8.2 Chrome / Edge 安裝步驟
1. 啟動本地推論引擎：`.venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8765`
2. 開啟 Chrome 瀏覽器並前往 `chrome://extensions/`（Edge 請前往 `edge://extensions/`）。
3. 開啟右上角 **「開發人員模式」**。
4. 點選 **「載入未封裝項目」**，選取 `C:\Users\user\Desktop\Phishing\extension`。
5. 以瀏覽器開啟 `extension/demo_interception_lab.html`，點選模擬釣魚連結即可現場展示即時攔截！

---

## 9. 模型重訓與實驗重現流程

若需重新萃取特徵、重新訓練所有模型並更新所有報表與圖表，請依序執行：

```powershell
cd C:\Users\user\Desktop\Phishing
.venv\Scripts\python.exe src/extract_features_to_csv.py
.venv\Scripts\python.exe src/train_models.py
.venv\Scripts\python.exe src/error_analysis.py
.venv\Scripts\python.exe src/generate_figures.py
```

整體流程耗時約 **60 ~ 90 秒**，將自動產出全部 `.pkl` / `.joblib` 模型檔、CSV 評估報表與 8 張 300 DPI 視覺化圖表。

---

## 10. 安全性、隱私設計與故障排除

| 常見問題 | 可能原因與解決方案 |
|---|---|
| 外掛右上角顯示「🟡 離線規則模式」 | 尚未啟動本地 FastAPI 伺服器。請執行 `.venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8765` 後重新點擊外掛圖示。 |
| Port 8765 或 8501 已被佔用 | 檢查是否重複開啟服務，或改用 `--port` 指定其他埠號（若變更 API 埠號需同步修改 `extension/background.js` 之 `API_BASE`）。 |
| Streamlit 顯示找不到模型檔 | 請先於專案根目錄執行 `.venv\Scripts\python.exe src/train_models.py`。 |
| 正常網站被誤攔截 | 於攔截頁面直接點擊「✅ 信任此網域並加入白名單」，或至 Streamlit「白名單與誤判優化管理」頁手動新增該網域。 |
