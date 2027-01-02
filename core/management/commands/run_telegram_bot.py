"""Run the interactive Premium Logist Telegram Bot via long-polling.

Uses an OS-level exclusive file lock so only ONE bot process can ever run at a
time (prevents duplicate Telegram replies on Windows and Linux).

Usage:
    python manage.py run_telegram_bot
"""
import logging
import os
import signal
import tempfile
import threading
import time

import requests
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from core.bot import TelegramBotHandler
from core.outbox import worker
from core.telegram import get_telegram_config

logger = logging.getLogger(__name__)


def _acquire_single_instance_lock():
    """Acquire a non-blocking exclusive lock file. Returns file handle or None."""
    lock_path = os.path.join(tempfile.gettempdir(), "logistics_lms_telegram_bot.lock")
    fh = open(lock_path, "a+")
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        fh.seek(0)
        fh.truncate()
        fh.write(str(os.getpid()))
        fh.flush()
        return fh
    except OSError:
        fh.close()
        return None


def _release_single_instance_lock(fh):
    if fh is None:
        return
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass
    finally:
        fh.close()


class Command(BaseCommand):
    help = "Run the interactive Premium Logist Telegram Bot (courses, enrollment leads, admin stats)."

    def handle(self, *args, **options):
        token, _ = get_telegram_config()
        if not token:
            self.stderr.write(self.style.ERROR(
                "Telegram Bot Token topilmadi. Super Admin -> Sozlamalar bo'limida yoki LMS_TELEGRAM_BOT_TOKEN da o'rnating."
            ))
            return

        lock_fh = _acquire_single_instance_lock()
        if lock_fh is None:
            self.stderr.write(self.style.WARNING(
                "Telegram bot allaqachon ishlab turibdi! Dublikat xabarlar oldini olish uchun ikkinchi nusxa to'xtatildi."
            ))
            return

        running = True

        def _stop(signum, frame):
            nonlocal running
            running = False

        signal.signal(signal.SIGINT, _stop)
        if hasattr(signal, "SIGTERM"):
            signal.signal(signal.SIGTERM, _stop)

        handler = TelegramBotHandler(token=token)
        stop = threading.Event()  # eslatma va ommaviy xabar alohida oqimda: suhbat kutib qolmaydi
        sender = threading.Thread(target=worker, args=(stop,), name="bot-outbox", daemon=True)
        sender.start()
        last_beat = 0.0
        offset = 0
        self.stdout.write(self.style.SUCCESS("Premium Logist Telegram Bot ishga tushdi (single-instance long-polling)..."))

        try:
            while running:
                try:
                    if time.monotonic() - last_beat > 30:  # panelda "bot ishlayapti" holati uchun
                        from accounts.models import PlatformSetting
                        close_old_connections()
                        PlatformSetting.objects.filter(singleton=1).update(bot_last_seen=timezone.now())
                        last_beat = time.monotonic()
                    resp = requests.get(
                        f"https://api.telegram.org/bot{token}/getUpdates",
                        params={"offset": offset, "timeout": 25, "allowed_updates": '["message","chat_join_request"]'},
                        timeout=35,
                    )
                    if not resp.ok:
                        logger.warning("getUpdates HTTP %s: %s", resp.status_code, resp.text[:200])
                        time.sleep(3)
                        continue
                    data = resp.json()
                    for upd in data.get("result", []):
                        offset = max(offset, upd["update_id"] + 1)
                        close_old_connections()
                        try:
                            handler.handle_update(upd)
                        except Exception:
                            logger.exception("Failed handling Telegram update %s", upd.get("update_id"))
                except requests.RequestException as exc:
                    logger.warning("Telegram polling network error: %s", str(exc).replace(token, "***"))
                    time.sleep(4)
                except Exception:
                    logger.exception("Unexpected error in Telegram bot loop")
                    time.sleep(4)
        finally:
            stop.set()
            sender.join(timeout=20)
            _release_single_instance_lock(lock_fh)
            self.stdout.write("Telegram Bot to'xtatildi.")
