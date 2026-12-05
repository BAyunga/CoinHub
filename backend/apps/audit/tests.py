"""
Audit log tests: who can see it, what it records, and that it cannot be tampered with.
"""
from datetime import timedelta
from io import StringIO

from django.contrib.auth.models import Group, Permission, User
from django.core.management import call_command
from django.db.models.fields.files import FieldFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.catalog.models import CoinType
from apps.core.constants import ORDER_PAID
from apps.orders.models import Order


def grant(user, codename, app_label=None):
    perm = Permission.objects.get(codename=codename, **({"content_type__app_label": app_label} if app_label else {}))
    user.user_permissions.add(perm)


class AuditTestBase(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.root = User.objects.create_superuser("root", "root@x.test", "pw-root-1")
        cls.auditor = User.objects.create_user("auditor", password="pw-aud-1", is_staff=True)
        grant(cls.auditor, "view_auditlog")
        cls.staff = User.objects.create_user("staffer", password="pw-stf-1", is_staff=True)
        grant(cls.staff, "change_cointype")
        grant(cls.staff, "view_cointype")
        cls.coin = CoinType.objects.get(slug="mashi")

    def login(self, user):
        self.client.force_login(user)
        AuditLog.objects.all().delete()   # forget the sign-in entry, keep each test focused

    def coin_form_data(self, coin):
        """The values the admin change form for `coin` would submit as it is today."""
        url = reverse("admin:catalog_cointype_change", args=[coin.pk])
        form = self.client.get(url).context["adminform"].form
        data = {}
        for name, value in form.initial.items():
            if isinstance(value, FieldFile) or value is None:
                continue                      # no file chosen -> the browser sends nothing
            if value is False:
                continue                      # an unticked box is not sent
            data[name] = value
        return url, data

    def post_coin_change(self, coin, **overrides):
        url, data = self.coin_form_data(coin)
        data.update(overrides)
        return self.client.post(url, data)


class PermissionTests(AuditTestBase):
    url = "/admin/audit/auditlog/"

    def test_who_can_open_the_activity_log(self):
        self.client.force_login(self.auditor)
        self.assertEqual(self.client.get(self.url).status_code, 200)
        self.client.force_login(self.root)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_staff_without_the_permission_cannot_open_it(self):
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.url).status_code, 403)

    def test_anonymous_is_sent_to_login(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    def test_sidebar_link_only_for_permitted_users(self):
        self.client.force_login(self.auditor)
        self.assertContains(self.client.get("/admin/"), "/admin/audit/auditlog/")
        self.client.force_login(self.staff)
        self.assertNotContains(self.client.get("/admin/"), "/admin/audit/auditlog/")

    def test_nobody_can_add_change_or_delete_entries(self):
        entry = AuditLog.objects.create(action="action", summary="x")
        self.client.force_login(self.root)   # even a superuser
        self.assertEqual(self.client.get("/admin/audit/auditlog/add/").status_code, 403)
        self.assertEqual(self.client.post(f"/admin/audit/auditlog/{entry.pk}/change/", {"summary": "y"}).status_code, 403)
        self.assertEqual(self.client.post(f"/admin/audit/auditlog/{entry.pk}/delete/", {"post": "yes"}).status_code, 403)
        entry.refresh_from_db()
        self.assertEqual(entry.summary, "x")

    def test_only_the_view_permission_exists(self):
        codenames = set(Permission.objects.filter(content_type__app_label="audit").values_list("codename", flat=True))
        self.assertEqual(codenames, {"view_auditlog"})

    def test_a_group_can_carry_the_permission(self):
        group = Group.objects.create(name="Auditors")
        group.permissions.add(Permission.objects.get(codename="view_auditlog"))
        member = User.objects.create_user("member", password="pw-mem-1", is_staff=True)
        member.groups.add(group)
        self.client.force_login(member)
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_detail_page_shows_the_before_and_after_table(self):
        entry = AuditLog.objects.create(
            action="update", actor_username="root", summary="Changed coin",
            changes={"step_price_kes": {"old": 21, "new": 24}},
        )
        self.client.force_login(self.auditor)
        response = self.client.get(f"/admin/audit/auditlog/{entry.pk}/change/")
        self.assertContains(response, "Step price kes")
        self.assertContains(response, ">21<")
        self.assertContains(response, ">24<")


class DisplayTests(AuditTestBase):
    def test_values_are_escaped_on_the_list_and_detail_pages(self):
        evil = "<script>alert(1)</script>"
        entry = AuditLog.objects.create(
            action="update", actor_username="root", target_label="Coin type", object_repr=evil,
            summary=f"Changed {evil}", changes={"name": {"old": evil, "new": "<b>x</b>"}},
        )
        self.client.force_login(self.auditor)
        for url in ("/admin/audit/auditlog/", f"/admin/audit/auditlog/{entry.pk}/change/"):
            body = self.client.get(url).content.decode()
            self.assertNotIn(evil, body)
            self.assertNotIn("<b>x</b>", body)
            self.assertIn("&lt;script&gt;", body)

    def test_list_shows_who_what_and_when(self):
        AuditLog.objects.create(action="update", actor_username="root", target_label="Coin Type",
                                object_repr="Mashi", summary="Changed coin type 'Mashi': Step price kes 21 -> 24",
                                ip_address="41.90.1.2")
        self.client.force_login(self.auditor)
        body = self.client.get("/admin/audit/auditlog/").content.decode()
        for expected in ("root", "Changed", "Coin Type: Mashi", "Step price kes 21 -&gt; 24", "41.90.1.2"):
            self.assertIn(expected, body)

    def test_filters_and_search_work(self):
        AuditLog.objects.create(action="update", actor_username="alice", summary="alice changed a price")
        AuditLog.objects.create(action="delete", actor_username="bob", summary="bob deleted a coin")
        self.client.force_login(self.auditor)
        body = self.client.get("/admin/audit/auditlog/?action=delete").content.decode()
        self.assertIn("bob deleted a coin", body)
        self.assertNotIn("alice changed a price", body)
        body = self.client.get("/admin/audit/auditlog/?q=alice").content.decode()
        self.assertIn("alice changed a price", body)
        self.assertNotIn("bob deleted a coin", body)


class WhatIsRecordedTests(AuditTestBase):
    def test_price_change_records_old_and_new_values(self):
        self.login(self.root)
        response = self.post_coin_change(self.coin, step_price_kes=24)
        self.assertEqual(response.status_code, 302)
        entry = AuditLog.objects.get(action="update")
        self.assertEqual(entry.actor, self.root)
        self.assertEqual(entry.actor_username, "root")
        self.assertEqual(entry.target_type, "catalog.cointype")
        self.assertEqual(entry.object_repr, "Mashi")
        self.assertEqual(entry.changes, {"step_price_kes": {"old": 21, "new": 24}})
        self.assertIn("Step price kes 21 -> 24", entry.summary)
        self.assertEqual(entry.ip_address, "127.0.0.1")
        self.assertTrue(entry.path.startswith("/admin/catalog/cointype/"))

    def test_non_superuser_edit_is_attributed_to_them(self):
        self.login(self.staff)
        self.post_coin_change(self.coin, step_price_kes=22)
        entry = AuditLog.objects.get(action="update")
        self.assertEqual(entry.actor, self.staff)
        self.assertEqual(entry.changes["step_price_kes"], {"old": 21, "new": 22})

    def test_saving_without_changes_is_not_logged(self):
        self.login(self.root)
        self.post_coin_change(self.coin)
        self.assertFalse(AuditLog.objects.filter(action="update").exists())

    def test_forwarded_address_is_used_behind_the_proxy(self):
        self.login(self.root)
        url, data = self.coin_form_data(self.coin)
        data["step_price_kes"] = 25
        self.client.post(url, data, HTTP_X_FORWARDED_FOR="41.90.1.2, 10.0.0.1")
        self.assertEqual(AuditLog.objects.get(action="update").ip_address, "41.90.1.2")

    def test_garbage_in_the_forwarded_header_does_not_break_logging(self):
        self.login(self.root)
        url, data = self.coin_form_data(self.coin)
        data["step_price_kes"] = 26
        self.client.post(url, data, HTTP_X_FORWARDED_FOR="not-an-ip")
        self.assertEqual(AuditLog.objects.get(action="update").ip_address, "127.0.0.1")

    def test_hide_and_show_actions_are_logged_per_coin(self):
        self.login(self.root)
        changelist = reverse("admin:catalog_cointype_changelist")
        ids = [str(self.coin.pk)]
        self.client.post(changelist, {"action": "deactivate_selected", "_selected_action": ids})
        entry = AuditLog.objects.get(action="action")
        self.assertEqual(entry.changes, {"active": {"old": True, "new": False}})
        self.assertIn("Hid coin 'Mashi'", entry.summary)
        self.client.post(changelist, {"action": "activate_selected", "_selected_action": ids})
        self.assertEqual(AuditLog.objects.filter(action="action").count(), 2)

    def test_hiding_an_already_hidden_coin_logs_nothing(self):
        CoinType.objects.filter(pk=self.coin.pk).update(active=False)
        self.login(self.root)
        self.client.post(reverse("admin:catalog_cointype_changelist"),
                         {"action": "deactivate_selected", "_selected_action": [str(self.coin.pk)]})
        self.assertFalse(AuditLog.objects.filter(action="action").exists())

    def test_deleting_a_coin_is_logged_with_its_old_values(self):
        coin = CoinType.objects.create(name="Temp", slug="temp", min_coins=1000, step_coins=1000, step_price_kes=15)
        self.login(self.root)
        self.client.post(reverse("admin:catalog_cointype_delete", args=[coin.pk]), {"post": "yes"})
        entry = AuditLog.objects.get(action="delete")
        self.assertEqual(entry.object_repr, "Temp")
        self.assertEqual(entry.changes["step_price_kes"], {"old": 15, "new": None})
        self.assertFalse(CoinType.objects.filter(pk=coin.pk).exists())

    def test_ship_coins_button_is_logged(self):
        order = Order.objects.create(
            reference="CH0112260099", coin_type=self.coin, app_user_id="123", phone_number="254712345678",
            coins_requested=600000, amount_paid=63, status=ORDER_PAID,
        )
        self.login(self.root)
        self.client.get(reverse("admin:order-mark-loaded", args=[order.pk]))
        entry = AuditLog.objects.get(action="action")
        self.assertIn("Shipped coins for order CH0112260099", entry.summary)
        self.assertEqual(entry.changes["status"], {"old": "paid", "new": "loaded"})
        self.assertEqual(entry.actor, self.root)

    def test_group_permission_change_is_logged(self):
        group = Group.objects.create(name="Staff")
        self.login(self.root)
        perm = Permission.objects.get(codename="view_cointype")
        self.client.post(reverse("admin:auth_group_change", args=[group.pk]),
                         {"name": "Staff", "permissions": [perm.pk]})
        entry = AuditLog.objects.get(action="update", target_type="auth.group")
        self.assertEqual(entry.changes["permissions"]["old"], [])
        self.assertEqual(len(entry.changes["permissions"]["new"]), 1)
        self.assertIn("view coin type", entry.changes["permissions"]["new"][0].lower())

    def test_new_staff_account_is_logged_without_any_password_data(self):
        self.login(self.root)
        self.client.post(reverse("admin:auth_user_add"), {
            "username": "newstaff", "password1": "Sup3r-Secret-pw!", "password2": "Sup3r-Secret-pw!",
        })
        entry = AuditLog.objects.get(action="create", target_type="auth.user")
        self.assertEqual(entry.object_repr, "newstaff")
        self.assertNotIn("password", entry.changes)
        self.assertNotIn("Sup3r-Secret", str(entry.changes) + entry.summary)

    def test_password_change_is_logged_without_the_hash(self):
        self.login(self.root)
        target = self.staff
        self.client.post(reverse("admin:auth_user_password_change", args=[target.pk]),
                         {"password1": "An0ther-Secret-pw!", "password2": "An0ther-Secret-pw!"})
        entry = AuditLog.objects.get(action="update", target_type="auth.user")
        self.assertEqual(entry.changes, {})
        self.assertIn("password", entry.summary.lower())
        self.assertNotIn("An0ther", entry.summary)
        self.assertNotIn("pbkdf2", entry.summary)


class SignInTests(AuditTestBase):
    def test_sign_in_and_sign_out_are_logged(self):
        self.client.login(username="root", password="pw-root-1")
        self.assertTrue(AuditLog.objects.filter(action="login", actor=self.root).exists())
        self.client.logout()
        self.assertTrue(AuditLog.objects.filter(action="logout", actor=self.root).exists())

    def test_failed_sign_in_is_logged_once_per_minute(self):
        for _ in range(3):
            self.client.post("/admin/login/", {"username": "root", "password": "wrong"})
        entries = AuditLog.objects.filter(action="login_failed")
        self.assertEqual(entries.count(), 1)
        entry = entries.get()
        self.assertEqual(entry.actor_username, "root")
        self.assertIsNone(entry.actor)
        self.assertNotIn("wrong", entry.summary + str(entry.changes))
        AuditLog.objects.filter(pk=entry.pk).update(timestamp=timezone.now() - timedelta(minutes=2))
        self.client.post("/admin/login/", {"username": "root", "password": "wrong"})
        self.assertEqual(AuditLog.objects.filter(action="login_failed").count(), 2)


class IntegrityTests(AuditTestBase):
    def test_entries_cannot_be_changed_or_deleted_through_the_model(self):
        entry = AuditLog.objects.create(action="action", summary="original")
        entry.summary = "tampered"
        with self.assertRaises(ValueError):
            entry.save()
        with self.assertRaises(ValueError):
            entry.delete()
        entry.refresh_from_db()
        self.assertEqual(entry.summary, "original")

    def test_a_user_can_be_deleted_and_the_name_stays_in_the_log(self):
        temp = User.objects.create_user("temp", password="pw-tmp-1")
        entry = AuditLog.objects.create(action="action", actor=temp, actor_username="temp", summary="did something")
        temp.delete()
        entry.refresh_from_db()
        self.assertIsNone(entry.actor)
        self.assertEqual(entry.actor_username, "temp")

    def test_a_logging_failure_never_breaks_the_admin_action(self):
        from unittest import mock
        self.login(self.root)
        with mock.patch("apps.audit.utils.AuditLog.objects.create", side_effect=RuntimeError("db down")):
            with self.assertLogs("apps.audit.utils", level="ERROR"):
                response = self.post_coin_change(self.coin, step_price_kes=27)
        self.assertEqual(response.status_code, 302)
        self.coin.refresh_from_db()
        self.assertEqual(self.coin.step_price_kes, 27)

    def test_prune_command_removes_only_old_entries(self):
        old = AuditLog.objects.create(action="action", summary="old")
        AuditLog.objects.filter(pk=old.pk).update(timestamp=timezone.now() - timedelta(days=800))
        AuditLog.objects.create(action="action", summary="recent")
        out = StringIO()
        call_command("prune_auditlog", "--days", "730", "--dry-run", stdout=out)
        self.assertEqual(AuditLog.objects.count(), 2)
        call_command("prune_auditlog", "--days", "730", stdout=out)
        self.assertEqual(list(AuditLog.objects.values_list("summary", flat=True)), ["recent"])
