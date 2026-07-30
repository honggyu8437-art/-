"""Build the 타사모니터링(competitor-monitoring) workbook.

Reproduces the 4-sheet layout of the source template:
  DB수집계획 / 주요 상품과 페이지 / URL / 버라이어티
Column layout, merges, and the 버라이어티 discount formulas are structural
(kept 1:1 with the source); fonts/fills are a close approximation of the
original theme since exact Excel theme colors aren't worth hard-coding.
"""
from __future__ import annotations

from collections import OrderedDict

from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from .models import MonitoringData

FONT_NAME = "맑은 고딕"
TITLE_FONT = Font(name=FONT_NAME, size=16, bold=True, color="FF333333")
HEADER_FONT = Font(name=FONT_NAME, size=11, bold=True, color="FF1F3864")
SUBHEADER_FONT = Font(name=FONT_NAME, size=11, bold=False)
BODY_FONT = Font(name=FONT_NAME, size=10)
PRICE_FONT = Font(name=FONT_NAME, size=11, bold=True, color="FFC00000")
MANUAL_REVIEW_FONT = Font(name=FONT_NAME, size=10, italic=True, color="FF9C0006")

HEADER_FILL = PatternFill("solid", fgColor="D9E1F2")
SUBHEADER_FILL = PatternFill("solid", fgColor="EDF2FB")
MANUAL_REVIEW_FILL = PatternFill("solid", fgColor="FFF2CC")

THIN = Side(style="thin", color="999999")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT_WRAP = Alignment(horizontal="left", vertical="center", wrap_text=True)


def _set_col_widths(ws: Worksheet, widths: dict[str, float]) -> None:
    for col, width in widths.items():
        ws.column_dimensions[col].width = width


def _line_count(text: str | None) -> int:
    if not text:
        return 1
    return max(1, text.count("\n") + 1)


def _row_height_for(*texts: str | None, per_line: float = 15.0, base: float = 20.0) -> float:
    lines = max(_line_count(t) for t in texts) if texts else 1
    return max(base, lines * per_line)


def _write_cell(ws, coord, value, font=BODY_FONT, align=LEFT_WRAP, fill=None, border=BOX, number_format=None):
    cell = ws[coord]
    cell.value = value
    cell.font = font
    cell.alignment = align
    cell.border = border
    if fill is not None:
        cell.fill = fill
    if number_format is not None:
        cell.number_format = number_format
    return cell


# ---------------------------------------------------------------------------
# Sheet 1: DB수집계획
# ---------------------------------------------------------------------------
def write_db_plan_sheet(wb: Workbook, data: MonitoringData) -> None:
    ws = wb.create_sheet("DB수집계획")
    own = next((c for c in data.companies if c.is_own), None)
    competitor = next((c for c in data.companies if not c.is_own), None)
    own_label = f"현재 {own.name if own else '자사'} DB수집 방법"
    comp_label = f"{competitor.name if competitor else '경쟁사'} 현재 DB수집 방법"

    ws["B2"] = "1. 주요 이벤트"
    ws["B2"].font = TITLE_FONT

    headers = {"B4": own_label, "C4": comp_label, "D4": "특이사항"}
    for coord, text in headers.items():
        _write_cell(ws, coord, text, font=HEADER_FONT, align=CENTER, fill=HEADER_FILL)

    row = 5
    for event in data.events:
        own_text = f"{event.icon} {event.own_method}".strip() if event.own_method else None
        comp_text = f"{event.icon} {event.competitor_method}".strip() if event.competitor_method else None
        _write_cell(ws, f"B{row}", own_text)
        _write_cell(ws, f"C{row}", comp_text)
        _write_cell(ws, f"D{row}", event.note)
        ws.row_dimensions[row].height = _row_height_for(own_text, comp_text, event.note, per_line=14, base=24)
        row += 1

    _set_col_widths(ws, {"B": 55, "C": 55, "D": 42})
    ws.freeze_panes = "B5"


# ---------------------------------------------------------------------------
# Sheet 2: 주요 상품과 페이지
# ---------------------------------------------------------------------------
def write_products_sheet(wb: Workbook, data: MonitoringData) -> None:
    ws = wb.create_sheet("주요 상품과 페이지")
    ws["B2"] = "2. 주요 상품 및 페이지"
    ws["B2"].font = TITLE_FONT

    ws.merge_cells("B4:B5")
    _write_cell(ws, "B4", "구분", font=HEADER_FONT, align=CENTER, fill=HEADER_FILL)

    col_widths = {"B": 26}
    base_col = 3  # column C
    category_spans: list[tuple] = []  # (category, start_col)

    for category in data.categories:
        start_col = base_col
        end_col = base_col + 3
        start_letter = get_column_letter(start_col)
        end_letter = get_column_letter(end_col)

        ws.merge_cells(f"{start_letter}4:{end_letter}4")
        _write_cell(ws, f"{start_letter}4", category.label, font=HEADER_FONT, align=CENTER, fill=HEADER_FILL)

        sub_headers = ["가격", "구성", "혜택", category.note_column_label]
        for offset, text in enumerate(sub_headers):
            coord = f"{get_column_letter(start_col + offset)}5"
            _write_cell(ws, coord, text, font=SUBHEADER_FONT, align=CENTER, fill=SUBHEADER_FILL)

        col_widths[start_letter] = 12
        col_widths[get_column_letter(start_col + 1)] = 32
        col_widths[get_column_letter(start_col + 2)] = 46
        col_widths[get_column_letter(start_col + 3)] = 32

        category_spans.append((category, start_col))
        base_col = end_col + 1

    row = 6
    for company in data.companies:
        _write_cell(ws, f"B{row}", company.name, font=HEADER_FONT, align=CENTER, fill=SUBHEADER_FILL)

        row_texts = []
        for category, start_col in category_spans:
            entry = next(
                (p for p in data.products if p.category_id == category.id and p.company_id == company.id),
                None,
            )
            price_val = entry.price_value if entry else None
            price_display = price_val if price_val is not None else (entry.price if entry else None)
            composition = entry.composition if entry else None
            benefit = entry.benefit if entry else None
            note = entry.duration_or_note if entry else None
            row_texts.extend([composition, benefit, note])

            price_font = PRICE_FONT
            if entry and entry.crawl_status == "manual_review":
                price_font = MANUAL_REVIEW_FONT

            price_fmt = '#,##0"원"' if isinstance(price_display, int) else None
            price_cell = _write_cell(
                ws, f"{get_column_letter(start_col)}{row}", price_display,
                font=price_font, align=CENTER, number_format=price_fmt,
                fill=MANUAL_REVIEW_FILL if (entry and entry.crawl_status == "manual_review") else None,
            )
            if entry and (entry.list_price or entry.crawled_at):
                comment_lines = []
                if entry.list_price:
                    comment_lines.append(f"정가: {entry.list_price}")
                if entry.crawled_at:
                    comment_lines.append(f"크롤링 확인: {entry.crawled_at}")
                if entry.crawl_status == "manual_review":
                    comment_lines.append("⚠ 셀렉터로 일부 항목을 못 찾음 - 스크린샷/원본 페이지 확인 필요")
                price_cell.comment = Comment("\n".join(comment_lines), "monitor-crawler")
            _write_cell(ws, f"{get_column_letter(start_col + 1)}{row}", composition)
            _write_cell(ws, f"{get_column_letter(start_col + 2)}{row}", benefit)
            _write_cell(ws, f"{get_column_letter(start_col + 3)}{row}", note)

        ws.row_dimensions[row].height = _row_height_for(*row_texts, per_line=13, base=40)
        row += 1

    _set_col_widths(ws, col_widths)
    ws.freeze_panes = "C6"


# ---------------------------------------------------------------------------
# Sheet 3: URL
# ---------------------------------------------------------------------------
def write_url_sheet(wb: Workbook, data: MonitoringData) -> None:
    ws = wb.create_sheet("URL")
    ws.merge_cells("A1:B1")
    _write_cell(ws, "A1", "*이벤트 페이지 URL", font=HEADER_FONT, align=CENTER, fill=HEADER_FILL)
    _write_cell(ws, "C1", "링크", font=HEADER_FONT, align=CENTER, fill=HEADER_FILL)

    grouped: "OrderedDict[str, list]" = OrderedDict()
    for u in data.urls:
        grouped.setdefault(u.company_id, []).append(u)

    row = 2
    for company_id, entries in grouped.items():
        company = data.company(company_id)
        name = company.name if company else company_id
        start_row = row
        for entry in entries:
            _write_cell(ws, f"B{row}", entry.label, align=LEFT_WRAP)
            _write_cell(ws, f"C{row}", entry.url, align=LEFT_WRAP)
            row += 1
        end_row = row - 1
        if end_row > start_row:
            ws.merge_cells(f"A{start_row}:A{end_row}")
        _write_cell(ws, f"A{start_row}", name, font=SUBHEADER_FONT, align=CENTER, fill=SUBHEADER_FILL)

    _set_col_widths(ws, {"A": 14, "B": 24, "C": 60})


# ---------------------------------------------------------------------------
# Sheet 4: 버라이어티
# ---------------------------------------------------------------------------
def write_variety_sheet(wb: Workbook, data: MonitoringData) -> None:
    ws = wb.create_sheet("버라이어티")

    _write_cell(ws, "A2", "구분", font=HEADER_FONT, align=CENTER, fill=HEADER_FILL)
    for idx, plan in enumerate(data.variety_plans):
        col = get_column_letter(2 + idx)
        _write_cell(ws, f"{col}2", plan.name, font=HEADER_FONT, align=CENTER, fill=HEADER_FILL)

    _write_cell(ws, "A3", "판매가", font=SUBHEADER_FONT, align=CENTER, fill=SUBHEADER_FILL)
    for idx, plan in enumerate(data.variety_plans):
        col = get_column_letter(2 + idx)
        _write_cell(ws, f"{col}3", plan.base_price, align=CENTER, number_format='#,##0"원"')

    _write_cell(ws, "A4", "웰컴", font=SUBHEADER_FONT, align=CENTER, fill=SUBHEADER_FILL)
    for idx, plan in enumerate(data.variety_plans):
        col = get_column_letter(2 + idx)
        _write_cell(ws, f"{col}4", plan.welcome_price, align=CENTER, number_format='#,##0"원"')

    row = 5
    for rule in data.discount_rules:
        _write_cell(ws, f"A{row}", rule.label, font=SUBHEADER_FONT, align=CENTER, fill=SUBHEADER_FILL)
        for idx, _plan in enumerate(data.variety_plans):
            col = get_column_letter(2 + idx)
            formula = f"={rule.rate}*{col}3"
            _write_cell(ws, f"{col}{row}", formula, align=CENTER, number_format='#,##0"원"')
        row += 1

    widths = {"A": 20}
    for idx in range(len(data.variety_plans)):
        widths[get_column_letter(2 + idx)] = 16
    _set_col_widths(ws, widths)


def build_workbook(data: MonitoringData) -> Workbook:
    wb = Workbook()
    wb.remove(wb.active)  # drop the default blank sheet
    write_db_plan_sheet(wb, data)
    write_products_sheet(wb, data)
    write_url_sheet(wb, data)
    write_variety_sheet(wb, data)
    wb.active = 0
    return wb


def save_workbook(data: MonitoringData, output_path: str) -> str:
    wb = build_workbook(data)
    wb.save(output_path)
    return output_path
