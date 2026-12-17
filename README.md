# 🛡️ 智慧型釣魚網站偵測系統 (Phishing URL & HTML Detection System v2.0)

國立暨南國際大學資訊管理學系專題研究（期末完整版）

## 👥 團隊成員
- `113213021` 陳昱維
- `113213065` 謝承道
- `113213069` 蘇資晉
- `113213076` 王志騰
- `113213077` 温佳哲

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
- `reports/`：期末專案報告書 (`FINAL_PROJECT_REPORT.md`) 與期中簡報／計畫書
- `src/`：特徵萃取、防偽白名單、模型訓練、融合推論、錯誤分析與圖表生成程式碼

---

## 🚀 快速啟動指南

```powershell
# 1. 啟動本地 FastAPI ML 推論引擎（供瀏覽器外掛即時連線）
.venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8765

# 2. 啟動 Streamlit 網頁展示介面（另開一個終端機視窗）
.venv\Scripts\python.exe -m streamlit run app/streamlit_app.py

# 3. 載入 Chrome / Edge 瀏覽器外掛
#    前往 chrome://extensions/ -> 開啟開發人員模式 -> 載入未封裝項目 -> 選擇 extension/ 資料夾
#    開啟 extension/demo_interception_lab.html 即可立即體驗即時攔截！
```
