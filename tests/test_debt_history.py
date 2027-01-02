"""Qarz tarixi, filial/fan arxivi va filialsiz menejer qidiruvi."""
from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.services import set_student_links
from courses.models import Course, Group, GroupStudent, PastMembership
from crm.models import Branch, Payment, Subject
from crm.services import debtors, month_bounds
from landing.models import LandingLead


class Base(TestCase):
    def setUp(self):
        self.hq = Branch.objects.create(name="Bosh", city="Andijon", is_headquarters=True)
        self.b = Branch.objects.create(name="Chilonzor", city="Toshkent")
        self.admin = User.objects.create_user(username="boss", password="x", role=User.ROLE_ADMIN)
        self.stu = User.objects.create_user(username="ali", password="x", role=User.ROLE_STUDENT, branch=self.b, first_name="Ali")
        self.g = Group.objects.create(name="A", branch=self.b, monthly_fee=900_000)
        self.g2 = Group.objects.create(name="B", branch=self.b, monthly_fee=500_000)
        self.now = timezone.now()
        self.m = GroupStudent.objects.create(group=self.g, student=self.stu)
        self.joined(self.m, 70)
        self.client.force_login(self.admin)
        self.start, self.end = month_bounds(None)[:2]

    def joined(self, m, days):
        GroupStudent.objects.filter(pk=m.pk).update(joined_at=self.now - timedelta(days=days))

    def debt(self, start=None, end=None, **kw):
        return [(r["group"].name, r["debt"]) for r in debtors(start or self.start, end or self.end, **kw)]

    def members(self, **data):
        return self.client.post(reverse("panel:group_members_update", args=[self.g.pk]), {"student": self.stu.pk, **data})


class DebtHistoryTests(Base):
    def test_debt_stays_after_removal(self):
        self.members(action="remove")
        self.assertFalse(GroupStudent.objects.exists())
        self.assertEqual(self.debt(), [("A", 900_000)])
        prev_end, prev_start = self.start, (self.start - timedelta(days=1)).replace(day=1)
        self.assertEqual(self.debt(prev_start, prev_end), [("A", 900_000)])
        nxt = (self.end + timedelta(days=32)).replace(day=1)
        self.assertEqual(self.debt(self.end, nxt), [])  # chiqqandan keyingi oy uchun qarz yozilmaydi
        r = self.client.get(reverse("panel:crm_debtors"))
        self.assertContains(r, "Ali")

    def test_payment_closes_debt_of_left_student(self):
        self.members(action="remove")
        Payment.objects.create(student=self.stu, group=self.g, amount=400_000, for_month=self.start, branch=self.b)
        self.assertEqual(self.debt(), [("A", 500_000)])
        Payment.objects.create(student=self.stu, group=self.g, amount=0, discount=500_000, for_month=self.start, branch=self.b)
        self.assertEqual(self.debt(), [])

    def test_same_day_mistake_makes_no_debt(self):
        self.joined(self.m, 0)
        self.members(action="remove")
        self.assertFalse(PastMembership.objects.exists())
        self.assertEqual(self.debt(), [])

    def test_move_charges_new_group_once_and_credits_old_payment(self):
        Payment.objects.create(student=self.stu, group=self.g, amount=200_000, for_month=self.start, branch=self.b)
        self.members(action="move", to=self.g2.pk)
        self.assertEqual(self.debt(), [("B", 300_000)])

    def test_edit_form_change_and_rejoin(self):
        set_student_links(self.stu, self.g2, [], self.admin)
        self.assertEqual(self.debt(), [("B", 500_000)])
        set_student_links(self.stu, None, [], self.admin)
        set_student_links(self.stu, self.g, [], self.admin)
        self.assertEqual(self.debt(), [("A", 900_000)])

    def test_archived_group_and_inactive_student_keep_debt(self):
        self.client.post(reverse("panel:group_archive", args=[self.g.pk]))
        self.assertEqual(self.debt(), [("A", 900_000)])
        self.client.post(reverse("panel:student_toggle", args=[self.stu.pk]))
        self.stu.refresh_from_db()
        self.assertIsNotNone(self.stu.deactivated_at)
        rows = debtors(self.start, self.end)
        self.assertTrue(rows[0]["gone"])
        nxt = (self.end + timedelta(days=32)).replace(day=1)
        self.assertEqual(self.debt(self.end, nxt), [])
        self.client.post(reverse("panel:student_toggle", args=[self.stu.pk]))
        self.stu.refresh_from_db()
        self.assertIsNone(self.stu.deactivated_at)

    def test_student_with_history_can_be_deleted(self):
        self.members(action="remove")
        self.stu.delete()
        self.assertFalse(PastMembership.objects.exists())


class ArchiveTests(Base):
    def test_branch_with_data_is_archived_and_restored(self):
        p = Payment.objects.create(student=self.stu, group=self.g, amount=100, for_month=self.start, branch=self.b)
        self.client.post(reverse("panel:crm_branch_delete", args=[self.b.pk]))
        self.b.refresh_from_db(); p.refresh_from_db(); self.stu.refresh_from_db()
        self.assertFalse(self.b.is_active)
        self.assertEqual((p.branch_id, self.stu.branch_id), (self.b.pk, self.b.pk))
        self.assertEqual(self.client.get(reverse("panel:crm_branches")).status_code, 200)
        self.client.post(reverse("panel:crm_branch_restore", args=[self.b.pk]))
        self.b.refresh_from_db()
        self.assertTrue(self.b.is_active)

    def test_empty_branch_deleted_and_hq_protected(self):
        e = Branch.objects.create(name="Bo'sh", city="X")
        self.client.post(reverse("panel:crm_branch_delete", args=[e.pk]))
        self.assertFalse(Branch.objects.filter(pk=e.pk).exists())
        self.client.post(reverse("panel:crm_branch_delete", args=[self.hq.pk]))
        self.hq.refresh_from_db()
        self.assertTrue(self.hq.is_active)

    def test_subject_and_manager(self):
        s = Subject.objects.create(name="Fizika")
        c = Course.objects.create(title="F1", subject=s)
        self.client.post(reverse("panel:crm_subject_delete", args=[s.pk]))
        s.refresh_from_db(); c.refresh_from_db()
        self.assertFalse(s.is_active)
        self.assertEqual(c.subject_id, s.pk)
        mgr = User.objects.create_user(username="mgr", password="x", role=User.ROLE_BRANCH_ADMIN, branch=self.b)
        Payment.objects.create(student=self.stu, amount=1, for_month=self.start, branch=self.b, recorded_by=mgr)
        self.client.post(reverse("panel:crm_branch_admin_delete", args=[mgr.pk]))
        mgr.refresh_from_db()
        self.assertFalse(mgr.is_active)

    def test_branchless_manager_finds_no_leads(self):
        LandingLead.objects.create(name="Maxfiy Mijoz", phone="+998 90 111 22 33", course="X", branch=self.b)
        mgr = User.objects.create_user(username="mgr", password="x", role=User.ROLE_BRANCH_ADMIN)
        url = reverse("panel:global_search") + "?q=Maxfiy"
        self.assertContains(self.client.get(url), "Maxfiy Mijoz")
        self.client.force_login(mgr)
        self.assertNotContains(self.client.get(url), "Maxfiy Mijoz")
