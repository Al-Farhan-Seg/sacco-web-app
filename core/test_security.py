"""Regression tests for access control, destructive endpoints and money rules."""

from django.contrib.auth.models import User
from django.test import Client, TestCase
from django.urls import reverse

from accounts.models import Account
from loans.models import Loan, LoanPayment
from members.models import Member
from savings.models import Saving
from staff.models import Staff
from withdrawals.models import Withdrawal

LIST_PAGES = [
    "dashboard", "analytics", "member_list", "staff_list", "account_list",
    "saving_list", "withdrawal_list", "loan_list", "payment_list",
]
CRUD_PREFIXES = ["member", "staff", "account", "saving", "withdrawal", "loan", "payment"]


def build_data():
    member = Member.objects.create(
        first_name="Test", last_name="Person", contact="0700000001",
        address="Plot 1, Kampala", email="test.person@example.com", gender="F",
    )
    staff = Staff.objects.create(
        first_name="Test", last_name="Clerk", gender="M", position="Teller",
        role="User", contact="0700000002", address="Plot 2, Kampala",
    )
    account = Account.objects.create(
        member=member, account_number="90001", account_type="Savings",
        opening_balance=10000,
    )
    saving = Saving.objects.create(
        member=member, account=account, staff=staff, payment_method="Cash",
        amount=5000, date="2026-01-01",
    )
    withdrawal = Withdrawal.objects.create(member=member, amount=1000, date="2026-01-02")
    loan = Loan.objects.create(
        member=member, staff=staff, loan_amount=100000,
        payment_period="12 months", payment_amount=10000,
    )
    payment = LoanPayment.objects.create(loan=loan, amount=1000, date="2026-01-03")
    return {
        "member": member, "staff": staff, "account": account, "saving": saving,
        "withdrawal": withdrawal, "loan": loan, "payment": payment,
    }


class AnonymousAccessTests(TestCase):
    """A logged-out visitor can neither read nor change any record."""

    def setUp(self):
        self.data = build_data()

    def test_every_page_redirects_to_login(self):
        urls = [reverse(name) for name in LIST_PAGES]
        for prefix in CRUD_PREFIXES:
            pk = self.data[prefix].pk
            urls += [
                reverse(f"{prefix}_add"),
                reverse(f"{prefix}_edit", args=[pk]),
                reverse(f"{prefix}_delete", args=[pk]),
            ]
        for url in urls:
            for method in (self.client.get, self.client.post):
                response = method(url)
                self.assertEqual(response.status_code, 302, url)
                self.assertTrue(response["Location"].startswith("/login/"), url)

    def test_anonymous_post_cannot_delete_or_edit(self):
        before = {m: obj.__class__.objects.count() for m, obj in self.data.items()}
        for prefix in CRUD_PREFIXES:
            pk = self.data[prefix].pk
            self.client.post(reverse(f"{prefix}_delete", args=[pk]))
            self.client.post(reverse(f"{prefix}_edit", args=[pk]), {"first_name": "Hacked"})
        after = {m: obj.__class__.objects.count() for m, obj in self.data.items()}
        self.assertEqual(before, after)
        self.data["member"].refresh_from_db()
        self.assertEqual(self.data["member"].first_name, "Test")

    def test_anonymous_cannot_create_records(self):
        self.client.post(reverse("member_add"), {
            "first_name": "New", "last_name": "Member", "contact": "0700000009",
            "address": "Somewhere", "email": "new@example.com", "gender": "M",
        })
        self.assertEqual(Member.objects.count(), 1)


class DestructiveEndpointTests(TestCase):
    def setUp(self):
        self.data = build_data()
        self.user = User.objects.create_user("clerk", password="s3cret-pass-77")

    def test_get_never_deletes(self):
        self.client.force_login(self.user)
        for prefix in CRUD_PREFIXES:
            obj = self.data[prefix]
            response = self.client.get(reverse(f"{prefix}_delete", args=[obj.pk]))
            self.assertEqual(response.status_code, 200)
            self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists(), prefix)

    def test_delete_without_csrf_token_is_refused(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        for prefix in CRUD_PREFIXES:
            obj = self.data[prefix]
            response = client.post(reverse(f"{prefix}_delete", args=[obj.pk]))
            self.assertEqual(response.status_code, 403, prefix)
            self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists(), prefix)

    def test_edit_and_create_without_csrf_token_are_refused(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post(reverse("member_edit", args=[self.data["member"].pk]), {"first_name": "X"})
        self.assertEqual(response.status_code, 403)
        response = client.post(reverse("member_add"), {"first_name": "X"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Member.objects.count(), 1)

    def test_logout_requires_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get("/logout/").status_code, 405)
        self.assertIn("_auth_user_id", self.client.session)

    def test_unknown_record_is_404_not_500(self):
        self.client.force_login(self.user)
        for prefix in CRUD_PREFIXES:
            self.assertEqual(self.client.get(reverse(f"{prefix}_edit", args=[99999])).status_code, 404)
            self.assertEqual(self.client.post(reverse(f"{prefix}_delete", args=[99999])).status_code, 404)


class PrivilegeTests(TestCase):
    def test_plain_user_is_refused_by_django_admin(self):
        user = User.objects.create_user("plain", password="s3cret-pass-77")
        self.client.force_login(user)
        response = self.client.get("/admin/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])
        response = self.client.get("/admin/members/member/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/admin/login/", response["Location"])

    def test_plain_user_does_not_see_admin_link(self):
        user = User.objects.create_user("plain", password="s3cret-pass-77")
        self.client.force_login(user)
        self.assertNotContains(self.client.get("/"), 'href="/admin/"')

    def test_sign_up_cannot_grant_staff_or_superuser(self):
        self.client.post(reverse("sign_up"), {
            "username": "sneaky", "first_name": "S", "last_name": "N",
            "email": "sneaky@example.com", "password1": "long-unusual-pass-91",
            "password2": "long-unusual-pass-91", "is_staff": "on", "is_superuser": "on",
        })
        user = User.objects.get(username="sneaky")
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)

    def test_inactive_user_cannot_log_in(self):
        User.objects.create_user("gone", password="s3cret-pass-77", is_active=False)
        self.assertFalse(self.client.login(username="gone", password="s3cret-pass-77"))

    def test_login_ignores_offsite_next_url(self):
        User.objects.create_user("clerk", password="s3cret-pass-77")
        response = self.client.post(
            "/login/", {"username": "clerk", "password": "s3cret-pass-77", "next": "https://evil.example/"}
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/")

    def test_login_page_labels_credentials_as_public_demo(self):
        response = self.client.get("/login/")
        self.assertContains(response, "test-credentials")
        self.assertContains(response, "intentionally shared")
        self.assertContains(response, "fictional")


class FinancialValidationTests(TestCase):
    def setUp(self):
        self.data = build_data()
        self.client.force_login(User.objects.create_user("clerk", password="s3cret-pass-77"))
        self.member = self.data["member"]

    def test_negative_and_zero_amounts_are_rejected(self):
        posts = {
            "saving_add": {"member": self.member.pk, "account": self.data["account"].pk,
                           "staff": self.data["staff"].pk, "payment_method": "Cash", "date": "2026-02-01"},
            "withdrawal_add": {"member": self.member.pk, "date": "2026-02-01"},
            "loan_add": {"member": self.member.pk, "staff": self.data["staff"].pk,
                         "payment_period": "6 months", "payment_amount": 1000},
            "payment_add": {"loan": self.data["loan"].pk, "date": "2026-02-01"},
        }
        field = {"saving_add": "amount", "withdrawal_add": "amount",
                 "loan_add": "loan_amount", "payment_add": "amount"}
        for name, base in posts.items():
            for bad in ("-5", "0"):
                response = self.client.post(reverse(name), {**base, field[name]: bad})
                self.assertEqual(response.status_code, 400, f"{name} accepted {bad}")
        self.assertEqual(Saving.objects.count(), 1)
        self.assertEqual(Withdrawal.objects.count(), 1)
        self.assertEqual(Loan.objects.count(), 1)
        self.assertEqual(LoanPayment.objects.count(), 1)

    def test_saving_must_use_an_account_of_the_same_member(self):
        other = Member.objects.create(
            first_name="Other", last_name="Person", contact="0700000003",
            address="Plot 3", email="other@example.com", gender="M",
        )
        response = self.client.post(reverse("saving_add"), {
            "member": other.pk, "account": self.data["account"].pk,
            "staff": self.data["staff"].pk, "payment_method": "Cash",
            "amount": 1000, "date": "2026-02-01",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Saving.objects.count(), 1)

    def test_overpaying_a_loan_is_rejected(self):
        response = self.client.post(reverse("payment_add"), {
            "loan": self.data["loan"].pk, "amount": 100000, "date": "2026-02-01",
        })
        self.assertEqual(response.status_code, 400)
        self.assertEqual(LoanPayment.objects.count(), 1)
