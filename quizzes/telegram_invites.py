"""Anti-share private Telegram group/channel invite service for Final Exams.

How protection works:
1. Student must bind their personal Telegram account to their LMS profile (User.telegram_id).
2. After passing a Final Exam (Test.is_final_exam=True), student can generate at most
   `telegram_max_uses` (default 2) personal invite links.
3. Each link is created via Telegram Bot API `createChatInviteLink(..., creates_join_request=True)`
   with a short TTL.
4. When ANYONE clicks the link, Telegram sends a `chat_join_request` to our bot instead of
   auto-adding them.
5. Our bot verifies `from_user.id == invite.student.telegram_id`.
   - Match: `approveChatJoinRequest` + immediately `revokeChatInviteLink` + mark `approved`.
   - Mismatch (forwarded to another person!): `declineChatJoinRequest` + log unauthorized attempt!
"""
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from core.i18n import translate as _
from accounts.services import log
from core.telegram import (
    approve_join_request,
    create_protected_invite_link,
    decline_join_request,
    get_bot_username,
    revoke_invite_link,
)
from quizzes.models import FinalExamInvite, Test, TestAttempt, TestPermission


def max_uses_for(test: Test, student) -> int:
    perm = TestPermission.objects.filter(test=test, student=student).first()
    return (test.telegram_max_uses or 2) + (perm.extra_invite_uses if perm else 0)


def _expire_stale_invites(test: Test, student) -> None:
    FinalExamInvite.objects.filter(
        test=test,
        student=student,
        status=FinalExamInvite.ACTIVE,
        expires_at__lte=timezone.now(),
    ).update(status=FinalExamInvite.EXPIRED)


def student_passed_test(test: Test, student) -> TestAttempt | None:
    attempts = TestAttempt.objects.filter(
        test=test, student=student, status=TestAttempt.GRADED
    ).order_by("-finished_at", "-id")
    for a in attempts:
        if a.passed:
            return a
    return None


def invite_status_for_student(test: Test, student) -> dict:
    """Return full status dict for rendering the student's final-exam Telegram access card."""
    if not test.is_final_exam or not (test.telegram_group_id or "").strip():
        return {"enabled": False}

    _expire_stale_invites(test, student)
    passed_attempt = student_passed_test(test, student)
    max_uses = max_uses_for(test, student)

    invites = list(FinalExamInvite.objects.filter(test=test, student=student).order_by("-created_at"))
    approved_count = sum(1 for inv in invites if inv.status == FinalExamInvite.APPROVED)
    active_invite = next(
        (inv for inv in invites if inv.status == FinalExamInvite.ACTIVE and not inv.is_expired),
        None,
    )
    # Count both approved and currently active slots against the limit
    consumed = approved_count + (1 if active_invite else 0)
    remaining_for_new = max(0, max_uses - consumed)
    remaining_total = max(0, max_uses - approved_count)

    bot_username = get_bot_username()
    bind_token = student.ensure_telegram_bind_token()
    bind_url = f"https://t.me/{bot_username}?start=bind_{bind_token}" if bot_username else ""

    return {
        "enabled": True,
        "passed": passed_attempt is not None,
        "passed_attempt": passed_attempt,
        "group_title": test.telegram_group_title or "Yopiq Telegram guruh",
        "telegram_bound": bool(student.telegram_id),
        "telegram_username": student.telegram_username,
        "bind_url": bind_url,
        "bot_username": bot_username,
        "max_uses": max_uses,
        "approved_count": approved_count,
        "remaining_total": remaining_total,
        "can_generate": bool(passed_attempt and student.telegram_id and remaining_for_new > 0 and not active_invite),
        "active_invite": active_invite,
        "invites": invites[:10],
    }


def issue_invite_for_student(
    test: Test,
    student,
    attempt: TestAttempt | None = None,
    *,
    api_creator=None,
) -> tuple[bool, str, FinalExamInvite | None]:
    """Generate a personal, join-request protected invite link (max 2 uses by default)."""
    if not test.is_final_exam or not (test.telegram_group_id or "").strip():
        return False, "Bu test uchun yopiq Telegram guruh sozlanmagan.", None

    passed_attempt = attempt if (attempt and attempt.passed) else student_passed_test(test, student)
    if not passed_attempt:
        return False, "Yopiq guruhga kirish uchun avval yakuniy testdan muvaffaqiyatli o'ting.", None

    if not student.telegram_id:
        return False, "Avval Telegram akkauntingizni bog'lang (boshqalarga tarqatilishini oldini olish uchun).", None

    creator = api_creator or create_protected_invite_link

    with transaction.atomic():
        _expire_stale_invites(test, student)
        # Bir vaqtda ikki marta bosilganda ikkita havola yaratilmasligi uchun o'quvchi qatori qulflanadi.
        type(student).objects.select_for_update().get(pk=student.pk)
        max_uses = max_uses_for(test, student)

        existing_active = FinalExamInvite.objects.filter(
            test=test, student=student, status=FinalExamInvite.ACTIVE, expires_at__gt=timezone.now()
        ).first()
        if existing_active:
            return True, "Sizda faol shaxsiy havola mavjud.", existing_active

        approved_count = FinalExamInvite.objects.filter(
            test=test, student=student, status=FinalExamInvite.APPROVED
        ).count()
        if approved_count >= max_uses:
            return False, _("Limit tugadi: siz ushbu yopiq guruhga {max_uses}/{max_uses} marta kirib bo'lgansiz.", max_uses=max_uses), None

        ttl_min = max(5, int(test.telegram_link_ttl_minutes or 60))
        expires_at = timezone.now() + timedelta(minutes=ttl_min)
        attempt_no = approved_count + 1

        ok, link_or_err = creator(
            test.telegram_group_id.strip(),
            name=f"u{student.id}_t{test.id}_n{attempt_no}",
            expire_timestamp=int(expires_at.timestamp()),
        )
        if not ok:
            return False, _("Telegram havola yaratib bo'lmadi: {link_or_err}", link_or_err=link_or_err), None

        invite = FinalExamInvite.objects.create(
            test=test,
            student=student,
            attempt=passed_attempt,
            invite_link=link_or_err,
            attempt_number=attempt_no,
            status=FinalExamInvite.ACTIVE,
            expires_at=expires_at,
        )
        log(
            None,
            "final_exam_invite_issued",
            f"Yopiq guruh havolasi yaratildi: {student.display_name} -> {test.title} ({attempt_no}/{max_uses})",
        )
        return True, _("Shaxsiy havola yaratildi ({attempt_no}/{max_uses}). Faqat sizning Telegram akkauntingiz kira oladi!", attempt_no=attempt_no, max_uses=max_uses), invite


def handle_join_request(
    chat_id: str | int,
    telegram_user_id: int,
    invite_link_url: str,
    *,
    approver=None,
    decliner=None,
    revoker=None,
) -> tuple[bool, FinalExamInvite | None, str]:
    """Verify Telegram chat_join_request against FinalExamInvite.

    Blocks any forwarded/shared link attempt where telegram_user_id != invite.student.telegram_id.
    """
    approve_fn = approver or approve_join_request
    decline_fn = decliner or decline_join_request
    revoke_fn = revoker or revoke_invite_link

    invite = (
        FinalExamInvite.objects.select_related("test", "student")
        .filter(invite_link=invite_link_url)
        .first()
    )
    if not invite:
        return False, None, "not_managed"

    if str(invite.test.telegram_group_id).strip() != str(chat_id).strip():
        decline_fn(chat_id, telegram_user_id)
        return False, invite, "wrong_chat"

    now = timezone.now()
    if invite.status != FinalExamInvite.ACTIVE or invite.expires_at <= now:
        if invite.status == FinalExamInvite.ACTIVE and invite.expires_at <= now:
            invite.status = FinalExamInvite.EXPIRED
            invite.save(update_fields=["status"])
        decline_fn(chat_id, telegram_user_id)
        return False, invite, "expired_or_used"

    # Anti-share check: ONLY the owner student's Telegram ID is allowed!
    if invite.student.telegram_id != int(telegram_user_id):
        FinalExamInvite.objects.filter(pk=invite.pk).update(
            blocked_attempts=invite.blocked_attempts + 1
        )
        decline_fn(chat_id, telegram_user_id)
        log(
            None,
            "final_exam_invite_blocked",
            f"BEGONA KIRISH BLOKLANDI: tg_id={telegram_user_id} {invite.student.display_name} "
            f"havolasi orqali {invite.test.title} yopiq guruhiga kirmoqchi bo'ldi.",
        )
        return False, invite, "unauthorized_user"

    # Authorized student! Approve join request and immediately revoke the link.
    ok, _res = approve_fn(chat_id, telegram_user_id)
    if not ok:
        return False, invite, "approve_failed"

    revoke_fn(chat_id, invite.invite_link)
    invite.status = FinalExamInvite.APPROVED
    invite.claimed_by_telegram_id = int(telegram_user_id)
    invite.used_at = now
    invite.save(update_fields=["status", "claimed_by_telegram_id", "used_at"])
    log(
        None,
        "final_exam_invite_approved",
        f"Yopiq guruhga kirish tasdiqlandi: {invite.student.display_name} (tg_id={telegram_user_id}) — {invite.test.title}",
    )
    return True, invite, "approved"
