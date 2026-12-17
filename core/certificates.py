"""Test sertifikatlari uchun PDF generator (reportlab).

Landshaft A4 sertifikat: platforma nomi, student F.I.Sh., kurs/test nomi,
natija (foiz va ball), sana va sertifikat raqami.
"""
import io

from django.http import HttpResponse
from django.utils import timezone

from accounts.models import PlatformSetting
from core.exports import _fname, _pdf_font

SIGNAL = "#F37021"   # dizayn tizimidagi --signal (to'q sariq)
INK = "#14343B"      # --ink (to'q ko'k-yashil)


def _wrap(text, font, size, max_width):
    from reportlab.lib.utils import simpleSplit
    return simpleSplit(text, font, size, max_width)


def certificate_response(attempt):
    """O'tilgan urinish uchun PDF sertifikat javobini qaytaradi."""
    from reportlab.lib.colors import HexColor
    from reportlab.pdfgen import canvas

    a = attempt
    reg, bold = _pdf_font()
    signal, ink, grey = HexColor(SIGNAL), HexColor(INK), HexColor("#7A8685")
    platform = PlatformSetting.get().platform_name or "Logistika LMS"
    student_name = (a.student.display_name or a.student.username).strip()
    course_title = (a.test.course.title if a.test.course_id else "").strip()
    test_title = a.test.title.strip()
    finished = a.finished_at or timezone.now()
    if timezone.is_aware(finished):
        finished = timezone.localtime(finished)
    cert_no = f"SERT-{a.pk:06d}"
    percent = f"{a.percent:g}%"
    score = f"{a.score:g} / {a.max_score:g} ball".replace(",", ".")

    W, H = 842, 595  # landshaft A4 (pt)
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H), title=f"Sertifikat — {student_name}")

    # fon
    c.setFillColor(HexColor("#FFFFFF"))
    c.rect(0, 0, W, H, stroke=0, fill=1)
    # yuqori/pastki aksent chiziqlar
    c.setFillColor(signal)
    c.rect(0, H - 12, W, 12, stroke=0, fill=1)
    c.rect(0, 0, W, 12, stroke=0, fill=1)
    # suv belgisi
    c.saveState()
    c.translate(W / 2, H / 2)
    c.rotate(28)
    c.setFillAlpha(0.045)
    c.setFillColor(ink)
    c.setFont(bold, 110)
    c.drawCentredString(0, -35, "SERTIFIKAT")
    c.restoreState()

    # ramkalar
    c.setStrokeColor(signal)
    c.setLineWidth(2.4)
    c.roundRect(26, 26, W - 52, H - 52, 10, stroke=1, fill=0)
    c.setStrokeColor(ink)
    c.setLineWidth(0.8)
    c.roundRect(36, 36, W - 72, H - 72, 8, stroke=1, fill=0)

    cx = W / 2
    # platforma nomi
    c.setFillColor(grey)
    c.setFont(reg, 10)
    c.drawString(52, H - 60, platform.upper())

    # sarlavha
    c.setFillColor(ink)
    c.setFont(bold, 42)
    c.drawCentredString(cx, 452, "SERTIFIKAT")
    # bezak chizig'i
    c.setStrokeColor(signal)
    c.setLineWidth(1.6)
    c.line(170, 436, 340, 436)
    c.line(502, 436, 672, 436)
    c.setFillColor(signal)
    c.rect(415, 430, 12, 12, stroke=0, fill=1)

    c.setFillColor(grey)
    c.setFont(reg, 12)
    c.drawCentredString(cx, 408, "Taqdim etiladi")

    c.setFillColor(ink)
    c.setFont(bold, 27)
    c.drawCentredString(cx, 372, student_name[:60])

    body = f"«{course_title}» kursidagi «{test_title}» testini"
    body2 = "muvaffaqiyatli topshirganligi uchun beriladi."
    c.setFillColor(HexColor("#3B4A49"))
    c.setFont(reg, 13)
    lines = _wrap(body, reg, 13, 480)
    y = 330
    for ln in lines:
        c.drawCentredString(cx, y, ln)
        y -= 17
    c.drawCentredString(cx, y, body2)

    # natija
    c.setFillColor(signal)
    c.setFont(bold, 25)
    c.drawCentredString(cx - 30, 268, percent)
    c.setFillColor(grey)
    c.setFont(reg, 11)
    c.drawCentredString(cx + 78, 268, score)

    # muhr (natija halqasi)
    c.setStrokeColor(signal)
    c.setLineWidth(2.2)
    c.circle(712, 268, 46, stroke=1, fill=0)
    c.setFillColor(ink)
    c.setFont(bold, 16)
    c.drawCentredString(712, 266, percent)
    c.setFillColor(grey)
    c.setFont(reg, 7.5)
    c.drawCentredString(712, 246, "NATIJA")

    # pastki qator
    c.setStrokeColor(grey)
    c.setLineWidth(0.6)
    c.line(52, 74, 790, 74)
    c.setFillColor(ink)
    c.setFont(reg, 9.5)
    c.drawString(52, 56, f"Berilgan sana: {finished:%d.%m.%Y}")
    c.setFillColor(grey)
    c.setFont(reg, 9.5)
    c.drawCentredString(cx, 56, platform)
    c.setFillColor(ink)
    c.drawRightString(790, 56, f"Sertifikat raqami: {cert_no}")

    c.showPage()
    c.save()

    resp = HttpResponse(buf.getvalue(), content_type="application/pdf")
    fname = _fname(f"sertifikat {student_name} {test_title}")[:120]
    resp["Content-Disposition"] = f'attachment; filename="{fname}.pdf"'
    return resp
