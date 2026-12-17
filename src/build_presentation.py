"""
期末專題成果簡報自動建置腳本 — 25 頁完整版 (Final Capstone Presentation Builder, 25 Slides)
輸出：
  - reports/釣魚網站偵測系統_期末簡報.pptx (16:9 寬螢幕, 25 頁, 含完整講者備忘稿)

五大部分結構（適合 5 位成員每人負責 5 頁，對應 25~30 分鐘期末簡報）：
  Part 1 (P1–P5)  : 封面、大綱、期中瓶頸、五大目標、資料集品質剖析
  Part 2 (P6–P10) : 三層防禦架構、特徵優化總覽、特徵深探(結構/資訊熵)、特徵深探(品牌偽裝)、防偽白名單
  Part 3 (P11–P15): 進階演算法選型、全體模型比較、5-Fold OOF Hybrid Stacking、閾值最佳化、7 階段消融實驗
  Part 4 (P16–P20): 混淆矩陣對照、ROC/PR 曲線、特徵重要度與可解釋性、錯誤修復實例剖析、URL+HTML 雙模態融合
  Part 5 (P21–P25): FastAPI 本地引擎、Chrome MV3 外掛架構、3 分鐘 Demo 腳本、工程文件與驗證、結論與展望 Q&A
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

BASE_DIR = Path(__file__).resolve().parent.parent
FIG_DIR = BASE_DIR / "outputs" / "figures"
OUT_PATH = BASE_DIR / "reports" / "釣魚網站偵測系統_期末簡報.pptx"

# 配色系統（延續期中簡報莫蘭迪青綠風格）
BG_LIGHT = RGBColor(0xF7, 0xFA, 0xFA)
NAVY = RGBColor(0x1A, 0x2B, 0x3C)
TEAL = RGBColor(0x1B, 0x7A, 0x6E)
TEAL_DARK = RGBColor(0x11, 0x5E, 0x59)
TEAL_SOFT = RGBColor(0xE6, 0xF4, 0xF1)
TEAL_BORDER = RGBColor(0xB2, 0xDF, 0xDB)
SLATE = RGBColor(0x47, 0x55, 0x69)
MUTED = RGBColor(0x64, 0x74, 0x8B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CARD_BORDER = RGBColor(0xD8, 0xE3, 0xE7)
RED = RGBColor(0xDC, 0x26, 0x26)
RED_SOFT = RGBColor(0xFE, 0xF2, 0xF2)
GREEN = RGBColor(0x05, 0x96, 0x69)
GREEN_SOFT = RGBColor(0xEC, 0xFD, 0xF5)
AMBER = RGBColor(0xD9, 0x77, 0x06)
AMBER_SOFT = RGBColor(0xFF, 0xFB, 0xEB)
BLUE = RGBColor(0x25, 0x63, 0xEB)
BLUE_SOFT = RGBColor(0xEF, 0xF6, 0xFF)
PURPLE = RGBColor(0x7C, 0x3A, 0xED)
PURPLE_SOFT = RGBColor(0xF5, 0xF3, 0xFF)

FONT_ZH = "Microsoft JhengHei"
TOTAL_SLIDES = 25


def set_bg(slide, color=BG_LIGHT):
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_notes(slide, text: str):
    slide.notes_slide.notes_text_frame.text = text.strip()


def add_textbox(
    slide, left, top, width, height, text,
    font_size=14, bold=False, color=NAVY, align=PP_ALIGN.LEFT,
    valign=MSO_ANCHOR.TOP, line_spacing=1.22
):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    p = tf.paragraphs[0]
    p.alignment = align
    p.line_spacing = line_spacing
    run = p.add_run()
    run.text = text
    run.font.name = FONT_ZH
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = color
    return box


def add_bullets(
    slide, left, top, width, height, items: list[tuple[str, str]],
    font_size=13, title_color=NAVY, body_color=SLATE, space_after=8
):
    box = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = Inches(0.05)
    tf.margin_right = Inches(0.05)
    tf.margin_top = Inches(0.04)
    tf.margin_bottom = Inches(0.04)
    for idx, (lead, body) in enumerate(items):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.space_after = Pt(space_after)
        p.line_spacing = 1.25
        r1 = p.add_run()
        r1.text = f"▪ {lead}"
        r1.font.name = FONT_ZH
        r1.font.size = Pt(font_size)
        r1.font.bold = True
        r1.font.color.rgb = title_color
        if body:
            r2 = p.add_run()
            r2.text = f"：{body}" if not body.startswith(" ") else body
            r2.font.name = FONT_ZH
            r2.font.size = Pt(font_size)
            r2.font.bold = False
            r2.font.color.rgb = body_color
    return box


def add_card(
    slide, left, top, width, height, fill_color=WHITE,
    border_color=CARD_BORDER, border_pt=1.0, radius=True
):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(
        shape_type, Inches(left), Inches(top), Inches(width), Inches(height)
    )
    if radius:
        shape.adjustments[0] = 0.06
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill_color
    if border_color is not None:
        shape.line.color.rgb = border_color
        shape.line.width = Pt(border_pt)
    else:
        shape.line.fill.background()
    return shape


def add_header(slide, kicker: str, title: str, page_num: int):
    bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(13.333), Inches(0.08))
    bar.fill.solid(); bar.fill.fore_color.rgb = TEAL; bar.line.fill.background()

    add_textbox(slide, 0.65, 0.28, 9.5, 0.32, kicker, font_size=13, bold=True, color=TEAL)
    add_textbox(slide, 0.65, 0.56, 12.0, 0.56, title, font_size=25, bold=True, color=NAVY)

    line = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.65), Inches(1.20), Inches(12.03), Inches(0.02))
    line.fill.solid(); line.fill.fore_color.rgb = TEAL_BORDER; line.line.fill.background()

    add_textbox(
        slide, 0.65, 7.08, 9.2, 0.28,
        "國立暨南國際大學資訊管理學系 ｜ 智慧型釣魚網站偵測系統期末成果報告",
        font_size=10, color=MUTED
    )
    add_textbox(
        slide, 11.4, 7.08, 1.28, 0.28,
        f"{page_num} / {TOTAL_SLIDES}",
        font_size=10, bold=True, color=TEAL, align=PP_ALIGN.RIGHT
    )


def add_picture_fit(slide, img_path: Path, left: float, top: float, max_w: float, max_h: float):
    if not img_path.exists():
        add_card(slide, left, top, max_w, max_h, fill_color=TEAL_SOFT)
        add_textbox(slide, left, top + max_h / 2 - 0.2, max_w, 0.4, f"找不到圖表：{img_path.name}", align=PP_ALIGN.CENTER)
        return
    with Image.open(img_path) as im:
        iw, ih = im.size
    ratio = iw / ih
    box_ratio = max_w / max_h
    if ratio > box_ratio:
        w = max_w
        h = max_w / ratio
    else:
        h = max_h
        w = max_h * ratio
    x = left + (max_w - w) / 2
    y = top + (max_h - h) / 2
    slide.shapes.add_picture(str(img_path), Inches(x), Inches(y), width=Inches(w), height=Inches(h))


def add_styled_table(
    slide, left, top, width, height, headers: list[str], rows: list[list[str]],
    col_widths: list[float] | None = None, font_size=11.0, highlight_last=False
):
    tbl_shape = slide.shapes.add_table(
        len(rows) + 1, len(headers), Inches(left), Inches(top), Inches(width), Inches(height)
    )
    table = tbl_shape.table
    if col_widths:
        for i, cw in enumerate(col_widths):
            table.columns[i].width = Inches(cw)

    for c_idx, h_text in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid(); cell.fill.fore_color.rgb = TEAL
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        p = cell.text_frame.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = h_text; r.font.name = FONT_ZH; r.font.size = Pt(font_size)
        r.font.bold = True; r.font.color.rgb = WHITE

    for r_idx, row in enumerate(rows):
        is_last = highlight_last and (r_idx == len(rows) - 1)
        bg = TEAL_SOFT if is_last else (WHITE if r_idx % 2 == 0 else RGBColor(0xF1, 0xF5, 0xF9))
        for c_idx, val in enumerate(row):
            cell = table.cell(r_idx + 1, c_idx)
            cell.fill.solid(); cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            p = cell.text_frame.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.CENTER
            r = p.add_run()
            r.text = str(val); r.font.name = FONT_ZH; r.font.size = Pt(font_size)
            r.font.bold = is_last
            r.font.color.rgb = TEAL_DARK if is_last else NAVY
    return table


def build_presentation():
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # =========================================================================
    # P1: 封面頁
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    left_bar = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0), Inches(0), Inches(0.32), Inches(7.5))
    left_bar.fill.solid(); left_bar.fill.fore_color.rgb = TEAL; left_bar.line.fill.background()

    add_card(s, 8.85, 0.75, 3.85, 6.0, fill_color=TEAL_SOFT, border_color=TEAL_BORDER, border_pt=1.5)
    add_textbox(s, 9.15, 1.12, 3.25, 0.4, "期末核心成果一覽", font_size=16, bold=True, color=TEAL_DARK)

    for idx, (big, desc, col) in enumerate([
        ("97.13%", "最終模型準確率 (ROC-AUC 0.9950)", TEAL),
        ("-75.7%", "誤判率 (FPR) 大幅壓低至 2.40%", GREEN),
        ("-71.6%", "總錯誤數由 169 筆降至 48 筆", BLUE),
        ("Chrome MV3", "輕量級瀏覽器外掛即時攔截實作", NAVY),
    ]):
        y = 1.72 + idx * 1.18
        add_card(s, 9.12, y, 3.32, 1.02, fill_color=WHITE, border_color=TEAL_BORDER)
        add_textbox(s, 9.30, y + 0.10, 2.95, 0.48, big, font_size=24, bold=True, color=col)
        add_textbox(s, 9.30, y + 0.58, 2.95, 0.34, desc, font_size=11.5, color=SLATE)

    add_textbox(s, 0.95, 1.15, 7.4, 0.4, "國立暨南國際大學 資訊管理學系 ｜ 期末專題成果報告", font_size=15, bold=True, color=TEAL)
    add_textbox(s, 0.95, 1.75, 7.5, 1.45, "智慧型釣魚網站\n偵測與即時防護系統", font_size=40, bold=True, color=NAVY, line_spacing=1.15)
    add_textbox(
        s, 0.95, 3.45, 7.5, 0.95,
        "進階集成演算法、多模態混合堆疊融合、防偽白名單特徵優化\n與 Chrome / Edge 輕量級即時攔截外掛實作",
        font_size=16, color=SLATE, line_spacing=1.45
    )
    sep = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(0.95), Inches(4.72), Inches(6.8), Inches(0.03))
    sep.fill.solid(); sep.fill.fore_color.rgb = TEAL; sep.line.fill.background()

    add_textbox(s, 0.95, 4.98, 7.4, 0.35, "專題團隊成員", font_size=13, bold=True, color=TEAL)
    add_textbox(
        s, 0.95, 5.38, 7.5, 0.85,
        "113213021 陳昱維　｜　113213065 謝承道　｜　113213069 蘇資晉\n"
        "113213076 王志騰　｜　113213077 温佳哲",
        font_size=14, color=NAVY, line_spacing=1.5
    )
    add_textbox(s, 0.95, 6.45, 7.4, 0.35, "GitHub: kcwj20051226-cyber/phishing-url-project  •  v2.0 Final Release", font_size=11, color=MUTED)
    add_notes(s, "【P1 開場】歡迎各位老師同學！本次期末報告共分五大章節，完整展示我們從期中 88.73% 進化至 97.13% 並落地 Chrome 即時攔截外掛的全程成果。")

    # =========================================================================
    # P2: 簡報大綱與五段式報告脈絡
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "簡報導覽", "報告大綱與五大章節脈絡（共 25 頁）", 2)

    parts = [
        ("Part 1", "P1 – P5", "專案回顧與資料剖析", "期中瓶頸診斷、五大期末目標對照、資料集分布與 Train-Serving 品質盤點", TEAL),
        ("Part 2", "P6 – P10", "三層架構、特徵與白名單", "三層式防禦設計、56 項優化特徵深探（結構/資訊熵/品牌偽裝）與防偽白名單", BLUE),
        ("Part 3", "P11 – P15", "進階集成與混合融合", "XGBoost / LightGBM / Char TF-IDF 比較、5-Fold OOF Stacking、閾值調校與消融實驗", PURPLE),
        ("Part 4", "P16 – P20", "效能評估與雙模態整合", "混淆矩陣、ROC/PR 曲線、特徵重要度、期中案例修復與 URL+HTML 融合", AMBER),
        ("Part 5", "P21 – P25", "瀏覽器外掛、展示與總結", "FastAPI 本地引擎、Chrome MV3 外掛、3 分鐘實機 Demo、文件驗證與未來展望", GREEN),
    ]
    for i, (tag, pages, title, desc, col) in enumerate(parts):
        y = 1.48 + i * 1.08
        add_card(s, 0.65, y, 1.85, 0.92, fill_color=col, border_color=None)
        add_textbox(s, 0.72, y + 0.12, 1.71, 0.36, tag, font_size=16, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
        add_textbox(s, 0.72, y + 0.50, 1.71, 0.30, pages, font_size=12, color=WHITE, align=PP_ALIGN.CENTER)

        add_card(s, 2.68, y, 10.00, 0.92, fill_color=WHITE, border_color=CARD_BORDER)
        add_textbox(s, 2.92, y + 0.10, 9.5, 0.34, title, font_size=15.5, bold=True, color=NAVY)
        add_textbox(s, 2.92, y + 0.48, 9.5, 0.36, desc, font_size=12.2, color=SLATE)
    add_notes(s, "【P2 大綱】整份報告分為五大部分，剛好對應我們 5 位成員的分工，每部分 5 頁，最後搭配 3 分鐘現場實機展示。")

    # =========================================================================
    # P3: 期中成果回顧與四大核心瓶頸
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 1 ｜ 專案回顧", "期中基準表現與錯誤根因診斷", 3)

    # 左側：期中基準數字卡
    add_card(s, 0.65, 1.48, 4.55, 5.32, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 0.88, 1.66, 4.1, 0.38, "📊 期中主力模型基準 (RF, 17 特徵)", font_size=15, bold=True, color=NAVY)
    add_styled_table(
        s, 0.88, 2.16, 4.08, 2.65,
        headers=["評估指標", "期中測試集結果"],
        rows=[
            ["Accuracy（準確率）", "88.73%"],
            ["Precision（精確率）", "89.85%"],
            ["Recall（召回率）", "87.33%"],
            ["F1-score", "88.57%"],
            ["ROC-AUC", "0.9492"],
            ["誤判 FP / 漏判 FN", "74 筆 / 95 筆（共 169 誤）"],
        ],
        col_widths=[2.15, 1.93],
        font_size=11.5
    )
    add_card(s, 0.88, 5.02, 4.08, 1.54, fill_color=RED_SOFT, border_color=RED)
    add_textbox(
        s, 1.04, 5.14, 3.76, 1.32,
        "⚠️ 實務部署衝擊：\n"
        "近 10% 的誤判率 (FPR = 9.87%) 代表使用者每開 10 個正常網站就有 1 個被誤封；12.7% 漏判率則使大量仿冒頁逃脫偵測！",
        font_size=11.8, color=NAVY, line_spacing=1.32
    )

    # 右側：四大根因卡片
    causes = [
        ("痛點 1：特徵過於粗略（僅 17 項）", "缺少路徑深度、資訊熵、免費託管與品牌偽裝偵測，導致 digilander.libero.it/facebookit/ 等短釣魚頁大量漏判 (FN)。", RED),
        ("痛點 2：缺乏信譽與白名單保護", "未區分 .gov/.edu 高信任後綴與知名正常網站，使 hawaii.gov、大學課程頁被當成釣魚誤報 (FP)。", AMBER),
        ("痛點 3：單一樹模型與未調校閾值", "僅靠單一 Random Forest 與預設 0.50 門檻，未善用已切分的 valid.csv 驗證集，模型上限受限。", BLUE),
        ("痛點 4：缺乏終端即時攔截能力", "期中僅能於 Streamlit 手動輸入網址查詢，無法在瀏覽器點擊惡意連結當下即時保護使用者。", TEAL),
    ]
    for i, (ct, cd, col) in enumerate(causes):
        y = 1.48 + i * 1.36
        add_card(s, 5.45, y, 7.23, 1.22, fill_color=WHITE, border_color=col, border_pt=1.3)
        add_textbox(s, 5.68, y + 0.12, 6.8, 0.34, ct, font_size=14.5, bold=True, color=col)
        add_textbox(s, 5.68, y + 0.50, 6.8, 0.62, cd, font_size=12.2, color=SLATE, line_spacing=1.28)
    add_notes(s, "【P3 期中瓶頸】回顧期中基準 88.73%，我們從 169 筆錯誤案例深入反推四大核心問題，這也正是我們期末五項優化工作的出發點。")

    # =========================================================================
    # P4: 五大期末目標 100% 達成對照
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 1 ｜ 目標追蹤", "呼應期中規劃：五大期末目標 100% 落地交付", 4)

    add_styled_table(
        s, 0.65, 1.48, 12.03, 5.25,
        headers=["編號", "期中簡報原訂「期末目標」", "期末實際工程交付成果", "核心對應檔案", "狀態"],
        rows=[
            ["1", "引進進階集成演算法", "導入 XGBoost、LightGBM、Extra Trees、HistGradientBoosting 與字元級 Char N-gram TF-IDF", "src/train_models.py\nmodels/*.pkl", "✅ 達成"],
            ["2", "實施模型集成與融合，降低誤判率", "實作 Soft Voting、Tabular Stacking、5-Fold OOF Hybrid Stacking、驗證集閾值校準與 URL+HTML 融合", "models/hybrid_fusion_model.joblib\nsrc/predict.py", "✅ 達成"],
            ["3", "針對誤判與漏判進行特徵優化，ex 白名單", "URL 特徵 17→56 項（資訊熵、品牌偽裝、免費空間）+ eTLD+1 防偽白名單與 28 個共用託管排除", "src/features.py\nsrc/whitelist.py", "✅ 達成"],
            ["4", "完整技術手冊與專案報告書", "撰寫完整架構/API 技術手冊、期末專案報告書、15/25 頁簡報與 6/6 自動化整合測試", "docs/TECHNICAL_MANUAL.md\nreports/FINAL_PROJECT_REPORT.md", "✅ 達成"],
            ["5", "開發輕量級瀏覽器外掛，展示即時攔截", "完成 Chrome/Edge Manifest V3 外掛 (Phishing Shield v2.0)、FastAPI 推論伺服器與離線攔截展示頁", "extension/*\napi/server.py", "✅ 達成"],
        ],
        col_widths=[0.65, 2.75, 4.78, 2.85, 1.00],
        font_size=11.0
    )
    add_notes(s, "【P4 目標對照】這張總表逐一核對期中最後一頁的五個期末目標，每一項都有可執行的程式碼、可量化的數據與獨立檔案交付。")

    # =========================================================================
    # P5: 資料集結構與品質深度剖析
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 1 ｜ 資料探索與品質盤點", "資料集切分結構與三項關鍵資料發現", 5)

    add_card(s, 0.65, 1.48, 6.45, 5.32, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 0.85, 1.62, 6.0, 0.34, "Train / Valid / Test 類別分布（總計 10,000 筆 1:1 平衡）", font_size=13.5, bold=True, color=NAVY)
    add_picture_fit(s, FIG_DIR / "label_distribution.png", 0.78, 2.02, 6.18, 4.62)

    add_card(s, 7.32, 1.48, 5.36, 5.32, fill_color=TEAL_SOFT, border_color=TEAL_BORDER)
    add_textbox(s, 7.55, 1.66, 4.9, 0.38, "🔎 深入資料稽核發現之三大關鍵現象", font_size=15.5, bold=True, color=TEAL_DARK)
    add_bullets(s, 7.55, 2.18, 4.9, 4.45, [
        ("發現 1：完全相同切分確保公平對照", "維持與期中一致的 Train (7,000) / Valid (1,500) / Test (1,500) 分層抽樣切分，讓所有消融實驗具 100% 蘋果比蘋果的可信度"),
        ("發現 2：原始網址皆無 http/https 前綴", "盤點 train.csv 發現 0 筆含 http:// 或 https://；因此期末實作去前綴正規化，徹底消除訓練與瀏覽器真實推論間的 Train-Serving Skew"),
        ("發現 3：少量非 ASCII 雜訊與共用雲端釣魚", "偵測到少量編碼毀損字串與 docs.google.com 釣魚表單 → 據此新增 non_ascii_ratio 特徵與共用託管排除清單"),
        ("發現 4：活化 Valid 驗證集", "期中閒置的 1,500 筆 valid.csv 成為期末決策閾值校準的獨立基準"),
    ], font_size=12, space_after=10)
    add_notes(s, "【P5 資料剖析】在做模型之前，我們先徹底盤點了資料集。我們刻意保留與期中完全一致的 test.csv 確保比較公平，同時揪出了無 scheme 前綴與雜訊字元兩大隱藏陷阱。")

    # =========================================================================
    # P6: 期末三層式多模態防禦架構
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 2 ｜ 系統架構設計", "三層式多模態防禦架構 (Three-Layer Defense)", 6)

    add_card(s, 0.65, 1.52, 2.75, 4.38, fill_color=GREEN_SOFT, border_color=GREEN, border_pt=1.5)
    add_textbox(s, 0.82, 1.68, 2.4, 0.34, "Layer 1 守門員", font_size=13, bold=True, color=GREEN)
    add_textbox(s, 0.82, 2.04, 2.4, 0.42, "防偽白名單驗證", font_size=17, bold=True, color=NAVY)
    add_bullets(s, 0.82, 2.58, 2.4, 3.1, [
        ("eTLD+1 精準比對", "112 筆內建可信網域 + 使用者自訂名單"),
        ("反偽裝防堵", "封鎖子網域偽裝、@ 符號與純 IP"),
        ("共用託管排除", "28 個雲端/免費平台強制送交 AI 審查"),
    ], font_size=12, space_after=10)

    arr1 = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(3.48), Inches(3.48), Inches(0.42), Inches(0.38))
    arr1.fill.solid(); arr1.fill.fore_color.rgb = TEAL; arr1.line.fill.background()

    add_card(s, 3.98, 1.52, 4.15, 4.38, fill_color=TEAL_SOFT, border_color=TEAL, border_pt=1.5)
    add_textbox(s, 4.18, 1.68, 3.75, 0.34, "Layer 2 核心 AI 引擎", font_size=13, bold=True, color=TEAL)
    add_textbox(s, 4.18, 2.04, 3.75, 0.42, "Hybrid Stacking Fusion", font_size=17, bold=True, color=NAVY)
    add_bullets(s, 4.18, 2.58, 3.75, 3.2, [
        ("56 項優化特徵", "結構、資訊熵、品牌偽裝、信譽訊號"),
        ("4 大樹集成基學習器", "XGBoost、LightGBM、RF、Extra Trees"),
        ("字元級 URL 模型", "Char 3~5 gram TF-IDF + LR"),
        ("5-Fold OOF 融合", "Meta-Learner 自動學習最佳權重"),
        ("驗證集閾值最佳化", "th = 0.635，三段式安全/可疑/攔截"),
    ], font_size=12, space_after=7)

    arr2 = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(8.21), Inches(3.48), Inches(0.42), Inches(0.38))
    arr2.fill.solid(); arr2.fill.fore_color.rgb = TEAL; arr2.line.fill.background()

    add_card(s, 8.71, 1.52, 3.97, 4.38, fill_color=BLUE_SOFT, border_color=BLUE, border_pt=1.5)
    add_textbox(s, 8.91, 1.68, 3.55, 0.34, "Layer 3 雙模態與終端落地", font_size=13, bold=True, color=BLUE)
    add_textbox(s, 8.91, 2.04, 3.55, 0.42, "URL + HTML 融合與攔截", font_size=17, bold=True, color=NAVY)
    add_bullets(s, 8.91, 2.58, 3.55, 3.2, [
        ("雙模態風險融合", "URL 65% + HTML RF 35% + 靜態高危規則"),
        ("FastAPI 本地推論", "127.0.0.1:8765，~90ms 毫秒級回應"),
        ("Chrome MV3 外掛", "頁面載入前攔截 + DOM 二次複檢"),
        ("Streamlit 儀表板", "即時檢測、白名單管理與消融實驗室"),
        ("本地隱私保護", "全程本機運算，絕不上傳瀏覽紀錄"),
    ], font_size=12, space_after=7)

    add_card(s, 0.65, 6.08, 12.03, 0.74, fill_color=NAVY, border_color=None)
    add_textbox(
        s, 0.85, 6.24, 11.63, 0.44,
        "🎯 縱深防禦核心哲學：白名單保底降低誤報 → 異質融合極大化偵測率 → HTML DOM 補足遭駭正常網站盲區！",
        font_size=13.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER
    )
    add_notes(s, "【P6 三層架構】這張架構圖是整個期末系統的骨幹，從左到右分為防偽白名單、混合堆疊 AI 引擎、與 URL+HTML 雙模態終端落地。")

    # =========================================================================
    # P7: 特徵工程總覽（17 -> 56 項）
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 2 ｜ 特徵工程優化總覽", "錯誤導向特徵設計：期中 17 項 → 期末 56 項", 7)

    feat_cards = [
        ("一、期中基礎特徵 (17 項)", "100% 向下相容對照組", WHITE, CARD_BORDER, NAVY, [
            ("基本長度與符號計數", "url_length, domain_length, subdomain_count, dot/dash/at/equal/question"),
            ("比例與 5 個關鍵字", "digit_ratio, special_char_ratio, has_ip, has_https, login/verify/secure 等"),
        ]),
        ("二、路徑與結構細粒度 (新增 19 項)", "降低深層正常路徑誤判 (FP)", TEAL_SOFT, TEAL_BORDER, TEAL_DARK, [
            ("網域與路徑分離量化", "path_length, path_depth, domain_to_url_ratio, path_to_url_ratio, dash_in_domain"),
            ("隱藏網域與編碼特徵", "dot_in_path_count, percent_count, tilde_count, digit_ratio_domain, non_ascii_ratio"),
        ]),
        ("三、資訊熵與混淆偵測 (新增 9 項)", "捕捉亂碼與 Hash 釣魚 (FN)", BLUE_SOFT, BLUE, BLUE, [
            ("三層 Shannon 資訊熵", "url_entropy, domain_entropy (抓 DGA 亂數子網域), path_entropy"),
            ("混淆與跳轉偽裝", "has_hex_token (≥12 碼雜湊), has_punycode (xn--), has_double_slash_redirect"),
        ]),
        ("四、品牌偽裝與信譽訊號 (新增 11 項)", "修復免費空間仿冒漏判 (FP+FN)", AMBER_SOFT, AMBER, AMBER, [
            ("跨網域品牌偽裝偵測", "brand_impersonation：50+ 全球與台灣品牌出現在子網域/路徑卻非主網域"),
            ("託管與信譽特徵", "has_free_host (38 免費空間), has_shortener, is_trusted_tld (.gov/.edu), is_whitelisted_domain"),
        ]),
    ]
    for (x, y), (ct, cs, bg, bd, tc, bl) in zip([(0.65, 1.48), (6.78, 1.48), (0.65, 3.74), (6.78, 3.74)], feat_cards):
        add_card(s, x, y, 5.90, 2.06, fill_color=bg, border_color=bd, border_pt=1.2)
        add_textbox(s, x + 0.20, y + 0.12, 5.5, 0.34, ct, font_size=15, bold=True, color=tc)
        add_textbox(s, x + 0.20, y + 0.45, 5.5, 0.26, cs, font_size=11.5, bold=True, color=MUTED)
        add_bullets(s, x + 0.20, y + 0.76, 5.5, 1.25, bl, font_size=11.8, space_after=6)

    add_card(s, 0.65, 5.96, 12.03, 0.90, fill_color=WHITE, border_color=TEAL, border_pt=1.5)
    add_textbox(
        s, 0.88, 6.06, 11.6, 0.72,
        "📈 特徵優化單步成效：在「完全相同 Random Forest 演算法」下，僅將 17 項擴充為 56 項特徵，\n"
        "測試集準確率即由 88.73% 躍升至 94.20%（+5.47%），FP 由 74 降至 38 筆、FN 由 95 降至 49 筆！",
        font_size=12.2, bold=True, color=TEAL_DARK, line_spacing=1.32
    )
    add_notes(s, "【P7 特徵總覽】四大類共 56 項特徵全部緊扣期中錯誤分析設計，單靠這一步特徵優化就讓 Random Forest 準確率大增 5.47%、誤判與漏判幾乎同時減半。")

    # =========================================================================
    # P8: 進階特徵深探（一）：結構比例、資訊熵與消除 Train-Serving Skew
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 2 ｜ 特徵深探（一）", "結構比例、Shannon 資訊熵與 Train-Serving Skew 修正", 8)

    # 左側：資訊熵與結構特徵實例
    add_card(s, 0.65, 1.48, 6.10, 5.32, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 0.88, 1.66, 5.65, 0.38, "📐 資訊熵與結構特徵如何區分混淆釣魚？", font_size=15.5, bold=True, color=NAVY)
    add_bullets(s, 0.88, 2.14, 5.65, 2.25, [
        ("Shannon Entropy 公式", "H(s) = − Σ p(c) log₂ p(c)；正常英文單字網域熵值約 2.6~3.4，隨機 DGA 或雜湊釣魚路徑常突破 4.3 以上"),
        ("網域 vs 路徑解耦", "區分「主網域含多個連字號 dash_in_domain」與「正常網站長文章路徑」，顯著減少新聞與學術網站誤判"),
        ("雜湊與編碼偵測", "has_hex_token 精準抓出 70ffb52d0791... 類型釣魚追蹤碼"),
    ], font_size=12, space_after=8)

    add_styled_table(
        s, 0.88, 4.42, 5.65, 2.15,
        headers=["特徵項目", "正常網站範例", "混淆釣魚範例"],
        rows=[
            ["url_entropy", "3.42 (低隨機性)", "4.68 (高亂碼混淆)"],
            ["dash_in_domain", "0 (乾淨主網域)", "3 (paypal-login-sec-check)"],
            ["dot_in_path_count", "0~1 (單純路徑)", "3+ (/www.paypal.com/a.php)"],
            ["has_hex_token", "0", "1 (32 碼隨機雜湊)"],
        ],
        col_widths=[1.75, 1.75, 2.15],
        font_size=10.5
    )

    # 右側：Train-Serving Skew 工程修正
    add_card(s, 6.98, 1.48, 5.70, 5.32, fill_color=TEAL_SOFT, border_color=TEAL, border_pt=1.5)
    add_textbox(s, 7.22, 1.66, 5.2, 0.38, "🛠️ 端對端測試抓出的關鍵陷阱與修正", font_size=15.5, bold=True, color=TEAL_DARK)
    add_textbox(
        s, 7.22, 2.14, 5.2, 0.72,
        "問題現象：訓練資料集網址皆無 https:// 前綴，若線上直接將瀏覽器網址送入模型，會多出 8 字元、2 個斜線與 1 個冒號，造成分數嚴重偏移！",
        font_size=12.2, color=NAVY, line_spacing=1.32
    )
    add_card(s, 7.22, 3.04, 5.22, 1.65, fill_color=WHITE, border_color=TEAL_BORDER)
    add_textbox(s, 7.40, 3.16, 4.86, 0.32, "✅ 修正後標準特徵正規化管線：", font_size=13, bold=True, color=TEAL_DARK)
    add_textbox(
        s, 7.40, 3.52, 4.86, 1.05,
        "Step 1：先從原始 URL 解析 has_https (0/1) 與 hostname\n"
        "Step 2：統一剝除 http:// 或 https:// 產生 canonical_url\n"
        "Step 3：以 canonical_url 計算全部結構特徵與 Char TF-IDF",
        font_size=11.8, color=SLATE, line_spacing=1.35
    )
    add_card(s, 7.22, 4.90, 5.22, 1.65, fill_color=GREEN_SOFT, border_color=GREEN)
    add_textbox(s, 7.40, 5.02, 4.86, 0.32, "📊 修正前後實測對比（https://www.bbc.com/news）", font_size=12.5, bold=True, color=GREEN)
    add_textbox(
        s, 7.40, 5.38, 4.86, 1.05,
        "• 修正前：含 https:// 導致 TF-IDF 陌生字元偏移\n"
        "• 修正後：與 www.bbc.com/news 產生 100% 相同特徵向量\n"
        "• 實測風險：0.57% 安全（零 Train-Serving Skew！）",
        font_size=11.8, color=NAVY, line_spacing=1.32
    )
    add_notes(s, "【P8 特徵深探一】這頁展現我們不只是跑模型，更透過端對端測試抓出並修復了實務上常見的 Train-Serving Skew 問題，讓瀏覽器真實網址與訓練資料完全對齊。")

    # =========================================================================
    # P9: 進階特徵深探（二）：品牌偽裝與免費託管偵測
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 2 ｜ 特徵深探（二）", "品牌偽裝 (Brand Impersonation) 與免費空間偵測", 9)

    # 上方演算法視覺流程
    add_card(s, 0.65, 1.48, 12.03, 1.50, fill_color=NAVY, border_color=None)
    add_textbox(s, 0.90, 1.62, 11.5, 0.34, "🎯 品牌偽裝偵測核心判斷邏輯 (src/features.py)", font_size=13.5, bold=True, color=TEAL_BORDER)
    add_textbox(
        s, 0.90, 2.02, 11.5, 0.80,
        "若 知名目標品牌（50+ 全球與台灣金融/電商/科技品牌） 出現在「子網域 / 路徑 / 查詢參數」，\n"
        "但 該網址之可註冊主網域 (eTLD+1) 並不包含該品牌  ⇒  立即觸發 brand_impersonation = 1 ！",
        font_size=14.5, bold=True, color=WHITE, line_spacing=1.35
    )

    # 左下：涵蓋清單
    add_card(s, 0.65, 3.20, 5.65, 3.60, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 0.88, 3.38, 5.2, 0.36, "📋 內建威脅情報字典（全球 + 在地化）", font_size=15, bold=True, color=TEAL_DARK)
    add_bullets(s, 0.88, 3.86, 5.2, 2.8, [
        ("全球高頻受害品牌 (40+)", "paypal, facebook, apple, icloud, google, microsoft, amazon, netflix, ebay, dhl, steam, binance..."),
        ("台灣在地化金融與電商", "shopee, cathay (國泰), ctbc (中信), esun (玉山), fubon (富邦), chunghwa (中華電信), line..."),
        ("免費／共用空間 (38 平台)", "libero.it, blogspot, 5gbfree, rel7, freewebs, github.io, netlify.app, pages.dev, docs.google.com..."),
        ("高風險 TLD 與短網址", ".tk/.ml/.ga/.cf/.gq/.xyz/.top/.zip 及 bit.ly / tinyurl / reurl.cc"),
    ], font_size=11.8, space_after=8)

    # 右下：真實案例拆解表
    add_card(s, 6.52, 3.20, 6.16, 3.60, fill_color=TEAL_SOFT, border_color=TEAL_BORDER)
    add_textbox(s, 6.74, 3.38, 5.7, 0.36, "⚡ 真實案例拆解：從期中漏判到 99.8% 精準攔截", font_size=14.8, bold=True, color=NAVY)
    add_styled_table(
        s, 6.74, 3.86, 5.72, 2.70,
        headers=["網址範例", "觸發特徵", "期末風險"],
        rows=[
            ["digilander.libero.it/facebookit/\n(期中漏判 FN 案例)", "brand_impersonation=1 (facebook)\nhas_free_host=1 (libero.it)", "🚨 99.81%"],
            ["postepay.it.online.usojqb.\nagrocampos.cl/online/", "brand_impersonation=1 (postepay)\nsubdomain_count=4, 高網域熵", "🚨 99.92%"],
            ["www.google.com.security-\nupdate-portal.xyz/signin", "brand_impersonation=1 (google)\nis_suspicious_tld=1 (.xyz)", "🚨 99.68%"],
        ],
        col_widths=[2.45, 2.27, 1.00],
        font_size=10.3
    )
    add_notes(s, "【P9 品牌偽裝】這組特徵特別針對台灣與全球常見釣魚手法設計。像期中漏判的 digilander.libero.it/facebookit/，因為同時觸發了「免費空間」與「路徑出現 facebook 品牌但主網域是 libero.it」，期末瞬間提升到 99.81% 精準攔截。")

    # =========================================================================
    # P10: Layer 1 防偽白名單守門機制
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 2 ｜ Layer 1 防偽白名單", "防偽白名單設計：杜絕子網域偽裝與共用託管濫用", 10)

    add_card(s, 0.65, 1.48, 5.15, 5.32, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 0.88, 1.66, 4.7, 0.38, "🛡️ 為什麼不能只寫 \"google.com\" in url？", font_size=15, bold=True, color=TEAL_DARK)
    add_textbox(s, 0.88, 2.08, 4.7, 0.45, "簡單字串比對會被 paypal.com.evil.tk 輕鬆繞過！\n因此 src/whitelist.py 實作四道嚴格防偽驗證：", font_size=12.2, color=SLATE)
    add_bullets(s, 0.88, 2.66, 4.7, 3.95, [
        ("1. eTLD+1 可註冊網域解析", "支援 .com.tw / .edu.tw / .gov.tw / .co.uk 等雙層後綴，內建 112 筆全球與台灣大專／金融可信網域"),
        ("2. 強制阻擋 '@' 跳轉混淆", "凡網址含 @ 憑證偽裝語法一律拒放"),
        ("3. 排除純 IP 位址", "IPv4 位址不適用網域白名單保護"),
        ("4. 共用託管排除清單 (28 平台)", "排除 docs.google.com、sites.google.com、github.io、netlify.app 等，防堵借殼上市"),
        ("5. 動態自訂管理", "持久化於 whitelist_domains.json，支援 Streamlit 與 Chrome 外掛即時同步"),
    ], font_size=11.8, space_after=8)

    add_textbox(s, 6.05, 1.48, 6.6, 0.38, "🧪 防偽白名單實測結果（自動化驗證 8/8 通過）", font_size=15, bold=True, color=NAVY)
    add_styled_table(
        s, 6.05, 1.98, 6.63, 4.80,
        headers=["測試網址案例", "白名單判定", "處理行為與防偽說明"],
        rows=[
            ["https://www.ncnu.edu.tw/", "✅ 通過", "命中內建可信網域 (ncnu.edu.tw)，直接放行"],
            ["https://mail.google.com/", "✅ 通過", "合法子網域匹配 (google.com)，直接放行"],
            ["http://paypal.com.evil-login.tk/", "❌ 拒絕", "可註冊網域為 evil-login.tk，阻擋子網域偽裝"],
            ["http://evil.com/https://google.com", "❌ 拒絕", "主機為 evil.com，成功阻擋路徑文字偽裝"],
            ["https://google.com@evil.com/login", "❌ 拒絕", "偵測到 '@' 混淆陷阱，觸發防偽拒放"],
            ["https://docs.google.com/forms/...", "⚠️ 排除", "屬共用雲端表單平台，轉交 AI 模型審查"],
            ["http://192.168.1.1/login", "❌ 拒絕", "純 IP 主機不適用網域白名單"],
        ],
        col_widths=[2.78, 1.02, 2.83],
        font_size=10.8
    )
    add_notes(s, "【P10 防偽白名單】這頁展示我們的白名單不是單純的字串比對，而是具備完整防偽機制的資安守門員，包含對台灣大學與銀行網域的支援，以及 28 個共用託管平台的例外排除。")

    # =========================================================================
    # P11: 進階集成演算法原理與選型比較
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 3 ｜ 演算法選型", "引進三大模型家族：Bagging、Boosting 與字元級 NLP", 11)

    fams = [
        ("家族一：Bagging 隨機森林系列", "Random Forest & Extra Trees", TEAL_SOFT, TEAL, [
            ("核心原理", "透過多棵平行獨立決策樹多數決／平均機率，有效降低變異數 (Variance)"),
            ("Extra Trees 強化", "引入極端隨機切分門檻，在 56 維混合連續/離散特徵上抗過擬合更佳（94.67%）"),
            ("適用角色", "穩定、高強健性之結構化基準學習器"),
        ]),
        ("家族二：Gradient Boosting 系列", "XGBoost / LightGBM / HistGB", BLUE_SOFT, BLUE, [
            ("核心原理", "採序列化殘差學習（每棵樹專注修正前一棵樹的錯誤樣本），有效降低偏差 (Bias)"),
            ("正則化與葉子生長", "XGBoost 具 L2 正則防過擬合；LightGBM 採 Leaf-wise 生長訓練極快（<1 秒）"),
            ("適用角色", "捕捉複雜非線性特徵交互（ROC-AUC 達 0.9847）"),
        ]),
        ("家族三：字元級文字表示模型", "Char N-gram TF-IDF + LR", PURPLE_SOFT, PURPLE, [
            ("核心原理", "以 3~5 字元滑動視窗切分網址（35,000 維子線性 TF-IDF），不需手工規則即可學習字根模式"),
            ("獨特優勢", "自動捕捉 webscr、.php?、paypal、libero 等細微拼字與路徑子串"),
            ("驚豔表現", "單模即達 95.73% 準確率與 0.9931 ROC-AUC！"),
        ]),
    ]
    for i, (ft, fs, bg, bd, bl) in enumerate(fams):
        x = 0.65 + i * 4.10
        add_card(s, x, 1.48, 3.84, 4.42, fill_color=bg, border_color=bd, border_pt=1.5)
        add_textbox(s, x + 0.18, 1.66, 3.48, 0.36, ft, font_size=14.5, bold=True, color=bd)
        add_textbox(s, x + 0.18, 2.04, 3.48, 0.30, fs, font_size=12, bold=True, color=NAVY)
        add_bullets(s, x + 0.18, 2.48, 3.48, 3.25, bl, font_size=11.8, space_after=10)

    add_card(s, 0.65, 6.08, 12.03, 0.74, fill_color=NAVY, border_color=None)
    add_textbox(
        s, 0.80, 6.26, 11.73, 0.40,
        "💡 選型洞察：Bagging 降變異 + Boosting 降偏差 + Char N-gram 補字元細節 ⇒ 高異質多樣性，是 Stacking 成功的關鍵前提！",
        font_size=12.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER
    )
    add_notes(s, "【P11 演算法選型】集成學習要成功，關鍵在於基學習器的「多樣性 (Diversity)」。我們刻意涵蓋 Bagging、Gradient Boosting 與字元級 NLP 三大異質模型家族，為後續 Stacking 融合創造互補效應。")

    # =========================================================================
    # P12: 全體 11 種 URL 模型效能總比較
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 3 ｜ 模型效能總覽", "全體 11 種 URL 模型測試集效能比較（Test Set, n=1,500）", 12)

    add_card(s, 0.65, 1.48, 7.35, 5.32, fill_color=WHITE, border_color=CARD_BORDER)
    add_picture_fit(s, FIG_DIR / "model_comparison.png", 0.76, 1.56, 7.12, 5.16)

    add_styled_table(
        s, 8.20, 1.48, 4.48, 5.32,
        headers=["模型名稱", "Acc", "F1", "AUC", "FPR"],
        rows=[
            ["Decision Tree", "90.2%", "90.2%", ".909", "9.7%"],
            ["Logistic Reg.", "90.7%", "90.5%", ".968", "7.1%"],
            ["Random Forest", "94.2%", "94.2%", ".980", "5.1%"],
            ["XGBoost", "94.2%", "94.2%", ".984", "5.5%"],
            ["Soft Voting", "94.2%", "94.2%", ".983", "5.6%"],
            ["LightGBM", "94.3%", "94.3%", ".983", "5.3%"],
            ["Extra Trees", "94.7%", "94.7%", ".982", "4.9%"],
            ["Tabular Stacking", "94.7%", "94.7%", ".984", "5.1%"],
            ["HistGradientBoost", "94.9%", "94.9%", ".985", "5.1%"],
            ["Char TF-IDF + LR", "95.7%", "95.7%", ".993", "4.1%"],
            ["🏆 Hybrid Fusion", "96.8%", "96.8%", ".995", "2.4%"],
        ],
        col_widths=[1.84, 0.66, 0.66, 0.66, 0.66],
        font_size=10.2,
        highlight_last=True
    )
    add_notes(s, "【P12 模型比較】左圖與右表呈現我們期末訓練的 11 種完整模型比較。單靠結構化特徵最高達 94.9%，Char TF-IDF 達 95.7%，而最終異質 Hybrid Fusion 一舉將 AUC 推到 0.995、FPR 壓到 2.4%。")

    # =========================================================================
    # P13: 5-Fold OOF Hybrid Stacking Fusion 架構詳解
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 3 ｜ 混合堆疊融合架構", "5-Fold OOF Hybrid Stacking：杜絕資料洩漏之異質融合", 13)

    # 上方流程圖（原生編輯形狀）
    boxes = [
        ("Level 0：雙視角輸入", "56 項工程特徵\n＋ 原始 URL 字串", WHITE, CARD_BORDER),
        ("Level 1：5 大異質基學習器", "XGBoost / LightGBM / RF\nExtra Trees / Char TF-IDF", TEAL_SOFT, TEAL),
        ("5-Fold Stratified OOF", "每折只用未見過之樣本\n產生無洩漏機率特徵", BLUE_SOFT, BLUE),
        ("Level 2：Meta-Learner", "正規化 LogisticRegression\n輸出融合釣魚風險機率", NAVY, NAVY),
    ]
    for i, (bt, bd, bg, bdr) in enumerate(boxes):
        x = 0.65 + i * 3.12
        add_card(s, x, 1.48, 2.72, 1.42, fill_color=bg, border_color=bdr, border_pt=1.5)
        tc = WHITE if bg == NAVY else NAVY
        dc = TEAL_BORDER if bg == NAVY else SLATE
        add_textbox(s, x + 0.10, 1.60, 2.52, 0.36, bt, font_size=13, bold=True, color=tc, align=PP_ALIGN.CENTER)
        add_textbox(s, x + 0.10, 2.02, 2.52, 0.78, bd, font_size=11.3, color=dc, align=PP_ALIGN.CENTER)
        if i < 3:
            a = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + 2.78), Inches(2.04), Inches(0.28), Inches(0.28))
            a.fill.solid(); a.fill.fore_color.rgb = TEAL; a.line.fill.background()

    # 左下：Meta-Learner 學出之權重表
    add_card(s, 0.65, 3.16, 6.20, 3.64, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 0.88, 3.32, 5.75, 0.36, "⚖️ Meta-Learner 自動學習之基模型權重係數", font_size=15, bold=True, color=TEAL_DARK)
    add_styled_table(
        s, 0.88, 3.78, 5.75, 2.80,
        headers=["基學習器", "輸入特徵視角", "學習權重", "角色定位"],
        rows=[
            ["Char N-gram TF-IDF", "原始網址字元序列", "+7.1097", "核心字根訊號主力"],
            ["LightGBM", "56 項工程特徵", "+1.5846", "Boosting 結構主力"],
            ["Extra Trees", "56 項工程特徵", "+1.3968", "隨機分裂抗噪補償"],
            ["Random Forest", "56 項工程特徵", "+1.0898", "穩健基準表決"],
            ["XGBoost", "56 項工程特徵", "+0.7292", "精細邊界修正"],
        ],
        col_widths=[1.85, 1.45, 0.95, 1.50],
        font_size=10.5
    )

    # 右下：為何融合達成 1+1>2
    add_card(s, 7.08, 3.16, 5.60, 3.64, fill_color=TEAL_SOFT, border_color=TEAL_BORDER)
    add_textbox(s, 7.30, 3.34, 5.15, 0.36, "✨ 為什麼達成 1 + 1 > 2 的融合效應？", font_size=15, bold=True, color=NAVY)
    add_bullets(s, 7.30, 3.82, 5.15, 2.8, [
        ("五項權重全為正值", "證實沒有任何單一模型被冗餘淘汰，結構特徵與字元特徵各自提供不可取代的訊號"),
        ("突破所有單模型天花板", "純樹集成最高 94.87%、純 TF-IDF 最高 95.73% → 融合後一舉躍升至 97.13%（th=0.50）"),
        ("封裝單檔便於部署", "完整 5 模型 + Meta-Learner 打包為 hybrid_fusion_model.joblib，單次推論僅約 90 ms"),
    ], font_size=12, space_after=10)
    add_notes(s, "【P13 Stacking 架構】我們特別強調 5-Fold Out-Of-Fold 的嚴謹性：Meta-Learner 絕對不會看到基學習器在訓練集上背下來的分數，完全杜絕過擬合與資料洩漏。")

    # =========================================================================
    # P14: 驗證集閾值最佳化與三段式風險分級
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 3 ｜ 降低誤判率關鍵策略", "驗證集決策閾值校準與三段式風險分級", 14)

    add_card(s, 0.65, 1.48, 7.15, 5.32, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 0.85, 1.62, 6.75, 0.34, "獨立驗證集 (valid.csv, n=1,500) 閾值掃描曲線：0.30 ~ 0.75", font_size=13.5, bold=True, color=NAVY)
    add_picture_fit(s, FIG_DIR / "threshold_optimization.png", 0.78, 2.00, 6.90, 4.66)

    add_card(s, 8.02, 1.48, 4.66, 2.18, fill_color=NAVY, border_color=None)
    add_textbox(s, 8.24, 1.64, 4.22, 0.32, "🎯 誤判敏感最佳化目標函數", font_size=14, bold=True, color=TEAL_BORDER)
    add_textbox(s, 8.24, 2.02, 4.22, 0.42, "Objective(τ) = F1(τ) − 0.25 × FPR(τ)", font_size=15, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
    add_textbox(
        s, 8.24, 2.52, 4.22, 0.98,
        "求得最佳高風險門檻 τ = 0.635：\n測試集 Precision 升至 97.56%，\nFPR 由 2.93% 再降至 2.40%（僅 18 筆誤報）！",
        font_size=12, color=TEAL_SOFT, line_spacing=1.3
    )

    add_card(s, 8.02, 3.84, 4.66, 2.96, fill_color=WHITE, border_color=TEAL_BORDER, border_pt=1.5)
    add_textbox(s, 8.24, 4.00, 4.22, 0.36, "🚦 三段式風險決策（避免非黑即白）", font_size=14.5, bold=True, color=TEAL_DARK)
    tiers = [
        ("✅ < 45.5% 安全網站", "綠勾放行，零打擾正常瀏覽", GREEN_SOFT, GREEN),
        ("⚠️ 45.5% ~ 63.5% 可疑提醒", "頁頂顯示黃色警告條，提醒勿輸帳密", AMBER_SOFT, AMBER),
        ("🚨 ≥ 63.5% 高風險釣魚", "立即中止連線並跳轉紅色攔截保護頁", RED_SOFT, RED),
    ]
    for idx, (tt, td, bg, col) in enumerate(tiers):
        y = 4.46 + idx * 0.74
        add_card(s, 8.22, y, 4.26, 0.64, fill_color=bg, border_color=col)
        add_textbox(s, 8.36, y + 0.05, 3.98, 0.26, tt, font_size=12, bold=True, color=col)
        add_textbox(s, 8.36, y + 0.32, 3.98, 0.26, td, font_size=10.8, color=NAVY)
    add_notes(s, "【P14 閾值校準】調高攔截門檻雖然大幅降低了誤報，但對於 45.5%~63.5% 的灰色地帶網址（例如期中漏判案例 tscluna.sk 的 52.8%），我們設計了黃色警告條來提醒使用者，兼顧安全性與使用體驗。")

    # =========================================================================
    # P15: 7 階段消融實驗進程 (Ablation Study)
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 3 ｜ 消融實驗驗證", "7 階段消融實驗：量化每項優化之真實貢獻", 15)

    add_card(s, 0.65, 1.44, 12.03, 3.88, fill_color=WHITE, border_color=CARD_BORDER)
    add_picture_fit(s, FIG_DIR / "ablation_progression.png", 0.85, 1.52, 11.63, 3.72)

    milestones = [
        ("階段 1 → 2：特徵優化", "+5.47% Acc", "RF 88.73% → 94.20%\n誤判與漏判同步近乎減半", TEAL),
        ("階段 2 → 5：進階集成", "+0.47% Acc", "Boosting + Tabular Stacking\n穩定推升至 94.67% / AUC .984", BLUE),
        ("階段 5 → 6：異質融合", "+2.46% Acc", "融合 Char TF-IDF 達 97.13%\nROC-AUC 突破 0.9950！", GREEN),
        ("階段 6 → 7：閾值+白名單", "FPR 2.40%", "Precision 升至 97.56%\n誤判率總降幅達 -75.68%！", RED),
    ]
    for i, (mt, mb, md, col) in enumerate(milestones):
        x = 0.65 + i * 3.06
        add_card(s, x, 5.46, 2.86, 1.40, fill_color=WHITE, border_color=col, border_pt=1.3)
        add_textbox(s, x + 0.14, 5.54, 2.58, 0.28, mt, font_size=11.5, bold=True, color=SLATE)
        add_textbox(s, x + 0.14, 5.82, 2.58, 0.38, mb, font_size=19, bold=True, color=col)
        add_textbox(s, x + 0.14, 6.24, 2.58, 0.56, md, font_size=10.8, color=NAVY, line_spacing=1.2)
    add_notes(s, "【P15 消融實驗】這張圖清楚證明每一步改進都不是憑空猜測：特徵優化帶來最大單步跳升，異質融合突破 97%，最後閾值校準再將誤報壓到 2.40%。")

    # =========================================================================
    # P16: 期中 vs 期末混淆矩陣深度對照（大圖專頁）
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 4 ｜ 深度效能評估", "期中 vs 期末混淆矩陣深度對照（Test Set, n=1,500）", 16)

    add_card(s, 0.65, 1.48, 8.20, 5.32, fill_color=WHITE, border_color=CARD_BORDER)
    add_picture_fit(s, FIG_DIR / "confusion_matrix_comparison.png", 0.80, 1.62, 7.90, 5.04)

    add_card(s, 9.08, 1.48, 3.60, 5.32, fill_color=TEAL_SOFT, border_color=TEAL_BORDER)
    add_textbox(s, 9.28, 1.66, 3.20, 0.38, "📉 錯誤數巨幅改善", font_size=16, bold=True, color=TEAL_DARK)

    for idx, (lbl, val, sub, col) in enumerate([
        ("誤判 (False Positive)", "74 → 18", "減少 56 筆（降幅 -75.7%）", GREEN),
        ("漏判 (False Negative)", "95 → 30", "減少 65 筆（降幅 -68.4%）", BLUE),
        ("總錯誤數 (Total Errors)", "169 → 48", "減少 121 筆（降幅 -71.6%）", TEAL),
        ("正確攔截 (True Positive)", "655 → 720", "測試集 750 筆釣魚攔截 96%", NAVY),
    ]):
        y = 2.18 + idx * 1.12
        add_card(s, 9.26, y, 3.24, 0.98, fill_color=WHITE, border_color=TEAL_BORDER)
        add_textbox(s, 9.40, y + 0.06, 2.96, 0.24, lbl, font_size=11, bold=True, color=SLATE)
        add_textbox(s, 9.40, y + 0.30, 2.96, 0.36, val, font_size=18, bold=True, color=col)
        add_textbox(s, 9.40, y + 0.66, 2.96, 0.26, sub, font_size=10.5, color=MUTED)
    add_notes(s, "【P16 混淆矩陣】把混淆矩陣獨立放大檢視：左下角的漏判從 95 驟降到 30，右上角的誤判從 74 驟降到 18，對角線正確預測總計達 1,452 / 1,500 筆。")

    # =========================================================================
    # P17: ROC 與 Precision-Recall 曲線評估（大圖專頁）
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 4 ｜ 排序與區分能力", "ROC 曲線與 Precision-Recall 曲線跨模型比較", 17)

    add_card(s, 0.65, 1.48, 12.03, 4.18, fill_color=WHITE, border_color=CARD_BORDER)
    add_picture_fit(s, FIG_DIR / "roc_pr_curves.png", 0.85, 1.56, 11.63, 4.02)

    insights = [
        ("🏆 ROC-AUC = 0.9950（逼近完美 1.0）", "紅線（Final Hybrid Fusion）在全區間顯著壓制虛線期中基準 (0.9492) 與所有單一樹模型", TEAL),
        ("⚡ 極低誤報區間表現尤佳", "在 FPR < 2% 的嚴苛實務條件下，仍能維持超過 95% 的真陽性率 (Recall)", BLUE),
        ("🎯 PR 曲線 AP = 0.9952", "即使在 95% 高召回區間，精確率 (Precision) 依然穩守 97% 以上，無陡降懸崖", GREEN),
    ]
    for i, (it, idesc, col) in enumerate(insights):
        x = 0.65 + i * 4.10
        add_card(s, x, 5.82, 3.84, 1.04, fill_color=WHITE, border_color=col, border_pt=1.3)
        add_textbox(s, x + 0.14, 5.90, 3.56, 0.28, it, font_size=12, bold=True, color=col)
        add_textbox(s, x + 0.14, 6.22, 3.56, 0.56, idesc, font_size=10.8, color=SLATE, line_spacing=1.22)
    add_notes(s, "【P17 ROC/PR 曲線】資安分類器不能只看單一閾值的 Accuracy，ROC 與 PR 曲線能驗證模型在不同嚴格程度下的排序能力。我們的最終融合模型 AUC 達 0.9950、AP 達 0.9952，遠勝所有單模。")

    # =========================================================================
    # P18: 特徵重要度與模型可解釋性
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 4 ｜ 可解釋性分析", "Top 15 特徵重要度與中文即時風險解釋器", 18)

    add_card(s, 0.65, 1.48, 6.65, 5.32, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 0.85, 1.58, 6.25, 0.32, "XGBoost + RF 平均特徵重要度（綠色＝期末新增特徵）", font_size=13, bold=True, color=TEAL_DARK)
    add_picture_fit(s, FIG_DIR / "feature_importance_rf.png", 0.78, 1.94, 6.40, 4.76)

    add_card(s, 7.52, 1.48, 5.16, 2.42, fill_color=TEAL_SOFT, border_color=TEAL_BORDER)
    add_textbox(s, 7.74, 1.64, 4.72, 0.34, "🔍 重要度排名印證設計方向", font_size=14.5, bold=True, color=NAVY)
    add_bullets(s, 7.74, 2.04, 4.72, 1.75, [
        ("前 15 名有 12 項是期末新特徵", "suspicious_keyword_count、has_www、brand_impersonation 強勢霸榜前 3 名"),
        ("熵值與結構比例貢獻顯著", "domain_to_url_ratio、path_depth、url/path_entropy 均擠入前 15"),
    ], font_size=11.8, space_after=8)

    add_card(s, 7.52, 4.08, 5.16, 2.72, fill_color=NAVY, border_color=None)
    add_textbox(s, 7.74, 4.22, 4.72, 0.34, "💬 即時中文風險解釋輸出範例（拒當黑盒子）", font_size=13.5, bold=True, color=TEAL_BORDER)
    add_textbox(
        s, 7.74, 4.62, 4.72, 2.05,
        "網址：http://paypal-login-security-verify.account-check.tk/...\n"
        "• 🚨 偵測到「品牌偽裝」行為：知名品牌出現於子網域，主網域不符\n"
        "• ⚠️ 使用高濫用風險頂級網域 (.tk)\n"
        "• ⚠️ 網址包含 4 個敏感帳號／驗證關鍵字\n"
        "• ⚠️ 主網域包含多個連字號 '-'，常見於仿冒網域",
        font_size=11.2, color=WHITE, line_spacing=1.35
    )
    add_notes(s, "【P18 特徵重要度】為了讓使用者信任攔截畫面而非覺得系統亂封網站，我們將高重要度特徵轉譯為中文自然語言理由，直接顯示在 Streamlit 與 Chrome 攔截頁上。")

    # =========================================================================
    # P19: 期中錯誤修復案例與困難樣本剖析
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 4 ｜ 錯誤分析與案例追蹤", "期中誤判／漏判經典案例修復與剩餘盲區診斷", 19)

    add_textbox(s, 0.65, 1.44, 12.0, 0.34, "🎯 期中錯誤案例修復實證對照表（取自 outputs/tables/fixed_error_cases.csv）", font_size=14.5, bold=True, color=NAVY)
    add_styled_table(
        s, 0.65, 1.84, 12.03, 3.28,
        headers=["測試集實際網址 (test.csv)", "真實標籤", "期中預測", "期末預測 (風險)", "修復類型與關鍵主因"],
        rows=[
            ["digilander.libero.it/facebookit/", "Phishing", "Legitimate (漏判)", "✅ Phishing (99.81%)", "修復 FN：免費空間 + 路徑品牌偽裝 (facebook)"],
            ["intranet.mytvonline.co.uk/inform.htm", "Phishing", "Legitimate (漏判)", "✅ Phishing (86.59%)", "修復 FN：子網域結構 + Char N-gram 融合"],
            ["erzurumsarkinsaat.com.tr/.../cliente.php", "Phishing", "Legitimate (漏判)", "✅ Phishing (99.77%)", "修復 FN：動態腳本副檔名 + 路徑特徵"],
            ["hawaii.gov/hdoa/adp", "Legitimate", "Phishing (誤判)", "✅ Legitimate (4.15%)", "修復 FP：.gov 高信任後綴與乾淨結構"],
            ["discountleddisplays.com/site/", "Legitimate", "Phishing (誤判)", "✅ Legitimate (35.22%)", "修復 FP：結構比例正常、無偽裝特徵"],
            ["classes.uleth.ca/200303/mgt3862a/", "Legitimate", "Phishing (誤判)", "✅ Legitimate (56.67%)", "修復 FP：低於最佳化高風險閾值 63.5%"],
        ],
        col_widths=[3.65, 1.15, 1.75, 1.95, 3.53],
        font_size=10.6
    )

    add_card(s, 0.65, 5.28, 12.03, 1.54, fill_color=AMBER_SOFT, border_color=AMBER, border_pt=1.3)
    add_textbox(s, 0.88, 5.38, 11.6, 0.32, "🔬 剩餘 30 筆漏判 (FN) 根因剖析與解法", font_size=14, bold=True, color=AMBER)
    add_textbox(
        s, 0.88, 5.74, 11.6, 0.98,
        "1. 遭駭客入侵之正常網站 (Compromised Sites)：如 www.netofficials.com/language/services.php，網域本身完全合法且無異常字元。\n"
        "2. 邊界案例保護：如期中案例 www.tscluna.sk/online/telenor.htm 風險已升至 52.84%，進入三段式「黃色可疑警告區」，提醒使用者切勿輸入密碼。\n"
        "👉 結論：純 URL 靜態分析有其物理天花板，必須結合下一頁的 Layer 3「URL + HTML DOM 雙模態融合」才能徹底補齊防線！",
        font_size=11.5, color=NAVY, line_spacing=1.30
    )
    add_notes(s, "【P19 錯誤分析】我們不藏拙，完整展示成功修復的 136 筆案例代表，也客觀分析剩下的 30 筆漏判主要是「合法網站遭入侵」，完美引出下一頁的 HTML 雙模態融合。")

    # =========================================================================
    # P20: Layer 3 URL + HTML 雙模態融合與 HTML 消融成果
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 4 ｜ 多模態融合", "Layer 3：URL + HTML 雙模態融合與 HTML 模型升級", 20)

    add_card(s, 0.65, 1.48, 12.03, 1.24, fill_color=NAVY, border_color=None)
    add_textbox(s, 0.90, 1.62, 11.5, 0.32, "Layer 3 雙模態綜合風險融合公式 (src/predict.py)", font_size=13, bold=True, color=TEAL_BORDER)
    add_textbox(
        s, 0.80, 2.04, 11.73, 0.48,
        "Score_fused = min( 100 ,  0.65 × Score_URL_Stacking + 0.35 × Score_HTML_RF + Penalty_Static_Rules )",
        font_size=15.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER
    )

    add_card(s, 0.65, 2.94, 5.65, 3.86, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 0.88, 3.12, 5.2, 0.36, "🧩 HTML 模型消融與靜態高危規則", font_size=15, bold=True, color=TEAL_DARK)
    add_bullets(s, 0.88, 3.58, 5.2, 3.08, [
        ("UCI #967 消融驗證", "6 特徵模型 Accuracy 96.34% / F1 95.71% 遠勝 5 特徵無圖片版 (86.63%)"),
        ("版本相容性重建", "重新以 scikit-learn 1.10 訓練並序列化 .joblib，消除版本不相容錯誤"),
        ("跨網域密碼表單 (+25 分)", "即使主網域命中白名單，帳密送往他站仍強制攔截"),
        ("隱藏式 iframe (+12) / Meta Refresh (+10)", "即時補強靜態頁面異常行為偵測"),
    ], font_size=12, space_after=8)

    add_card(s, 6.52, 2.94, 6.16, 3.86, fill_color=TEAL_SOFT, border_color=TEAL_BORDER)
    add_textbox(s, 6.74, 3.12, 5.7, 0.36, "✅ 離線 HTML Demo 雙模態端對端實測", font_size=15, bold=True, color=NAVY)
    add_styled_table(
        s, 6.74, 3.62, 5.72, 2.08,
        headers=["測試案例", "HTML RF", "靜態加權", "最終融合判定"],
        rows=[
            ["01_normal_demo.html\n(一般課程搜尋頁)", "0.66%", "+0", "✅ 安全 (0.57%)"],
            ["03_phishing_warnings_demo.html\n(隱藏 iframe + 跨網域密碼)", "99.56%", "+47.0", "🚨 釣魚 (100.0%)"],
        ],
        col_widths=[2.50, 0.90, 0.86, 1.46],
        font_size=10.6
    )
    add_textbox(
        s, 6.74, 5.92, 5.72, 0.70,
        "💡 瀏覽器外掛 content.js 採用與後端完全一致的 DOM 特徵定義，使用者瀏覽網頁時會自動回傳 6 項 DOM 特徵執行二次複檢！",
        font_size=11.8, bold=True, color=TEAL_DARK, line_spacing=1.28
    )
    add_notes(s, "【P20 雙模態融合】這頁將期中的 HTML 研究線與期末的 URL 融合模型正式合體，解決遭駭網站問題，並確認在 scikit-learn 1.10 環境下零警告穩定運行。")

    # =========================================================================
    # P21: FastAPI 本地即時推論引擎設計
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 5 ｜ 後端推論服務", "FastAPI 本地即時推論引擎架構 (api/server.py)", 21)

    add_textbox(s, 0.65, 1.46, 12.0, 0.34, "🔌 RESTful API 端點規格（本地監聽 http://127.0.0.1:8765，附互動式 /docs 文件）", font_size=14.5, bold=True, color=NAVY)
    add_styled_table(
        s, 0.65, 1.88, 12.03, 2.75,
        headers=["HTTP Method", "Endpoint 路徑", "功能說明", "典型回應內容"],
        rows=[
            ["GET", "/health", "健康檢查與模型資訊查詢", "status=ok, model_name, optimal_threshold, whitelist_count"],
            ["POST", "/api/analyze", "執行三層融合即時偵測（URL / URL+HTML）", "verdict, risk_score, model_breakdown, reasons, latency_ms"],
            ["GET / POST / DELETE", "/api/whitelist", "查詢、新增與移除使用者自訂白名單", "即時持久化至 data/whitelist_domains.json 並同步外掛"],
            ["GET", "/api/stats", "查詢當次掃描統計與最近 50 筆偵測紀錄", "total_scanned, phishing_blocked, suspicious_warned, logs"],
        ],
        col_widths=[1.85, 2.00, 3.68, 4.50],
        font_size=10.8
    )

    # 下方 3 張工程亮點卡
    api_feats = [
        ("⚡ 啟動預熱 + 記憶體快取", "伺服器啟動時預載 Hybrid Stacking 與 HTML 模型至記憶體，避免每次重複讀碟，單次推論延遲僅 ~90 ms", TEAL),
        ("🔒 100% 本地端隱私架構", "僅綁定 127.0.0.1 本機迴路介面，不將使用者瀏覽網址上傳任何雲端伺服器，徹底消除隱私外洩疑慮", BLUE),
        ("🔄 跨前端狀態共享", "Chrome 外掛與 Streamlit 儀表板共用同一份 whitelist_domains.json，任一端點新增白名單即刻全域生效", GREEN),
    ]
    for i, (at, ad, col) in enumerate(api_feats):
        x = 0.65 + i * 4.10
        add_card(s, x, 4.88, 3.84, 1.92, fill_color=WHITE, border_color=col, border_pt=1.4)
        add_textbox(s, x + 0.18, 5.04, 3.48, 0.34, at, font_size=13.8, bold=True, color=col)
        add_textbox(s, x + 0.18, 5.46, 3.48, 1.22, ad, font_size=11.8, color=SLATE, line_spacing=1.32)
    add_notes(s, "【P21 FastAPI 引擎】瀏覽器外掛無法直接跑 Python 版的 XGBoost 和 LightGBM，因此我們設計了輕量級本地 FastAPI 推論伺服器作為橋樑，兼顧毫秒級速度與本地隱私保護。")

    # =========================================================================
    # P22: Phishing Shield v2.0 瀏覽器外掛架構 (Chrome / Edge MV3)
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 5 ｜ 期末目標五：即時攔截外掛", "Phishing Shield v2.0：Chrome / Edge Manifest V3 架構", 22)

    steps = [
        ("1. 使用者點擊連結", "webNavigation\nonBeforeNavigate", WHITE, CARD_BORDER),
        ("2. 本地 ML 推論", "FastAPI :8765\nHybrid Fusion (~90ms)", TEAL_SOFT, TEAL),
        ("3. 離線自動降級", "後端未啟動時自動\n切換 JS 規則引擎", AMBER_SOFT, AMBER),
        ("4. 即時處置與回饋", "紅頁攔截 / 黃條警告\n綠勾放行 + DOM 複檢", RED_SOFT, RED),
    ]
    for i, (st_t, st_d, bg, bd) in enumerate(steps):
        x = 0.65 + i * 3.12
        add_card(s, x, 1.48, 2.72, 1.38, fill_color=bg, border_color=bd, border_pt=1.5)
        add_textbox(s, x + 0.12, 1.58, 2.48, 0.34, st_t, font_size=13.5, bold=True, color=NAVY, align=PP_ALIGN.CENTER)
        add_textbox(s, x + 0.12, 1.98, 2.48, 0.78, st_d, font_size=11.5, color=SLATE, align=PP_ALIGN.CENTER)
        if i < 3:
            a = s.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(x + 2.78), Inches(2.02), Inches(0.28), Inches(0.28))
            a.fill.solid(); a.fill.fore_color.rgb = TEAL; a.line.fill.background()

    ext_cards = [
        ("🚨 高風險即時攔截頁 (blocked.html)", "偵測高風險立即中止原網頁載入並跳轉紅色保護頁，完整顯示風險分數、5 模型投票明細與中文理由；提供「返回安全頁 / 加入白名單 / 僅本次前往」。"),
        ("🧩 輕量彈出儀表板 (popup.html)", "顯示後端連線燈號、即時防護開關、當前頁面風險與掃描統計；內建「手動網址快篩」與「一鍵展示即時攔截畫面」按鈕，簡報展示零失誤。"),
        ("⚡ 即時 DOM 雙模態複檢 (content.js)", "於頁面載入後擷取 6 項 HTML 特徵與跨網域密碼表單/隱藏 iframe 訊號回傳複檢；若屬可疑區間則於頁頂注入可關閉之黃色警示條。"),
        ("🛡️ 離線降級引擎 (detector_local.js)", "內建輕量級 JS 特徵評分與白名單鏡像；就算電腦未啟動 FastAPI 後端，外掛也能無縫降級持續保護並正常演示攔截。"),
    ]
    for (x, y), (et, ed) in zip([(0.65, 3.14), (6.78, 3.14), (0.65, 5.04), (6.78, 5.04)], ext_cards):
        add_card(s, x, y, 5.90, 1.72, fill_color=WHITE, border_color=CARD_BORDER)
        add_textbox(s, x + 0.20, y + 0.14, 5.5, 0.36, et, font_size=14.5, bold=True, color=TEAL_DARK)
        add_textbox(s, x + 0.20, y + 0.56, 5.5, 1.05, ed, font_size=12, color=SLATE, line_spacing=1.35)
    add_notes(s, "【P22 瀏覽器外掛】Phishing Shield v2.0 符合 Chrome 最新 Manifest V3 標準，最貼心的是離線自動降級與安全離線展示頁，讓課堂 Demo 絕不會因為網路或環境問題中斷。")

    # =========================================================================
    # P23: 系統整合與 3 分鐘現場實機 Demo 腳本
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 5 ｜ 實機展示腳本", "Streamlit 儀表板與瀏覽器外掛 3 分鐘現場 Demo", 23)

    add_card(s, 0.65, 1.48, 5.85, 5.32, fill_color=WHITE, border_color=TEAL_BORDER, border_pt=1.5)
    add_textbox(s, 0.90, 1.66, 5.35, 0.38, "🖥️ Part A：Streamlit 升級版六大模組展示", font_size=15.5, bold=True, color=TEAL_DARK)
    add_bullets(s, 0.90, 2.18, 5.35, 3.55, [
        ("URL 即時偵測", "支援 10 種模型切換、一鍵載入 4 組經典範例，呈現 5 模型投票長條圖與 56 項特徵表"),
        ("URL + HTML 雙模態融合", "上傳 demo_samples 網頁，展示 Layer 3 綜合評分與 JSON 報告下載"),
        ("白名單與誤判管理", "現場實測 paypal.com.evil.tk 防偽攔截，動態增刪自訂白名單並同步外掛"),
        ("消融實驗與外掛中心", "互動瀏覽 KPI、8 張 300 DPI 圖表與一鍵檢測本地 FastAPI 連線狀態"),
    ], font_size=12.2, space_after=10)
    add_card(s, 0.90, 5.88, 5.35, 0.72, fill_color=NAVY, border_color=None)
    add_textbox(s, 1.05, 6.02, 5.05, 0.44, ".venv\\Scripts\\python.exe -m streamlit run app/streamlit_app.py", font_size=11.3, bold=True, color=TEAL_BORDER)

    add_card(s, 6.83, 1.48, 5.85, 5.32, fill_color=WHITE, border_color=RED, border_pt=1.5)
    add_textbox(s, 7.08, 1.66, 5.35, 0.38, "🌐 Part B：Chrome 外掛即時攔截 4 步驟", font_size=15.5, bold=True, color=RED)
    add_bullets(s, 7.08, 2.18, 5.35, 3.55, [
        ("1. 啟動 FastAPI 推論引擎", "開啟外掛 Popup 確認顯示「🟢 ML 後端已連線 (Hybrid Stacking)」"),
        ("2. 正常白名單放行", "開啟 https://www.ncnu.edu.tw/ → 圖示顯示綠色 ✓，風險 1.0%"),
        ("3. 釣魚連結即時攔截", "開啟 extension/demo_interception_lab.html 點擊品牌偽裝或子網域偽裝連結 → 毫秒級跳轉紅色保護頁！"),
        ("4. 自我修正機制展示", "於攔截頁示範「加入白名單並放行」或「返回安全頁面」"),
    ], font_size=12.2, space_after=10)
    add_card(s, 7.08, 5.88, 5.35, 0.72, fill_color=NAVY, border_color=None)
    add_textbox(s, 7.23, 6.02, 5.05, 0.44, ".venv\\Scripts\\python.exe -m uvicorn api.server:app --port 8765", font_size=11.3, bold=True, color=TEAL_BORDER)
    add_notes(s, "【P23 實機展示】報告進行到此頁時切換螢幕做 3 分鐘現場實機 Demo：先看 Streamlit 儀表板，再切到 Chrome 點擊 demo_interception_lab.html 展示即時跳轉紅色攔截頁！")

    # =========================================================================
    # P24: 期末目標四：完整工程文件與 6/6 自動化品質驗證
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 5 ｜ 工程文件與品質保證", "完整技術手冊、專案報告書與 6/6 自動化端對端驗證", 24)

    add_card(s, 0.65, 1.48, 5.95, 5.32, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 0.90, 1.66, 5.45, 0.38, "📚 完整交付文件與可重現資產", font_size=15.5, bold=True, color=TEAL_DARK)
    add_bullets(s, 0.90, 2.18, 5.45, 4.4, [
        ("技術手冊 (docs/TECHNICAL_MANUAL.md)", "完整記錄 Mermaid 架構圖、56 項特徵規格表、防偽白名單邏輯、Fusion 公式、API 規格與排錯指南"),
        ("期末報告書 (reports/FINAL_PROJECT_REPORT.md)", "涵蓋期中診斷、方法論、7 階段消融數據、8 張 300 DPI 圖表、案例修復分析與未來展望"),
        ("快速操作與開源管理", "更新 README.md、requirements.txt 與使用流程.txt；90 秒內可一鍵重訓所有模型與圖表"),
        ("完整獨立虛擬環境 (.venv)", "預先建置 Python 3.12 環境，免重新安裝即可直接啟動展示"),
    ], font_size=12.2, space_after=11)

    add_card(s, 6.83, 1.48, 5.85, 5.32, fill_color=GREEN_SOFT, border_color=GREEN, border_pt=1.5)
    add_textbox(s, 7.08, 1.66, 5.35, 0.38, "✅ tests/verify_all.py 端對端驗證 100% 通過", font_size=15.2, bold=True, color=GREEN)
    checks = [
        ("[1/6] Python 語法編譯檢查", "14 支核心模組全部零警告通過"),
        ("[2/6] Chrome MV3 外掛完整性", "manifest.json、圖示、腳本與 112 筆白名單驗證"),
        ("[3/6] 防偽白名單安全測試", "子網域 / 路徑 / @ / 共用託管 / IP 8/8 全數通過"),
        ("[4/6] Hybrid Stacking 即時推論", "暨大官網 1.0% 安全；品牌與子網域偽裝 >99.6% 攔截"),
        ("[5/6] URL+HTML 雙模態融合", "正常頁 0.57% 安全；高危釣魚頁 100.0% 攔截"),
        ("[6/6] FastAPI 本地 API 端點", "/health & /api/analyze 實測回應正常 (~93ms)"),
    ]
    for idx, (ct, cd) in enumerate(checks):
        y = 2.18 + idx * 0.72
        add_card(s, 7.06, y, 5.38, 0.62, fill_color=WHITE, border_color=TEAL_BORDER)
        add_textbox(s, 7.22, y + 0.05, 5.05, 0.26, f"✔ {ct}", font_size=12, bold=True, color=NAVY)
        add_textbox(s, 7.22, y + 0.32, 5.05, 0.25, cd, font_size=10.8, color=SLATE)
    add_notes(s, "【P24 文件與驗證】我們撰寫了完整技術手冊與期末報告書，同時建立自動化測試腳本 verify_all.py，確保所有程式、模型、API 與外掛元件每次交付都維持 100% 可用狀態。")

    # =========================================================================
    # P25: 結論、研究限制與未來展望 + Q&A
    # =========================================================================
    s = prs.slides.add_slide(blank); set_bg(s)
    add_header(s, "Part 5 ｜ 總結與展望", "期末專題結論、研究限制與未來演進方向", 25)

    add_card(s, 0.65, 1.48, 5.85, 3.92, fill_color=TEAL_SOFT, border_color=TEAL, border_pt=1.5)
    add_textbox(s, 0.90, 1.66, 5.35, 0.38, "🏆 期末核心結論", font_size=16, bold=True, color=TEAL_DARK)
    add_bullets(s, 0.90, 2.16, 5.35, 3.1, [
        ("準度全面躍升", "相同測試集準確率 88.73% → 97.13%（校準後 96.80%），ROC-AUC 達 0.9950"),
        ("誤報大幅壓低", "FPR 由 9.87% → 2.40%（-75.7%），總錯誤數減少 71.6%"),
        ("安全與體驗並重", "防偽白名單 + 三段式風險分級，大幅減輕日常瀏覽干擾"),
        ("真正落地可用", "完成 Chrome/Edge MV3 即時攔截外掛、完整文件與自動化驗證"),
    ], font_size=12.5, space_after=10)

    add_card(s, 6.83, 1.48, 5.85, 3.92, fill_color=WHITE, border_color=CARD_BORDER)
    add_textbox(s, 7.08, 1.66, 5.35, 0.38, "🔭 研究限制與未來展望", font_size=16, bold=True, color=NAVY)
    add_bullets(s, 7.08, 2.16, 5.35, 3.1, [
        ("威脅情資增量重訓", "串接 PhishTank、OpenPhish 與 Tranco Top 1M 定期自動化更新模型，對抗短生命週期釣魚網域"),
        ("網域年齡與憑證情報", "結合非同步 WHOIS Domain Age 與 TLS 憑證特徵，進一步辨識遭駭客入侵之合法站點"),
        ("視覺相似度比對", "導入輕量級感知雜湊 (pHash) 與 Logo 視覺比對，防禦高度仿冒金融登入介面"),
    ], font_size=12.5, space_after=11)

    add_card(s, 0.65, 5.62, 12.03, 1.25, fill_color=NAVY, border_color=None)
    add_textbox(s, 0.90, 5.76, 11.53, 0.48, "感謝各位老師與同學的聆聽！　敬請指教  Q & A", font_size=22, bold=True, color=WHITE, align=PP_ALIGN.CENTER)
    add_textbox(
        s, 0.90, 6.32, 11.53, 0.36,
        "國立暨南國際大學資訊管理學系 ｜ 陳昱維、謝承道、蘇資晉、王志騰、温佳哲",
        font_size=12.5, color=TEAL_BORDER, align=PP_ALIGN.CENTER
    )
    add_notes(s, "【P25 結語】感謝各位老師與同學的聆聽！以上是我們智慧型釣魚網站偵測系統期末成果報告，歡迎各位提問指教。")

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(OUT_PATH))
    print(f"🎉 25 頁期末簡報已成功建置：{OUT_PATH} (共 {len(prs.slides)} 頁)")


if __name__ == "__main__":
    build_presentation()
