# 🛡️ 基於多層次進階集成與即時瀏覽器防護之智慧型釣魚網站偵測系統
## 期末專案報告書 (Final Project Report)

**課程／系所**：國立暨南國際大學 資訊管理學系 專題研究  
**團隊成員**：
- `113213021` 陳昱維
- `113213065` 謝承道
- `113213069` 蘇資晉
- `113213076` 王志騰
- `113213077` 温佳哲

**專案版本**：v2.0 期末完整版（延續期中專題並全面達成五大期末目標）  

---

## 摘要 (Executive Summary)

隨著網路釣魚（Phishing）攻擊手法日益精進，攻擊者大量運用品牌偽裝、免費共用託管空間、高熵隨機路徑與遭入侵正常網站來規避傳統黑名單偵測。本團隊於期中階段已建立基於 17 項 URL 基礎特徵之 Random Forest 模型（準確率 **88.73%**、誤判率 **9.87%**）與 HTML 靜態特徵分析雛型；然而期中評估亦揭示了**正常網站誤判率偏高（74 筆 FP）**、**免費空間品牌偽裝漏判（95 筆 FN）**以及**缺乏終端使用者即時攔截防護**等關鍵瓶頸。

為此，本期末專題全面落實原訂之**五大期末目標**：
1. **引進進階集成演算法**：導入 XGBoost、LightGBM、Extra Trees、HistGradientBoosting 與字元級 Char N-gram TF-IDF 模型。
2. **實施模型集成與融合，降低誤判率**：建立 5-Fold Out-Of-Fold **Hybrid Stacking Fusion** 元學習器，結合驗證集決策閾值最佳化（$\tau = 0.635$）與 URL+HTML 雙模態融合。
3. **針對誤判與漏判進行特徵優化（含防偽白名單）**：將 URL 特徵由 17 項擴展至 **56 項**（涵蓋資訊熵、品牌偽裝、免費託管、路徑結構、Punycode 等），並建置具防子網域偽裝與共用託管排除機制之可信白名單守門員。
4. **撰寫完整技術手冊與專案報告書**：完成架構、特徵、API 與部署之完整工程文件。
5. **開發輕量級瀏覽器外掛，展示即時攔截**：完成 Chrome / Edge Manifest V3 擴充功能（Phishing Shield v2.0）與本地 FastAPI 推論伺服器，實現毫秒級即時攔截與離線降級保護。

在與期中完全一致之 1,500 筆獨立測試集（`test.csv`）上，本系統取得顯著突破：
- **準確率 (Accuracy)** 由 **88.73%** 提升至 **97.13%**（閾值校準後 **96.80%**，淨提升 **+8.07% ~ +8.40%**）
- **ROC-AUC** 由 **0.9492** 躍升至 **0.9950**
- **誤判率 (FPR)** 由 **9.87% (74 筆)** 大幅壓低至 **2.40% (18 筆)**，**誤報減少 75.68%**
- **漏判率 (FNR)** 由 **12.67% (95 筆)** 降低至 **4.00% (30 筆)**，**漏報減少 68.43%**
- **總錯誤數** 由 **169 筆** 劇降至 **48 筆**，**整體錯誤減少 71.60%**

---

## 第一章 專案背景與期中瓶頸剖析

### 1.1 五大期末目標對照表

| 編號 | 期中規劃之期末目標 | 期末實際達成項目與對應檔案 |
|---:|---|---|
| 1 | 引進進階集成演算法 | 實作 XGBoost、LightGBM、Extra Trees、HistGradientBoosting 與 Char N-gram TF-IDF（`src/train_models.py`） |
| 2 | 實施模型集成與融合，降低誤判率 | 建置 Soft Voting、Tabular Stacking、5-Fold OOF Hybrid Stacking Fusion、驗證集閾值最佳化及 URL+HTML 雙模態風險融合（`src/train_models.py`, `src/predict.py`） |
| 3 | 針對誤判與漏判進行特徵優化，ex 白名單 | URL 特徵擴充至 56 項（`src/features.py`），建置具防偽驗證與共用託管排除之白名單模組（`src/whitelist.py`, `data/whitelist_domains.json`） |
| 4 | 完整技術手冊與專案報告書 | 完成 `docs/TECHNICAL_MANUAL.md` 與 `reports/FINAL_PROJECT_REPORT.md` |
| 5 | 開發輕量級瀏覽器外掛，展示即時攔截 | 完成 Chrome/Edge MV3 外掛（`extension/`）、本地 FastAPI 推論引擎（`api/server.py`）與離線模擬攔截展示頁（`extension/demo_interception_lab.html`） |

### 1.2 期中系統資料與錯誤根因診斷
深入檢視期中資料集（`train.csv`: 7,000 筆、`valid.csv`: 1,500 筆、`test.csv`: 1,500 筆，正常與釣魚 1:1 平衡）與期中 17 特徵 Random Forest 之 169 筆錯誤案例後，歸納出四大核心問題：
1. **特徵維度不足導致高漏判 (95 筆 FN)**：例如 `digilander.libero.it/facebookit/` 與 `intranet.mytvonline.co.uk/inform.htm`，由於網址短、特殊符號少，期中 17 特徵無法辨識「品牌字樣藏於路徑中」或「託管於免費空間」。
2. **缺乏路徑結構與信譽區分導致高誤判 (74 筆 FP)**：例如 `hawaii.gov/hdoa/adp`、`classes.uleth.ca/200303/mgt3862a/` 與 `discountleddisplays.com/site/`，因未區分 `.gov`/`.edu` 高信任後綴與網域/路徑比例，容易將正常網站誤判為釣魚。
3. **驗證集未被充分利用**：期中雖已切分 `valid.csv` (1,500 筆)，但模型訓練直接採用預設閾值 `0.50`，未針對誤判率進行校準。
4. **原始資料存在少量非標準字串雜訊**：資料探索發現 `phishing_site_urls.csv` 內含少量編碼毀損之非 ASCII 雜訊字串，且大多數網址不含 `http://`/`https://` 前綴（導致期中 `has_https` 辨別力極低）。新增 `non_ascii_ratio` 與字元級 N-gram 特徵有效提升了模型對此類雜訊的強健性。

---

## 第二章 系統方法論與技術創新

### 2.1 針對誤判與漏判之 56 項特徵工程優化
為維持實驗公平性，期末系統保留全部期中 17 項基礎特徵，並針對上述根因系統性新增 39 項特徵（共 56 項）：
- **品牌偽裝偵測 (`brand_impersonation`)**：比對超過 50 個全球與台灣常見金融、科技與電商品牌（PayPal、Facebook、Apple、Google、國泰、中信、玉山、蝦皮等）；當品牌字樣出現於子網域或路徑、但主註冊網域不符時立即標記為高危。
- **三層資訊熵特徵 (`url_entropy`, `domain_entropy`, `path_entropy`)**：利用 Shannon Entropy 精準捕捉隨機 DGA 子網域與長十六進位雜湊值（如 `has_hex_token`）。
- **結構與比例細分化**：分離主網域連字號 (`dash_in_domain`)、主網域數字比例 (`digit_ratio_domain`)、路徑內點號 (`dot_in_path_count`)、路徑深度 (`path_depth`) 與百分比編碼數 (`percent_count`)。
- **託管平台與網域信譽**：整合免費託管平台 (`has_free_host`)、短網址 (`has_shortener`)、高濫用風險 TLD (`is_suspicious_tld`)、高信任政學後綴 (`is_trusted_tld`) 與防偽白名單訊號 (`is_whitelisted_domain`)。

### 2.2 防偽白名單與共用託管排除機制
本系統之白名單模組（`src/whitelist.py`）內建 110+ 個全球及台灣常見政府、大專院校（含 `ncnu.edu.tw`）、金融與主流平台網域，並納入四大防偽保護：
- 僅比對解析後之真實主機與可註冊網域 (eTLD+1)，完全防堵 `paypal.com.evil.tk` 與 `evil.com/google.com` 偽裝。
- 含 `@` 符號或純 IP 網址一律拒絕白名單。
- 強制排除 28 個共用託管平台（如 `docs.google.com`、`sites.google.com`、`github.io`、`netlify.app`），防止攻擊者借殼上市繞過防線。

### 2.3 多模態 Hybrid Stacking Fusion 與閾值最佳化
單靠手工設計之結構特徵仍可能遺漏細微的字元序列模式；反之，單靠字元模型較缺乏明確語意可解釋性。因此本系統採用 **Hybrid Stacking Fusion**：
1. 第一層以 5-Fold Stratified Cross-Validation 訓練 4 個結構化樹集成模型（XGBoost、LightGBM、Random Forest、Extra Trees）與 1 個字元級模型（Char 3~5-gram TF-IDF + Logistic Regression）。
2. 第二層以 5 個基學習器之 Out-Of-Fold 機率作為輸入，訓練正規化 `LogisticRegression` Meta-Learner 自動學習最佳融合權重。
3. 於獨立驗證集 (`valid.csv`) 上搜尋最大化 $F_1 - 0.25 \times \text{FPR}$ 之決策閾值，求得最佳閾值 $\tau = 0.635$，並劃分「安全 / 可疑警告 / 高風險攔截」三級機制。
4. 結合既有 HTML Random Forest 六特徵模型與靜態高危規則（跨網域密碼表單、隱藏 iframe、Meta Refresh），完成 Layer 3 雙模態綜合風險融合。

---

## 第三章 實驗結果與消融分析

所有實驗均於與期中完全一致之切分資料集（Train: 7,000 / Valid: 1,500 / Test: 1,500）上執行，確保期中與期末效能具 100% 公平可比性。

### 3.1 全體模型測試集效能比較表

| 模型名稱 | Accuracy | Precision | Recall | F1-score | ROC-AUC | FPR (誤判率) | FP | FN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Logistic Regression (56f) | 0.9067 | 0.9260 | 0.8840 | 0.9045 | 0.9681 | 0.0707 | 53 | 87 |
| Decision Tree (56f) | 0.9020 | 0.9025 | 0.9013 | 0.9019 | 0.9086 | 0.0973 | 73 | 74 |
| Random Forest (56f) | 0.9420 | 0.9486 | 0.9347 | 0.9416 | 0.9801 | 0.0507 | 38 | 49 |
| Extra Trees (56f) | 0.9467 | 0.9503 | 0.9427 | 0.9465 | 0.9824 | 0.0493 | 37 | 43 |
| HistGradientBoosting (56f) | 0.9487 | 0.9493 | 0.9480 | 0.9486 | 0.9847 | 0.0507 | 38 | 39 |
| XGBoost (56f) | 0.9420 | 0.9450 | 0.9387 | 0.9418 | 0.9839 | 0.0547 | 41 | 46 |
| LightGBM (56f) | 0.9433 | 0.9463 | 0.9400 | 0.9431 | 0.9832 | 0.0533 | 40 | 45 |
| Soft Voting Ensemble (56f) | 0.9420 | 0.9438 | 0.9400 | 0.9419 | 0.9829 | 0.0560 | 42 | 45 |
| Stacking Ensemble (Tabular 56f) | 0.9467 | 0.9491 | 0.9440 | 0.9465 | 0.9836 | 0.0507 | 38 | 42 |
| Char N-gram TF-IDF + LR | 0.9573 | 0.9586 | 0.9560 | 0.9573 | 0.9931 | 0.0413 | 31 | 33 |
| **Hybrid Stacking Fusion (th=0.50)** | **0.9713** | **0.9707** | **0.9720** | **0.9714** | **0.9950** | **0.0293** | **22** | **21** |
| **🏆 Hybrid Stacking Fusion + Threshold (0.635) + Whitelist** | **0.9680** | **0.9756** | **0.9600** | **0.9677** | **0.9950** | **0.0240** | **18** | **30** |

![Model Performance Comparison](../outputs/figures/model_comparison.png)

### 3.2 期中 → 期末消融實驗進程 (Ablation Study)

為量化每一項期末優化策略的真實貢獻，本團隊進行了 7 階段逐步消融實驗：

| 消融階段 | Accuracy | Precision | Recall | F1-score | ROC-AUC | FPR | FP | FN |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 1. 期中基準 (RF, 17 特徵) | 88.73% | 89.85% | 87.33% | 88.57% | 0.9492 | 9.87% | 74 | 95 |
| 2. + 特徵工程優化 (RF, 56 特徵) | 94.20% | 94.86% | 93.47% | 94.16% | 0.9801 | 5.07% | 38 | 49 |
| 3. + 進階 Boosting (XGBoost, 56 特徵) | 94.20% | 94.50% | 93.87% | 94.18% | 0.9839 | 5.47% | 41 | 46 |
| 4. + 進階 Boosting (LightGBM, 56 特徵) | 94.33% | 94.63% | 94.00% | 94.31% | 0.9832 | 5.33% | 40 | 45 |
| 5. + 結構化 Stacking 集成 (56 特徵) | 94.67% | 94.91% | 94.40% | 94.65% | 0.9836 | 5.07% | 38 | 42 |
| 6. + 多模態 Hybrid Stacking Fusion (th=0.50) | **97.13%** | 97.07% | **97.20%** | **97.14%** | **0.9950** | 2.93% | 22 | **21** |
| 7. + 閾值校準 (th=0.635) 與防偽白名單守門 | 96.80% | **97.56%** | 96.00% | 96.77% | **0.9950** | **2.40%** | **18** | 30 |

**關鍵洞見**：
1. **特徵工程貢獻最大單步躍升**：僅將特徵由 17 項優化至 56 項，即讓相同 Random Forest 準確率暴增 **+5.47%**，誤判減半（74 → 38 筆）、漏判近乎減半（95 → 49 筆）。
2. **異質模型融合產生 1+1>2 效應**：結構化樹集成單獨最高為 94.87%，字元級模型單獨為 95.73%，但兩者透過 5-Fold OOF Meta-Learner 融合後一舉突破 **97.13%** 與 **0.9950 ROC-AUC**，展現極高的模型互補性。
3. **閾值調校顯著壓低誤判率**：將決策閾值由預設 `0.50` 調整至驗證集最佳點 `0.635` 後，Precision 提升至 **97.56%**，FPR 再進一步降至 **2.40%**（僅 18 筆誤報），有效降低使用者日常瀏覽干擾。

![Ablation Progression](../outputs/figures/ablation_progression.png)

### 3.3 混淆矩陣、ROC/PR 曲線與特徵重要度視覺化

![Confusion Matrix Midterm vs Final](../outputs/figures/confusion_matrix_comparison.png)

![ROC and PR Curves](../outputs/figures/roc_pr_curves.png)

![Threshold Optimization](../outputs/figures/threshold_optimization.png)

![Top 15 Feature Importances](../outputs/figures/feature_importance_rf.png)

由 Top 15 特徵重要度排行圖（綠色標示期末新增特徵）可見，期末新設計之 `path_length`、`domain_to_url_ratio`、`path_to_url_ratio`、`url_entropy`、`path_entropy`、`dot_in_path_count`、`has_free_host`、`brand_impersonation` 等特徵名列前茅，充分驗證了錯誤導向特徵工程的有效性。

---

### 3.4 未見網域補充實驗

使用相同的已清理網址資料，按 Public Suffix List 界定的註冊網域分組，IP 網址按 IP 分組。每次重訓的訓練、驗證及測試集彼此沒有網域重疊，堆疊模型的內部五折也採用網域分組。閾值以各次驗證集決定。這項補充實驗評估網址模型在未見網域上的表現，仍沿用專案既有白名單。

三次切分的[結果總表](../outputs/unseen_domains/stability.csv)提供準確率、精確率、召回率、F1、ROC-AUC、誤報及漏報。各次實驗重載新訓練的模型，重算測試集指標，並抽查正式推論介面和批次評估的分數與分類是否一致。三次切分都來自同一資料集，分數範圍用於觀察切分敏感度。

| 網址模型 | 平均準確率 | 準確率範圍 | 平均召回率 |
|---|---:|---:|---:|
| 期中 Random Forest（17 特徵） | 86.45% | 86.02%–87.04% | 83.41% |
| 期末 Hybrid Fusion（閾值 0.50） | 93.10% | 92.47%–93.84% | 87.75% |
| 期末 Hybrid Fusion（驗證集閾值與白名單） | 91.93% | 91.67%–92.10% | 84.63% |

10,000 筆原始實驗樣本中，有 332 筆無法按網域或 IP 分組。三次測試集分別有 1,380、1,381、1,381 筆。使用驗證集所選閾值後，三次誤報分別由 10、12、13 筆降為 8、5、6 筆，漏報則由 75、85、91 筆增為 101、105、109 筆。白名單沒有改變這三次測試的分類，觀察到的誤報與漏報變化來自閾值。三次共抽查 46 筆正式推論，結果均與批次評估相符。

## 第四章 期中 vs 期末錯誤改善與案例分析

| 錯誤類別 | 期中錯誤數 | 期末錯誤數 | 成功修復案例數 | 淨減少數 | 降幅 (%) |
|---|---:|---:|---:|---:|---:|
| **False Positive（正常誤判為釣魚）** | 73 | 18 | 64 | 55 | **-75.34%** |
| **False Negative（釣魚漏判為正常）** | 96 | 30 | 72 | 66 | **-68.75%** |
| **總錯誤數 (Total Errors)** | **169** | **48** | **136** | **121** | **-71.60%** |

### 4.1 成功修復之期中經典案例（取自 `outputs/tables/fixed_error_cases.csv`）

| 網址範例 | 真實標籤 | 期中預測 | 期末預測 | 期末風險分數 | 修復類型與原因 |
|---|---|---|---|---:|---|
| `digilander.libero.it/facebookit/` | Phishing | Legitimate (漏判) | **Phishing** | **99.81%** | 修復漏判：免費空間 + 路徑品牌偽裝 (`facebook`) |
| `intranet.mytvonline.co.uk/inform.htm` | Phishing | Legitimate (漏判) | **Phishing** | **86.59%** | 修復漏判：子網域結構 + 字元 N-gram 融合識別 |
| `www.erzurumsarkinsaat.com.tr/.../cliente.php` | Phishing | Legitimate (漏判) | **Phishing** | **99.77%** | 修復漏判：動態腳本副檔名 + 路徑特徵 |
| `hawaii.gov/hdoa/adp` | Legitimate | Phishing (誤判) | **Legitimate** | **4.15%** | 修復誤判：`.gov` 高信任後綴與結構特徵 |
| `discountleddisplays.com/site/` | Legitimate | Phishing (誤判) | **Legitimate** | **35.22%** | 修復誤判：結構比例正常，無混淆/品牌偽裝 |
| `classes.uleth.ca/200303/mgt3862a/` | Legitimate | Phishing (誤判) | **Legitimate** | **56.67%** | 修復誤判：低於最佳化高風險閾值 63.5% |

### 4.2 剩餘困難案例分析與雙模態補強意義
觀察期末剩餘之 30 筆漏判（如 `www.netofficials.com/language/services.php`、`www.mpiturbo.com/form/use/fr1/form1.html`），多屬**遭駭客入侵之合法網站（Compromised Sites）**或極短無特徵釣魚網址，單純從 URL 字串難以與正常網頁區隔；而 `www.tscluna.sk/online/telenor.htm` 風險分數已上升至 **52.84%**，落入本系統三段式設計的「**可疑黃色警告區間 (45.5% ~ 63.5%)**」，在瀏覽器端仍會跳出頂部提醒條保護使用者，並搭配 Layer 3 HTML DOM 跨網域表單與隱藏 iframe 檢查完成最後一道防線。

---

## 第五章 系統實作與課堂即時展示腳本

### 5.1 Streamlit 智慧型偵測與管理平台
更新後的 `app/streamlit_app.py` 提供六大功能頁籤：
1. **🔍 URL 即時偵測**：支援切換 10 種模型、一鍵載入 4 組經典 Demo 案例、顯示 5 個基學習器投票長條圖與 56 項特徵明細。
2. **🧩 HTML 與雙模態融合分析**：保留期中六特徵/五特徵消融模型，並新增 Layer 3 URL+HTML 綜合風險融合判定與 JSON 報告匯出。
3. **🛡️ 白名單與誤判優化管理**：即時測試防偽白名單、動態新增/移除自訂白名單網域，並互動檢視期中 vs 期末錯誤修復表。
4. **📊 模型效能與消融實驗**：KPI 指標卡片、消融進程表、全體模型表與 8 張高解析圖表。
5. **🌐 瀏覽器即時攔截外掛**：一鍵檢查本地 FastAPI 健康狀態與外掛安裝引導。
6. **📖 專案介紹**：完整呈現五大期末目標與團隊分工。

### 5.2 瀏覽器外掛即時攔截現場展示流程（建議 3 分鐘 Demo）
1. **啟動推論引擎**：執行 `.venv\Scripts\python.exe -m uvicorn api.server:app --host 127.0.0.1 --port 8765`。
2. **載入外掛**：於 Chrome `chrome://extensions/` 載入 `extension/` 資料夾，點擊外掛圖示確認顯示 `🟢 ML 後端已連線 (Hybrid Stacking)`。
3. **展示白名單放行**：開啟 `https://www.ncnu.edu.tw/`，外掛圖示顯示綠色 `✓`，風險 `1.0%`，說明防偽白名單即時放行。
4. **展示即時攔截**：開啟 `extension/demo_interception_lab.html`，點擊模擬品牌偽裝連結（如 `http://paypal-login-security-verify.account-check.tk/...`）或子網域白名單偽裝連結（`http://www.google.com.security-update-portal.xyz/...`），瀏覽器於數十毫秒內立即跳轉至紅色 `blocked.html` 保護頁，展示 5 個模型集成投票結果與中文攔截理由。
5. **展示誤報自我修正**：於攔截頁示範「加入白名單並放行」或「返回安全頁面」流程，展現實用性與使用者體驗平衡。

---

## 第六章 結論與未來展望

### 6.1 結論
本期末專題成功從期中的基礎 URL 分類實驗，演進為兼具**高精度、低誤報、可解釋性與終端即時防護能力**的完整資安應用系統。透過 56 項錯誤導向特徵工程、防偽白名單、5-Fold OOF Hybrid Stacking Fusion 與驗證集閾值校準，我們在完全相同的測試集上將準確率推升至 **97.13%**（閾值優化後 **96.80%**）、ROC-AUC 達 **0.9950**、誤判率大降 **75.68%**，並透過 Chrome Manifest V3 外掛將 AI 防護真正落實於使用者日常瀏覽場景。

### 6.2 研究限制與未來展望
1. **資料集時效性與擴充**：未來可定期串接 PhishTank、OpenPhish 與 Tranco Top 1M 最新威脅情資進行自動化增量重訓，以對抗新型態短生命週期釣魚網域。
2. **WHOIS / DNS / TLS 憑證即時情報**：若允許外掛或企業代理伺服器執行非同步網路查詢，可進一步納入網域註冊天數（Domain Age）與憑證簽發機構特徵，強化對遭入侵舊站點（Compromised Sites）之識別。
3. **視覺截圖比對（Logo / 頁面相似度）**：針對高度仿冒金融登入介面，未來可結合輕量級視覺嵌入模型（如感知雜湊 pHash）偵測網頁視覺品牌抄襲。
