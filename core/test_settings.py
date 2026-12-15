"""The production-safety rules in core/settings.py, checked in a fresh interpreter."""

import os
import subprocess
import sys
from pathlib import Path

from django.test import SimpleTestCase

BASE_DIR = Path(__file__).resolve().parent.parent
PROBE = (
    "import json; from django.conf import settings as s;"
    "print(json.dumps({'debug': s.DEBUG, 'key_is_dev': s.SECRET_KEY.startswith('django-insecure'),"
    "'hosts': s.ALLOWED_HOSTS, 'csrf': getattr(s, 'CSRF_TRUSTED_ORIGINS', []),"
    "'session_secure': s.SESSION_COOKIE_SECURE, 'csrf_secure': s.CSRF_COOKIE_SECURE,"
    "'proxy': s.SECURE_PROXY_SSL_HEADER}))"
)


def load_settings(**env):
    clean = {
        k: v for k, v in os.environ.items()
        if k not in ("RENDER", "RENDER_EXTERNAL_HOSTNAME", "SECRET_KEY", "DEBUG")
    }
    clean.update(env)
    clean["DJANGO_SETTINGS_MODULE"] = "core.settings"
    return subprocess.run(
        [sys.executable, "-c", PROBE], cwd=BASE_DIR, env=clean,
        capture_output=True, text=True, timeout=60,
    )


class SettingsTests(SimpleTestCase):
    def test_local_development_needs_no_configuration(self):
        import json
        result = load_settings()
        self.assertEqual(result.returncode, 0, result.stderr)
        cfg = json.loads(result.stdout)
        self.assertTrue(cfg["debug"])
        self.assertTrue(cfg["key_is_dev"])
        self.assertEqual(cfg["hosts"], ["localhost", "127.0.0.1"])

    def test_local_debug_can_be_switched_off(self):
        import json
        cfg = json.loads(load_settings(DEBUG="0").stdout)
        self.assertFalse(cfg["debug"])

    def test_render_without_secret_key_refuses_to_start(self):
        for env in ({"RENDER": "true"}, {"RENDER_EXTERNAL_HOSTNAME": "demo.onrender.com"},
                    {"RENDER": "true", "SECRET_KEY": ""}):
            result = load_settings(**env)
            self.assertNotEqual(result.returncode, 0, env)
            self.assertIn("SECRET_KEY", result.stderr)

    def test_render_with_secret_key_is_locked_down(self):
        import json
        result = load_settings(
            RENDER="true", RENDER_EXTERNAL_HOSTNAME="demo.onrender.com",
            SECRET_KEY="a-long-random-value-for-this-test-only-0123456789",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        cfg = json.loads(result.stdout)
        self.assertFalse(cfg["debug"])
        self.assertFalse(cfg["key_is_dev"])
        self.assertIn("demo.onrender.com", cfg["hosts"])
        self.assertEqual(cfg["csrf"], ["https://demo.onrender.com"])
        self.assertTrue(cfg["session_secure"])
        self.assertTrue(cfg["csrf_secure"])
        self.assertEqual(cfg["proxy"], ["HTTP_X_FORWARDED_PROTO", "https"])

    def test_render_forces_debug_off_even_if_requested(self):
        import json
        result = load_settings(RENDER="true", SECRET_KEY="x" * 50, DEBUG="1")
        self.assertFalse(json.loads(result.stdout)["debug"])
