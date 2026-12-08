"""[GoF Factory Method Concrete Products] Excel (.xlsx), PDF (.pdf with Unicode fonts), and CSV Exporters."""
from __future__ import annotations

import csv
import io
import os
from typing import Any, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from ..domain.interfaces import IReportExporter


def _compute_totals_row(headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> list[Any] | None:
    """Compute a summary 'Tổng cộng' row for numeric additive columns (excluding ratio/% columns)."""
    if not rows or not headers:
        return None
    n_cols = len(headers)
    has_numeric = False
    summary: list[Any] = ["Tổng cộng"] + [""] * (n_cols - 1)
    for col_idx in range(1, n_cols):
        hdr = str(headers[col_idx])
        if "%" in hdr or "tỷ lệ" in hdr.lower():
            continue
        vals = [r[col_idx] for r in rows if col_idx < len(r) and isinstance(r[col_idx], (int, float)) and not isinstance(r[col_idx], bool)]
        if vals and len(vals) == len(rows):
            has_numeric = True
            total = sum(vals)
            summary[col_idx] = round(total, 2) if any(isinstance(v, float) for v in vals) else total
    return summary if has_numeric else None


class ExcelReportExporter(IReportExporter):
    @property
    def content_type(self) -> str:
        return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

    @property
    def file_extension(self) -> str:
        return "xlsx"

    def export(
        self,
        title: str,
        headers: Sequence[str],
        rows: Sequence[Sequence[Any]],
        metadata: Sequence[tuple[str, str]],
    ) -> bytes:
        wb = Workbook()
        ws = wb.active
        ws.title = "BaoCao"

        ws.append([title])
        ws["A1"].font = Font(name="Calibri", size=14, bold=True, color="18333E")
        meta_dict = dict(metadata)
        export_info = f"Đơn vị: {meta_dict.get('Đơn vị', 'BaDu Mall')} | Ngày xuất: {meta_dict.get('Ngày xuất', '—')} | Đối chiếu: {meta_dict.get('Ngày đối chiếu', '—')}"
        ws.append([export_info])
        ws["A2"].font = Font(name="Calibri", size=10, italic=True, color="4B6370")

        header_fill = PatternFill(start_color="216C61", end_color="216C61", fill_type="solid")
        header_font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
        total_fill = PatternFill(start_color="E8F3F1", end_color="E8F3F1", fill_type="solid")
        total_font = Font(name="Calibri", size=11, bold=True, color="18333E")
        thin_side = Side(style="thin", color="9CB9D4")

        ws.append(list(headers))
        header_row_idx = 3
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=header_row_idx, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        for r in rows:
            ws.append(list(r))
            cur_row = ws.max_row
            for col_idx, val in enumerate(r, start=1):
                c = ws.cell(row=cur_row, column=col_idx)
                c.alignment = Alignment(vertical="center", horizontal="right" if isinstance(val, (int, float)) else "left")
                if isinstance(val, int):
                    c.number_format = "#,##0"
                elif isinstance(val, float):
                    c.number_format = "#,##0.##"

        totals = _compute_totals_row(headers, rows)
        if totals:
            ws.append(totals)
            cur_row = ws.max_row
            for col_idx, val in enumerate(totals, start=1):
                c = ws.cell(row=cur_row, column=col_idx)
                c.fill = total_fill
                c.font = total_font
                c.border = Border(top=thin_side, bottom=thin_side)
                c.alignment = Alignment(vertical="center", horizontal="right" if isinstance(val, (int, float)) else "left")
                if isinstance(val, int):
                    c.number_format = "#,##0"
                elif isinstance(val, float):
                    c.number_format = "#,##0.##"

        for col_cells in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col_cells), default=12)
            col_letter = col_cells[0].column_letter
            ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 40)

        ws_meta = wb.create_sheet("ThongTin")
        ws_meta.append(["Thông tin", "Giá trị"])
        for c in (ws_meta["A1"], ws_meta["B1"]):
            c.fill = header_fill
            c.font = header_font
        for k, v in metadata:
            ws_meta.append([k, v])
        ws_meta.column_dimensions["A"].width = 24
        ws_meta.column_dimensions["B"].width = 65

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()


class PdfReportExporter(IReportExporter):
    _FONT_REGISTERED = False
    _FONT_NAME = "Helvetica"

    @classmethod
    def _ensure_font(cls) -> str:
        if cls._FONT_REGISTERED:
            return cls._FONT_NAME
        candidates = [
            ("ArialVN", r"C:\Windows\Fonts\arial.ttf", r"C:\Windows\Fonts\arialbd.ttf"),
            ("TahomaVN", r"C:\Windows\Fonts\tahoma.ttf", r"C:\Windows\Fonts\tahomabd.ttf"),
            ("DejaVuVN", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
            ("LiberationVN", "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        ]
        for font_name, regular, bold in candidates:
            if os.path.exists(regular):
                pdfmetrics.registerFont(TTFont(font_name, regular))
                if os.path.exists(bold):
                    pdfmetrics.registerFont(TTFont(font_name + "-Bold", bold))
                cls._FONT_NAME = font_name
                break
        cls._FONT_REGISTERED = True
        return cls._FONT_NAME

    @property
    def content_type(self) -> str:
        return "application/pdf"

    @property
    def file_extension(self) -> str:
        return "pdf"

    @staticmethod
    def _fmt_cell(val: Any) -> str:
        if isinstance(val, int):
            return f"{val:,}".replace(",", ".")
        if isinstance(val, float):
            return f"{val:,.2f}".rstrip("0").rstrip(".")
        return str(val)

    def export(
        self,
        title: str,
        headers: Sequence[str],
        rows: Sequence[Sequence[Any]],
        metadata: Sequence[tuple[str, str]],
    ) -> bytes:
        font = self._ensure_font()
        bold_font = f"{font}-Bold" if font != "Helvetica" and f"{font}-Bold" in pdfmetrics.getRegisteredFontNames() else font
        buf = io.BytesIO()
        doc = SimpleDocTemplate(
            buf,
            pagesize=landscape(A4),
            leftMargin=12 * mm,
            rightMargin=12 * mm,
            topMargin=12 * mm,
            bottomMargin=12 * mm,
        )
        title_style = ParagraphStyle("TitleVN", fontName=bold_font, fontSize=15, leading=20, textColor=colors.HexColor("#18333E"))
        meta_style = ParagraphStyle("MetaVN", fontName=font, fontSize=9.5, leading=13, textColor=colors.HexColor("#4B6370"))
        cell_style = ParagraphStyle("CellVN", fontName=font, fontSize=9, leading=12, textColor=colors.HexColor("#203747"))
        total_style = ParagraphStyle("TotalVN", fontName=bold_font, fontSize=9, leading=12, textColor=colors.HexColor("#18333E"))
        head_style = ParagraphStyle("HeadVN", fontName=bold_font, fontSize=9.5, leading=12, textColor=colors.white)

        story = [Paragraph(title, title_style), Spacer(1, 3 * mm)]
        for k, v in metadata[:6]:
            story.append(Paragraph(f"<b>{k}:</b> {v}", meta_style))
        story.append(Spacer(1, 4 * mm))

        table_data = [[Paragraph(str(h), head_style) for h in headers]]
        for r in rows:
            table_data.append([Paragraph(self._fmt_cell(val), cell_style) for val in r])

        totals = _compute_totals_row(headers, rows)
        has_totals = totals is not None
        if totals:
            table_data.append([Paragraph(self._fmt_cell(val), total_style) for val in totals])
        elif len(table_data) == 1:
            table_data.append([Paragraph("Không có dữ liệu phù hợp.", cell_style)] + [Paragraph("", cell_style)] * (len(headers) - 1))

        avail_w = landscape(A4)[0] - 24 * mm
        col_w = avail_w / max(1, len(headers))
        style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#216C61")),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
            ("ROWBACKGROUNDS", (0, 1), (-1, -2 if has_totals else -1), [colors.white, colors.HexColor("#F8FAFB")]),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ]
        if has_totals:
            style_cmds.append(("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E8F3F1")))
        tbl = Table(table_data, colWidths=[col_w] * len(headers), repeatRows=1)
        tbl.setStyle(TableStyle(style_cmds))
        story.append(tbl)
        doc.build(story)
        return buf.getvalue()


class CsvReportExporter(IReportExporter):
    @property
    def content_type(self) -> str:
        return "text/csv; charset=utf-8"

    @property
    def file_extension(self) -> str:
        return "csv"

    @staticmethod
    def _safe(value: Any) -> str:
        s = str(value if value is not None else "")
        return "'" + s if s.startswith(("=", "+", "@", "-", "\t", "\r")) else s

    def export(
        self,
        title: str,
        headers: Sequence[str],
        rows: Sequence[Sequence[Any]],
        metadata: Sequence[tuple[str, str]],
    ) -> bytes:
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow([self._safe(h) for h in headers])
        for r in rows:
            writer.writerow([self._safe(v) for v in r])
        return ("\ufeff" + buf.getvalue()).encode("utf-8")
