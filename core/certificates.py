"""Test sertifikati (PDF, landshaft A4), tanlangan tilda."""
import io

from django.http import HttpResponse
from django.utils import timezone

from accounts.models import PlatformSetting
from core.exports import _fname, _pdf_font
from core.i18n import tr
from core.i18n import translate as _

NAVY, ACCENT, INK, GREY, SOFT = "#101C38", "#E11D48", "#14213D", "#5B6B86", "#EEF3FB"


def _logo(c, x, y, s):
    """logo-mark.svg ning vektor ko'rinishi (48x48 koordinatada)."""
    from reportlab.lib.colors import HexColor
    c.saveState()
    c.translate(x, y + s)
    c.scale(s / 48, -s / 48)
    c.setFillColor(HexColor(NAVY))
    c.roundRect(0, 0, 48, 48, 13, stroke=0, fill=1)

    def poly(points, color):
        p = c.beginPath()
        p.moveTo(*points[0])
        for pt in points[1:]:
            p.lineTo(*pt)
        p.close()
        c.setFillColor(HexColor(color))
        c.drawPath(p, stroke=0, fill=1)

    p = c.beginPath()
    p.moveTo(13.5, 23.5)
    p.lineTo(13.5, 30.7)
    p.curveTo(13.5, 33.8, 18.2, 36.3, 24, 36.3)
    p.curveTo(29.8, 36.3, 34.5, 33.8, 34.5, 30.7)
    p.lineTo(34.5, 23.5)
    p.lineTo(24, 28.6)
    p.close()
    c.setFillColor(HexColor("#9FB9EC"))
    c.drawPath(p, stroke=0, fill=1)
    poly([(24, 10.5), (42, 19), (24, 27.5), (6, 19)], "#FFFFFF")
    c.setStrokeColor(HexColor(ACCENT))
    c.setLineWidth(2.8)
    c.setLineCap(1)
    c.line(24, 19, 38.5, 22.6)
    c.line(38.5, 22.6, 38.5, 31)
    c.setFillColor(HexColor(ACCENT))
    c.circle(38.5, 34.5, 3.7, stroke=0, fill=1)
    c.restoreState()


def _fit(c, text, font, size, width, low=14):
    while size > low and c.stringWidth(text, font, size) > width:
        size -= 1
    return size


def certificate_response(attempt):
    from reportlab.lib.colors import HexColor
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfgen import canvas

    a = attempt
    reg, bold = _pdf_font()
    platform = PlatformSetting.get().platform_name or "Premium Logist"
    name = (a.student.display_name or a.student.username).strip()
    finished = a.finished_at or timezone.now()
    if timezone.is_aware(finished):
        finished = timezone.localtime(finished)
    W, H = 842, 595
    X, RIGHT = 96, 560          # chap ustun chegaralari
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=(W, H))
    c.setTitle(f"{_('Sertifikat')} - {name}")

    # o'ng tomondagi to'q panel
    c.setFillColor(HexColor(NAVY))
    c.rect(622, 0, W - 622, H, stroke=0, fill=1)
    c.saveState()
    p = c.beginPath()
    p.rect(622, 0, W - 622, H)
    c.clipPath(p, stroke=0, fill=0)
    c.setStrokeColor(HexColor("#27457F"))
    c.setLineWidth(1.4)
    for r in (120, 170, 220, 270):
        c.circle(732, 330, r, stroke=1, fill=0)
    c.setStrokeColor(HexColor(ACCENT))
    c.setLineWidth(3)
    c.setLineCap(1)
    c.setDash([1, 9])
    p = c.beginPath()
    p.moveTo(600, 90)
    p.curveTo(690, 90, 660, 190, 740, 190)
    p.curveTo(800, 190, 800, 120, 860, 120)
    c.drawPath(p, stroke=1, fill=0)
    c.restoreState()

    # natija halqasi
    cx, cy, r = 732, 330, 76
    c.setFillColor(HexColor(NAVY))
    c.circle(cx, cy, r + 10, stroke=0, fill=1)
    c.setLineWidth(11)
    c.setStrokeColor(HexColor("#27457F"))
    c.circle(cx, cy, r, stroke=1, fill=0)
    c.setStrokeColor(HexColor(ACCENT))
    c.setLineCap(1)
    if a.percent > 0:
        c.arc(cx - r, cy - r, cx + r, cy + r, 90, -359.9 * min(a.percent, 100) / 100)
    c.setFillColor(HexColor("#FFFFFF"))
    c.setFont(bold, 32)
    c.drawCentredString(cx, cy - 6, f"{a.percent:g}%")
    c.setFillColor(HexColor("#C6D3EA"))
    c.setFont(reg, 11)
    c.drawCentredString(cx, cy - 26, _("Natija"))
    c.setFont(reg, 11)
    c.drawCentredString(cx, cy - r - 36, f"{a.score:g} / {a.max_score:g} {_('ball')}")

    # chap ustun
    _logo(c, X, H - 118, 46)
    c.setFillColor(HexColor(INK))
    c.setFont(bold, 17)
    c.drawString(X + 58, H - 101, platform[:40])
    c.setFont(bold, 44)
    c.drawString(X, 392, _("Sertifikat"))
    c.setFillColor(HexColor(ACCENT))
    c.rect(X, 372, 54, 4, stroke=0, fill=1)
    c.setFillColor(HexColor(GREY))
    c.setFont(reg, 13)
    c.drawString(X, 338, _("Ushbu sertifikat egasi:"))
    c.setFillColor(HexColor(NAVY))
    size = _fit(c, name, bold, 30, RIGHT - X)
    c.setFont(bold, size)
    c.drawString(X, 300, name)
    c.setFillColor(HexColor(INK))
    body = _("«{course}» kursi bo'yicha «{test}» testini muvaffaqiyatli topshirdi.",
             course=tr(a.test.course.title) if a.test.course_id else "", test=tr(a.test.title))
    y = 266
    for line in simpleSplit(body, reg, 14, RIGHT - X)[:4]:
        c.setFont(reg, 14)
        c.drawString(X, y, line)
        y -= 21

    for x, label, value in ((X, _("Berilgan sana"), f"{finished:%d.%m.%Y}"),
                            (X + 170, _("Sertifikat raqami"), f"PL-{a.pk:06d}")):
        c.setFillColor(HexColor(GREY))
        c.setFont(reg, 10)
        c.drawString(x, 108, label)
        c.setFillColor(HexColor(INK))
        c.setFont(bold, 14)
        c.drawString(x, 88, value)
    c.showPage()
    c.save()
    resp = HttpResponse(buf.getvalue(), content_type="application/pdf")
    resp["Content-Disposition"] = f'attachment; filename="{_fname("sertifikat " + name)[:110]}.pdf"'
    return resp
