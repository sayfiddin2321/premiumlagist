import io
import os
import re

from django.http import HttpResponse
from django.utils import timezone

from core.i18n import tr

_FONT = None


def _pdf_font():
    global _FONT
    if _FONT:
        return _FONT
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    candidates = [
        ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        ("C:/Windows/Fonts/arial.ttf", "C:/Windows/Fonts/arialbd.ttf"),
        ("/Library/Fonts/Arial.ttf", "/Library/Fonts/Arial Bold.ttf"),
        ("/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
    ]
    for reg, bold in candidates:
        if os.path.exists(reg):
            pdfmetrics.registerFont(TTFont("LMSFont", reg))
            pdfmetrics.registerFont(TTFont("LMSFont-Bold", bold if os.path.exists(bold) else reg))
            _FONT = ("LMSFont", "LMSFont-Bold")
            return _FONT
    _FONT = ("Helvetica", "Helvetica-Bold")
    return _FONT


def _txt(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return tr("Ha") if v else tr("Yo'q")
    if hasattr(v, "strftime"):
        if timezone.is_aware(v):
            v = timezone.localtime(v)
        return v.strftime("%d.%m.%Y %H:%M") if hasattr(v, "hour") else v.strftime("%d.%m.%Y")
    return str(v)


def _fname(name):
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name)


def xlsx_response(title, headers, rows, filename):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = re.sub(r"[\[\]\*\?/\\:]", " ", title)[:31] or "Hisobot"
    ws.append([title])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([])
    ws.append(list(headers))
    for c in ws[3]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="0B1F44")
        c.alignment = Alignment(vertical="center", wrap_text=True)
    for r in rows:
        ws.append([_safe_cell(v) for v in r])
    for i, h in enumerate(headers, start=1):
        width = max([len(str(h))] + [len(_txt(r[i - 1])) for r in rows[:200]] + [8])
        ws.column_dimensions[ws.cell(row=3, column=i).column_letter].width = min(width + 2, 50)
    ws.freeze_panes = "A4"
    buf = io.BytesIO()
    wb.save(buf)
    resp = HttpResponse(buf.getvalue(),
                        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    resp["Content-Disposition"] = f'attachment; filename="{_fname(filename)}.xlsx"'
    return resp


def _safe_cell(v):
    """Excel formulasi (=, +, -, @) in'ektsiyasidan himoya."""
    if isinstance(v, str) and v[:1] in ("=", "+", "-", "@"):
        return "'" + v
    if hasattr(v, "tzinfo") and getattr(v, "tzinfo", None) is not None:
        return timezone.localtime(v).replace(tzinfo=None)
    return v


def pdf_response(title, headers, rows, filename, subtitle=""):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    reg, bold = _pdf_font()
    buf = io.BytesIO()
    page = landscape(A4) if len(headers) > 5 else A4
    doc = SimpleDocTemplate(buf, pagesize=page, leftMargin=12 * mm, rightMargin=12 * mm,
                            topMargin=12 * mm, bottomMargin=12 * mm, title=title)
    h1 = ParagraphStyle("h1", fontName=bold, fontSize=15, spaceAfter=4)
    sub = ParagraphStyle("sub", fontName=reg, fontSize=9, textColor=colors.grey, spaceAfter=8)
    cell = ParagraphStyle("cell", fontName=reg, fontSize=8, leading=10)
    head = ParagraphStyle("head", fontName=bold, fontSize=8, leading=10, textColor=colors.white)

    def esc(s):
        return _txt(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("ʻ", "‘").replace("ʼ", "’")

    data = [[Paragraph(esc(h), head) for h in headers]]
    for r in rows:
        data.append([Paragraph(esc(v), cell) for v in r])
    width = page[0] - 24 * mm
    t = Table(data, colWidths=[width / len(headers)] * len(headers), repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0B1F44")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F7FC")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#D5DDEA")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]))
    stamp = timezone.localtime().strftime("%d.%m.%Y %H:%M")
    doc.build([Paragraph(esc(title), h1), Paragraph(esc(subtitle or f"{tr('Yaratilgan sana')}: {stamp}"), sub), Spacer(1, 2), t])
    resp = HttpResponse(buf.getvalue(), content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{_fname(filename)}.pdf"'
    return resp


def export_response(fmt, title, headers, rows, filename, subtitle=""):
    title, headers = tr(title), [tr(h) for h in headers]
    if fmt == "pdf":
        return pdf_response(title, headers, rows, filename, subtitle)
    return xlsx_response(title, headers, rows, filename)
