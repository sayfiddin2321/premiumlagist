"""Guruh jadvalini matndan o'qish: "Du-Chor-Ju 14:00", "Se, Pay 10:00-12:00", "Пн-Ср-Пт 18:30", "Toq kunlar 9:00"."""
import re
from datetime import time

from core.i18n import fold_uz

_NAMES = (
    ("du", "dush", "dushanba", "пн", "понедельник", "mon", "monday"),
    ("se", "sesh", "seshanba", "вт", "вторник", "tue", "tuesday"),
    ("chor", "cho", "chorshanba", "ср", "среда", "wed", "wednesday"),
    ("pay", "pa", "paysh", "payshanba", "чт", "четверг", "thu", "thursday"),
    ("ju", "jum", "juma", "пт", "пятница", "fri", "friday"),
    ("sha", "shan", "shanba", "сб", "суббота", "sat", "saturday"),
    ("yak", "ya", "yaksh", "yakshanba", "вс", "воскресенье", "sun", "sunday"),
)
_DAYS = {name: {i} for i, names in enumerate(_NAMES) for name in names}
_DAYS |= {"toq": {0, 2, 4}, "нечетные": {0, 2, 4}, "нечётные": {0, 2, 4}, "juft": {1, 3, 5}, "четные": {1, 3, 5},
          "чётные": {1, 3, 5}, "kuni": set(range(7)), "ежедневно": set(range(7)), "daily": set(range(7))}
_TOKEN = re.compile(r"(?P<h>\d{1,2})[:.](?P<m>\d{2})|(?P<w>[^\W\d_]+)")


def parse_schedule(text):
    """[(hafta kuni 0-6, boshlanish vaqti)]. Tushunib bo'lmasa bo'sh ro'yxat qaytadi.

    Kunlar ketma-ket yig'iladi va birinchi uchragan vaqtga biriktiriladi; "14:00-16:00" dagi ikkinchi vaqt tugash vaqti.
    """
    days, out = set(), set()
    for m in _TOKEN.finditer(fold_uz(text or "").lower()):
        if m["w"]:
            days |= _DAYS.get(m["w"], set())
            continue
        h, mi = int(m["h"]), int(m["m"])
        if h > 23 or mi > 59 or not days:
            continue
        out |= {(d, time(h, mi)) for d in days}
        days = set()
    return sorted(out)
