import bleach

TAGS = ["p", "br", "strong", "b", "em", "i", "u", "s", "h2", "h3", "h4", "ul", "ol", "li", "blockquote",
        "a", "img", "table", "thead", "tbody", "tr", "th", "td", "hr", "code", "pre", "span", "div"]


def _attr_filter(tag, name, value):
    if tag == "a":
        return name in ("href", "title")
    if tag == "img":
        if name == "src":
            return value.startswith("/media/lesson_images/")
        return name in ("alt", "width", "height")
    return False


def clean_html(value: str) -> str:
    return bleach.clean(value or "", tags=TAGS, attributes=_attr_filter,
                        protocols=["http", "https", "mailto"], strip=True)
