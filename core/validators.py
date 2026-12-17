import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils.deconstruct import deconstructible

ALLOWED = {
    "video": ["mp4", "webm", "ogg", "mov", "m4v"],
    "pdf": ["pdf"],
    "word": ["doc", "docx"],
    "document": ["pdf", "doc", "docx"],
    "image": ["jpg", "jpeg", "png", "gif", "webp"],
}
LIMIT_KIND = {"video": "video", "pdf": "document", "word": "document", "document": "document", "image": "image"}


def _signature_ok(ext, head):
    if ext == "pdf":
        return b"%PDF" in head
    if ext == "docx":
        return head.startswith((b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"))
    if ext == "doc":
        stripped = head.lstrip()
        return (
            head.startswith((b"\xd0\xcf\x11\xe0", b"PK\x03\x04"))
            or stripped.startswith((b"{\\rtf", b"<?xml", b"<html", b"<HTML", b"<!DOCTYPE"))
        )
    if ext in ("mp4", "m4v", "mov"):
        return head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip")
    if ext == "webm":
        return head.startswith(b"\x1a\x45\xdf\xa3")
    if ext == "ogg":
        return head.startswith(b"OggS")
    return True  # rasmlar Pillow orqali tekshiriladi


@deconstructible
class FileValidator:
    """Fayl turi, hajmi va (imkon qadar) ichki imzosini tekshiradi."""

    def __init__(self, kind):
        self.kind = kind

    def __eq__(self, other):
        return isinstance(other, FileValidator) and other.kind == self.kind

    def __call__(self, f):
        ext = os.path.splitext(f.name)[1].lower().lstrip(".")
        if ext not in ALLOWED[self.kind]:
            raise ValidationError("Ruxsat etilgan formatlar: " + ", ".join(ALLOWED[self.kind]) + ".")
        limit_mb = settings.UPLOAD_LIMITS_MB[LIMIT_KIND[self.kind]]
        if f.size > limit_mb * 1024 * 1024:
            raise ValidationError(f"Fayl hajmi {limit_mb} MB dan oshmasligi kerak.")
        pos = f.tell() if hasattr(f, "tell") else 0
        head = f.read(1024)
        f.seek(pos)
        if not _signature_ok(ext, head):
            raise ValidationError("Fayl ichidagi ma'lumot kengaytmaga mos kelmaydi.")


@deconstructible
class UploadTo:
    """Fayl nomini tasodifiy qilib saqlaydi (nomni taxmin qilib bo'lmaydi)."""

    def __init__(self, folder):
        self.folder = folder

    def __call__(self, instance, filename):
        ext = os.path.splitext(filename)[1].lower()
        return f"{self.folder}/{uuid.uuid4().hex}{ext}"
