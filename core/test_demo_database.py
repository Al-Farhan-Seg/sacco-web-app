"""Guards on the committed demonstration database (opened read-only)."""

import re
import sqlite3
from pathlib import Path

from django.test import SimpleTestCase

DB = Path(__file__).resolve().parent.parent / "db.sqlite3"


class CommittedDemoDatabaseTests(SimpleTestCase):
    def setUp(self):
        self.db = sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True)
        self.addCleanup(self.db.close)

    def count(self, table):
        return self.db.execute(f"select count(*) from {table}").fetchone()[0]

    def test_demo_database_is_still_populated(self):
        expected = {
            "members_member": 113, "staff_staff": 12, "accounts_account": 173,
            "savings_saving": 820, "loans_loan": 60, "loans_loanpayment": 180,
            "withdrawals_withdrawal": 14,
        }
        for table, n in expected.items():
            self.assertEqual(self.count(table), n, table)

    def test_member_contact_details_are_synthetic(self):
        for contact, email in self.db.execute("select contact, email from members_member"):
            self.assertRegex(contact, r"^07000\d{5}$")
            self.assertTrue(email.endswith("@example.com"), email)

    def test_staff_contact_details_are_not_real_looking_emails(self):
        # Staff rows carry no email column; their names come from the seed pools.
        columns = [r[1] for r in self.db.execute("pragma table_info(staff_staff)")]
        self.assertNotIn("email", columns)

    def test_no_stored_sessions(self):
        self.assertEqual(self.count("django_session"), 0)

    def test_no_personal_accounts_beyond_the_demo_admin(self):
        users = self.db.execute("select username, email from auth_user").fetchall()
        self.assertEqual([u for u, _ in users], ["admin"])
        self.assertEqual(users[0][1], "")

    def test_foreign_keys_and_integrity(self):
        self.assertEqual(self.db.execute("pragma integrity_check").fetchone()[0], "ok")
        self.assertEqual(self.db.execute("pragma foreign_key_check").fetchall(), [])

    def test_no_email_outside_example_domain(self):
        pattern = re.compile(rb"[A-Za-z0-9._%+-]+@(?!example\.com)[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
        self.assertIsNone(pattern.search(DB.read_bytes()))


class DemoCredentialsTests(SimpleTestCase):
    """The credentials printed on the login page must work against the committed database."""

    def test_displayed_credentials_authenticate(self):
        from django.contrib.auth.hashers import check_password

        html = (DB.parent / "templates/registration/login.html").read_text(encoding="utf-8")
        username = re.search(r"<dt>Username</dt><dd>([^<]+)</dd>", html).group(1)
        password = re.search(r"<dt>Password</dt><dd>([^<]+)</dd>", html).group(1)
        db = sqlite3.connect(f"{DB.as_uri()}?mode=ro", uri=True)
        self.addCleanup(db.close)
        row = db.execute(
            "select password, is_active, is_superuser from auth_user where username=?", (username,)
        ).fetchone()
        self.assertIsNotNone(row)
        self.assertTrue(check_password(password, row[0]))
        self.assertTrue(row[1])

    def test_readme_shows_the_same_credentials(self):
        readme = (DB.parent / "README.md").read_text(encoding="utf-8")
        self.assertIn("`admin`", readme)
        self.assertIn("`admin123`", readme)
        self.assertNotIn("admin12345", readme)
