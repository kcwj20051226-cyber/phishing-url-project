# 🛡️ 智慧型釣魚網站偵測系統 (Phishing URL & HTML Detection System v2.0)

國立暨南國際大學資訊管理學系專題研究（期末完整版）

## 👥 團隊成員
- `113213021` 陳昱維
- `113213065` 謝承道
- `113213069` 蘇資晉
- `113213076` 王志騰

---

## 🎯 期末五大目標與核心成果

1. **進階集成演算法**：導入 XGBoost、LightGBM、Extra Trees、HistGradientBoosting 與字元級 Char N-gram TF-IDF 模型。
2. **模型集成與融合（大幅降低誤判率）**：建置 5-Fold OOF **Hybrid Stacking Fusion**、驗證集閾值校準（`th=0.635`）及 **URL + HTML 雙模態風險融合**。
3. **錯誤導向特徵優化與防偽白名單**：URL 特徵由期中 17 項擴展至 **56 項**（資訊熵、品牌偽裝、免費託管、路徑結構、Punycode 等），並實作具防子網域偽裝與共用託管排除之可信白名單守門員。
4. **完整技術手冊與專案報告書**：詳見 [`docs/TECHNICAL_MANUAL.md`](docs/TECHNICAL_MANUAL.md) 與 [`reports/FINAL_PROJECT_REPORT.md`](reports/FINAL_PROJECT_REPORT.md)。
5. **輕量級瀏覽器即時攔截外掛**：Chrome / Edge Manifest V3 外掛（`extension/`）結合本地 FastAPI 推論引擎（`api/server.py`），支援毫秒級高風險攔截與離線降級保護。

### 📊 期中 vs 期末核心效能對照（相同 1,500 筆測試集）

| 指標 | 期中基準 (RF, 17 特徵) | 期末 Hybrid Fusion (th=0.50) | 期末 Fusion + 閾值校準 + 白名單 | 改善幅度 |
|---|---:|---:|---:|---:|
| **Accuracy** | 88.73% | **97.13%** | 96.80% | **+8.07% ~ +8.40%** |
| **Precision** | 89.85% | 97.07% | **97.56%** | **+7.71%** |
| **Recall** | 87.33% | **97.20%** | 96.00% | **+8.67% ~ +9.87%** |
| **F1-score** | 88.57% | **97.14%** | 96.77% | **+8.20% ~ +8.57%** |
| **ROC-AUC** | 0.9492 | **0.9950** | **0.9950** | **+0.0458** |
| **誤判率 (FPR / FP)** | 9.87% (74 筆) | 2.93% (22 筆) | **2.40% (18 筆)** | **誤判減少 75.68%** |
| **漏判率 (FNR / FN)** | 12.67% (95 筆) | **2.80% (21 筆)** | 4.00% (30 筆) | **漏判減少 68.43%** |

### 未見網域補充實驗

使用同一份 10,000 筆已清理網址，以 Public Suffix List 的註冊網域（eTLD+1）分組，IP 網址按 IP 分組，無法分組的網址會列入排除筆數。每次保留一折驗證、一折測試，剩餘五折訓練。訓練內部的五折堆疊也按網域分組，並且只用驗證集選閾值。

```powershell
python -m pip install -r requirements.txt
python -m src.evaluate_unseen_domains --seeds 42 43 44
```

各次實驗的資料分布、零網域交集檢查、模型分數與推論核對記錄位於 [outputs/unseen_domains/](outputs/unseen_domains/)。[三次結果總表](outputs/unseen_domains/stability.csv)列出期中基準、期末融合模型和套用閾值及白名單後的分數。白名單是專案既有的先驗規則，因此「未見」指網址所屬網域未出現在該次訓練及驗證資料。

---

## 📂 專案架構
- `api/`：FastAPI 本地即時推論引擎 (`server.py`)
- `app/`：Streamlit 互動式展示與管理介面 (`streamlit_app.py`)
- `data/`：原始與處理後資料集、56 項特徵表與防偽白名單 (`whitelist_domains.json`)
- `demo_samples/`：HTML 靜態分析離線測試案例
- `docs/`：完整技術手冊 (`TECHNICAL_MANUAL.md`)
- `extension/`：Chrome / Edge Manifest V3 即時攔截瀏覽器外掛與安全攔截展示頁 (`demo_interception_lab.html`)
- `models/`：已訓練之集成與融合模型（`.joblib` / `.pkl`）
- `outputs/`：實驗報表（`tables/`）與 8 張高解析圖表（`figures/`）
- `reports/`：期末專案報告書 (`FINAL_PROJECT_REPORT.md`)、期末簡報 (`釣魚網站偵測系統_期末簡報.pptx/.pdf`) 與期中簡報／計畫書
- `src/`：特徵萃取、防偽白名單、模型訓練、融合推論、錯誤分析與圖表生成程式碼

---

## 🚀 快速啟動與外掛安裝指南

### 步驟 1：取得專案（二選一）
- **使用 Git**：
  ```powershell
  git clone https://github.com/kcwj20051226-cyber/phishing-url-project.git
  cd phishing-url-project
  ```
- **直接下載**：於 GitHub 專案頁點選綠色 **`<> Code`** → **`Download ZIP`**，下載後解壓縮至本機資料夾。

### 步驟 2：安裝 Chrome / Edge 瀏覽器外掛（30 秒即可離線體驗）
1. 開啟瀏覽器並前往 `chrome://extensions/`（Edge 請前往 `edge://extensions/`）。
2. 開啟 **「開發人員模式」** → 點選 **「載入未封裝項目」**。
3. 選取專案內的 **`extension/`** 整個資料夾（不需選裡面的單一檔案）。
4. 將工具列的 **Phishing Shield** 釘選即可使用；即使尚未啟動 Python 後端，外掛也會自動進入 **「🟡 離線規則模式」** 提供基礎防護。

### 步驟 3：啟動完整 AI 融合模型（啟用 `🟢 ML 後端已連線`）
- **方式 A — Windows 一鍵啟動（推薦，需 Python 3.10–3.12）**：
  直接雙擊專案根目錄的 **`啟動系統.bat`**，首次執行會自動建立 `.venv`、安裝 `requirements.txt` 套件，並自動開啟 FastAPI（`:8765`）與 Streamlit（`:8501`）兩個視窗。
- **方式 B — 手動於終端機啟動**：
  第一次設定請依[期末版使用流程](使用流程.txt)建立虛擬環境並安裝 `requirements.txt` 指定版本，確保套件版本與附帶的模型一致：

```powershell
# 1. 啟動本地 FastAPI ML 推論引擎（供瀏覽器外掛即時連線）
.\.venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8765

# 2. 啟動 Streamlit 網頁展示介面（另開一個終端機視窗）
.\.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py
```

啟動後點開瀏覽器右上角外掛圖示，確認顯示 **`🟢 ML 後端已連線`**，或前往 `http://127.0.0.1:8765/health` 確認 `status` 為 `ok` 且 `engine.loaded` 為 `true`；接著用瀏覽器開啟 **`extension/demo_interception_lab.html`** 即可立即體驗高風險即時攔截！示範時可先驗證警示頁顯示 Hybrid Stacking ML，再停止 FastAPI 重做一次確認自動降級為離線規則引擎，重啟後點開外掛彈窗即可確認恢復連線。

在有 Chrome、Edge 和 Node.js 的 Windows 環境可執行自動彩排。先關閉正在使用 8765 的專案伺服器，讓測試自行啟停。測試使用獨立設定檔，正常網站也由本機測試頁代替。

```powershell
.venv\Scripts\python.exe -m pip install playwright
.venv\Scripts\python.exe tests/rehearse_extension.py --output rehearsal/result.json
```

## URL 與 HTML 配對驗證（本機補充實驗）

從 [UCI PhiUSIIL #967](https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset) 取得 ZIP。先安裝 requirements.txt 的相依套件，再按實際下載位置指定 ZIP 或 CSV。程式只讀取表格，不會連線至樣本網址。

```powershell
python -m src.evaluate_url_html_fusion "$env:TEMP\phi967_local.zip" --size 10000 --seeds 42 43 44
python -m unittest discover -s tests -p test_fusion.py
python -m pip install playwright
python tests/rehearse_extension.py --repeat 5 --output "$env:TEMP\phishing-rehearsal\result.json"
```

- 固定抽樣後按註冊網域分組。每次用同一切分重新訓練 URL 與 HTML 兩個分支。所有方法固定閾值 0.5，只使用驗證集選取 URL 權重。驗證 F1 相同時優先採用較大的 URL 權重。實驗不會覆蓋正式模型。
- [五組比較](outputs/url_html_fusion/comparison.csv) 中，fixed_FN 與 new_FN 代表相對於只看網址時補救及新增的漏判，fixed_FP 與 new_FP 同理。另附[驗證集權重搜尋](outputs/url_html_fusion/weight_search.csv)、[切分紀錄](outputs/url_html_fusion/splits.json)及[平均與樣本標準差](outputs/url_html_fusion/summary.csv)。若要跑完整資料，指定 `--size 0 --output outputs/fusion_full`，以免混用結果。
- 外掛彩排需要本機 Node.js、Chrome 和 Edge，以及可用的 8765 埠。採用隔離設定檔和本機測試頁，先測啟動，再關閉及重啟後端。頁面計時不含後端啟動及外部網站網路延遲。詳見[期末報告](reports/FINAL_PROJECT_REPORT.md)的補充實驗。
