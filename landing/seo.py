"""Qidiruv tizimlari va ijtimoiy tarmoqlar uchun: meta teglar, JSON-LD, sitemap.xml va robots.txt."""
import json

from django.http import HttpResponse
from django.shortcuts import render
from django.templatetags.static import static
from django.urls import reverse
from django.utils.safestring import mark_safe

from core.i18n import tr
from core.telegram import public_base_url

from .models import LandingCourse, LandingNews, LandingPageSetting

DEFAULT_IMAGE = "img/og.jpg"
PRIVATE_PATHS = ("/panel/", "/student/", "/admin/", "/api/", "/login/", "/i18n/")


def absolute(base, url):
    return url if url.startswith(("http://", "https://")) else f"{base}{url}"


def _json_ld(data):
    """</script> orqali sahifadan chiqib ketmasligi uchun xavfli belgilar kodlanadi."""
    text = json.dumps(data, ensure_ascii=False)
    for ch, code in (("<", "\\u003C"), (">", "\\u003E"), ("&", "\\u0026")):
        text = text.replace(ch, code)
    return mark_safe(text)  # noqa: S308 - yuqorida kodlangan


def organization(setting, base):
    from .readiness import is_sample
    org = {"@type": "EducationalOrganization", "name": f"{setting.brand_name} {setting.brand_city}".strip(),
           "url": f"{base}/", "logo": absolute(base, setting.logo_image_src or static("img/logo-mark.svg"))}
    if not is_sample(setting, "phone"):
        org["telephone"] = setting.phone
    if not is_sample(setting, "address"):
        org["address"] = {"@type": "PostalAddress", "streetAddress": tr(setting.address), "addressCountry": "UZ"}
    socials = [x["url"] for x in setting.socials]
    if socials:
        org["sameAs"] = socials
    return org


def build(request, *, title, description, image="", kind="website", data=None, index=True):
    """Shablon uchun tayyor SEO ma'lumoti. data — sahifaga xos schema.org obyekti."""
    base = public_base_url(request)
    setting = LandingPageSetting.get()
    graph = [organization(setting, base)]
    if data:
        graph.append(data)
    return {"title": tr(title), "description": " ".join(tr(description or "").split())[:200], "kind": kind, "index": index,
            "url": f"{base}{request.path}", "image": absolute(base, image or static(DEFAULT_IMAGE)),
            "site": setting.brand_name, "default_image": not image,
            "json_ld": _json_ld({"@context": "https://schema.org", "@graph": graph})}


def home(request):
    s = LandingPageSetting.get()
    return build(request, title=f"{tr(s.hero_title)} {tr(s.hero_accent)}", description=s.hero_subtitle,
                 image=s.hero_card_image.url if s.hero_card_image else "")


def course(request, c):
    s = LandingPageSetting.get()
    return build(request, title=c.title, description=c.card_description or c.description, image=c.image_src, data={
        "@type": "Course", "name": tr(c.title), "description": tr(c.description or c.card_description),
        "provider": {"@type": "EducationalOrganization", "name": s.brand_name, "sameAs": f"{public_base_url(request)}/"}})


def news(request, n):
    return build(request, title=n.title, description=n.summary or n.body, image=n.image_src, kind="article", data={
        "@type": "NewsArticle", "headline": tr(n.title), "datePublished": n.published_at.isoformat()})


def robots(request):
    lines = ["User-agent" + ": *", *[f"Disallow: {p}" for p in PRIVATE_PATHS], "", f"Sitemap: {public_base_url(request)}/sitemap.xml", ""]
    return HttpResponse("\n".join(lines), content_type="text/plain; charset=utf-8")


def sitemap(request):
    base = public_base_url(request)
    rows = [(f"{base}{reverse('landing:home')}", None)]
    rows += [(f"{base}{reverse('landing:course', args=[pk])}", None)
             for pk in LandingCourse.objects.filter(is_active=True).order_by("order", "id").values_list("pk", flat=True)]
    rows += [(f"{base}{reverse('landing:news', args=[pk])}", at.date().isoformat())
             for pk, at in LandingNews.objects.filter(is_active=True).order_by("-published_at").values_list("pk", "published_at")]
    return render(request, "landing/sitemap.xml", {"rows": rows}, content_type="application/xml; charset=utf-8")
