"""Тесттер: python manage.py test"""
from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from accounts.models import Profile
from .models import Category, Ticket


class BaseSetup(TestCase):
    def setUp(self):
        self.emp = User.objects.create_user("emp", password="Pass12345!")
        self.other_emp = User.objects.create_user("emp2", password="Pass12345!")
        self.it1 = User.objects.create_user("it1", password="Pass12345!")
        self.it2 = User.objects.create_user("it2", password="Pass12345!")
        for u in (self.it1, self.it2):
            u.profile.role = Profile.Role.SPECIALIST
            u.profile.save()
        self.cat = Category.objects.create(name="Принтер")
        self.ticket = Ticket.objects.create(
            title="Принтер істемейді", description="Принтер мүлдем басып шығармайды",
            category=self.cat, created_by=self.emp,
        )

    def close(self, user, resolution):
        self.client.force_login(user)
        return self.client.post(reverse("tickets:close", args=[self.ticket.pk]),
                                {"resolution": resolution}, follow=True)


class BusinessRuleTests(BaseSetup):
    """№31 бизнес-ереже: өтінімді жабу үшін жауапты маман шешім сипаттамасын енгізеді."""

    def test_cannot_close_without_resolution(self):
        self.ticket.assigned_to = self.it1
        self.ticket.save()
        r = self.close(self.it1, "")
        self.ticket.refresh_from_db()
        self.assertNotEqual(self.ticket.status, Ticket.Status.CLOSED)
        self.assertContains(r, "шешім сипаттамасын енгізіңіз")

    def test_cannot_close_if_not_assigned_specialist(self):
        self.ticket.assigned_to = self.it1
        self.ticket.save()
        r = self.close(self.it2, "Картридж ауыстырылды, принтер жұмыс істейді")
        self.ticket.refresh_from_db()
        self.assertNotEqual(self.ticket.status, Ticket.Status.CLOSED)
        self.assertContains(r, "тек жауапты маман")

    def test_cannot_close_unassigned(self):
        r = self.close(self.it1, "Картридж ауыстырылды, принтер жұмыс істейді")
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.NEW)
        self.assertContains(r, "жауапты маман тағайындалмаған")

    def test_responsible_specialist_closes_with_resolution(self):
        self.ticket.assigned_to = self.it1
        self.ticket.save()
        self.close(self.it1, "Картридж ауыстырылды, принтер жұмыс істейді")
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.CLOSED)
        self.assertIsNotNone(self.ticket.closed_at)
        self.assertTrue(self.ticket.history.filter(action="Өтінім жабылды").exists())


class AccessTests(BaseSetup):
    def test_employee_cannot_close(self):
        self.ticket.assigned_to = self.it1
        self.ticket.save()
        r = self.close(self.emp, "Өзім жөндедім, бәрі жақсы")
        self.assertEqual(r.status_code, 403)

    def test_employee_sees_only_own_tickets(self):
        self.client.force_login(self.other_emp)
        r = self.client.get(reverse("tickets:detail", args=[self.ticket.pk]))
        self.assertEqual(r.status_code, 403)
        r = self.client.get(reverse("tickets:list"))
        self.assertNotContains(r, "Принтер істемейді")

    def test_specialist_sees_all(self):
        self.client.force_login(self.it2)
        r = self.client.get(reverse("tickets:list"))
        self.assertContains(r, "Принтер істемейді")

    def test_anonymous_redirected_to_login(self):
        r = self.client.get(reverse("tickets:list"))
        self.assertRedirects(r, reverse("login") + "?next=" + reverse("tickets:list"))


class CrudTests(BaseSetup):
    def test_create_ticket_validation(self):
        self.client.force_login(self.emp)
        r = self.client.post(reverse("tickets:create"), {
            "title": "ab", "category": self.cat.pk, "priority": "medium", "description": "қысқа"})
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "Тақырып тым қысқа")
        self.assertEqual(Ticket.objects.count(), 1)

    def test_create_ticket_ok_and_auto_assign(self):
        self.cat.default_assignee = self.it1
        self.cat.save()
        self.client.force_login(self.emp)
        self.client.post(reverse("tickets:create"), {
            "title": "Сканер жұмыс істемейді", "category": self.cat.pk, "priority": "high",
            "description": "Сканер компьютерге қосылмайды, драйвер қатесі шығады"})
        t = Ticket.objects.latest("pk")
        self.assertEqual(t.created_by, self.emp)
        self.assertEqual(t.assigned_to, self.it1)
        self.assertIsNotNone(t.due_at)

    def test_cancel_instead_of_delete(self):
        self.client.force_login(self.emp)
        self.client.post(reverse("tickets:cancel", args=[self.ticket.pk]))
        self.ticket.refresh_from_db()
        self.assertEqual(self.ticket.status, Ticket.Status.CANCELLED)

    def test_search_and_filter(self):
        self.client.force_login(self.it1)
        r = self.client.get(reverse("tickets:list"), {"q": "принтер", "status": "new"})
        self.assertContains(r, self.ticket.number)
        r = self.client.get(reverse("tickets:list"), {"q": "жоқ-сөз"})
        self.assertNotContains(r, self.ticket.number)


class AutoAssignTests(BaseSetup):
    """Жаңа өтінім келгенде жауапты маман автоматты тағайындалады."""

    def create(self, category=None):
        self.client.force_login(self.emp)
        return self.client.post(reverse("tickets:create"), {
            "title": "Желі жоқ", "description": "Кабинетте интернет жоқ, кабель тексеріңіз",
            "category": (category or self.cat).pk, "priority": "medium", "location": "204",
        }, follow=True)

    def test_default_assignee_of_category(self):
        self.cat.default_assignee = self.it2
        self.cat.save()
        r = self.create()
        t = Ticket.objects.latest("id")
        self.assertEqual(t.assigned_to, self.it2)
        self.assertContains(r, "маманға тағайындалды")

    def test_least_loaded_specialist(self):
        # it1-де 2 ашық өтінім бар, it2-де 0 - жаңасы it2-ге түседі
        for _ in range(2):
            Ticket.objects.create(title="a", description="b" * 12, category=self.cat,
                                  created_by=self.emp, assigned_to=self.it1)
        self.create()
        self.assertEqual(Ticket.objects.latest("id").assigned_to, self.it2)

    def test_no_specialists_stays_unassigned(self):
        Profile.objects.filter(user__in=[self.it1, self.it2]).update(role=Profile.Role.EMPLOYEE)
        self.create()
        self.assertIsNone(Ticket.objects.latest("id").assigned_to)
