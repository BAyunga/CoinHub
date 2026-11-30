"""
Admin idle timeout: a staff session ends after a period of inactivity, and any admin
activity restarts the timer (SESSION_COOKIE_AGE + SESSION_SAVE_EVERY_REQUEST in settings.py).

SESSION_COOKIE_AGE is shortened to 1 second here so the tests are quick; the project's real
SESSION_SAVE_EVERY_REQUEST setting is left untouched, so these tests also protect it.
"""
import time
from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone


class AdminIdleTimeoutTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.staff = User.objects.create_superuser("idle-admin", "idle@x.test", "pw")

    def test_settings_use_the_idle_timeout(self):
        self.assertEqual(settings.SESSION_COOKIE_AGE, settings.ADMIN_IDLE_TIMEOUT_SECONDS)
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertTrue(settings.SESSION_EXPIRE_AT_BROWSER_CLOSE)

    @override_settings(SESSION_COOKIE_AGE=1)
    def test_idle_session_is_signed_out(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
        time.sleep(1.3)   # idle for longer than the timeout
        response = self.client.get(reverse("admin:index"))
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    @override_settings(SESSION_COOKIE_AGE=1)
    def test_activity_keeps_the_session_alive(self):
        self.client.force_login(self.staff)
        for _ in range(5):                 # 5 x 0.5s = 2.5s in total, longer than the 1s timeout
            self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)
            time.sleep(0.5)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 200)


class ClearSessionsTests(TestCase):
    """`clearsessions` (run by docker/entrypoint.sh) deletes only EXPIRED sessions."""

    def test_only_expired_sessions_are_deleted(self):
        now = timezone.now()
        Session.objects.create(session_key="expired-1", session_data="x", expire_date=now - timedelta(minutes=1))
        Session.objects.create(session_key="expired-2", session_data="x", expire_date=now - timedelta(days=3))
        Session.objects.create(session_key="active-1", session_data="x", expire_date=now + timedelta(minutes=5))

        call_command("clearsessions")

        self.assertEqual(list(Session.objects.values_list("session_key", flat=True)), ["active-1"])
