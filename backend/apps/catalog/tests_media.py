"""
Uploaded files (coin icons) must be served from /media/ in production too.
Without the route in config/urls.py they return 404 once DEBUG is off.
"""
import tempfile
from pathlib import Path

from django.test import TestCase, override_settings


class MediaServingTests(TestCase):
    def test_uploaded_icon_is_served(self):
        with tempfile.TemporaryDirectory() as tmp:
            icons = Path(tmp) / "catalog" / "icons"
            icons.mkdir(parents=True)
            (icons / "newcoin.png").write_bytes(b"PNGDATA")
            with override_settings(MEDIA_ROOT=tmp, DEBUG=False):
                response = self.client.get("/media/catalog/icons/newcoin.png", secure=True)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(b"".join(response.streaming_content), b"PNGDATA")
                self.assertIn("max-age", response["Cache-Control"])

    def test_missing_file_is_404(self):
        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(MEDIA_ROOT=tmp, DEBUG=False):
                response = self.client.get("/media/catalog/icons/nope.png", secure=True)
                self.assertEqual(response.status_code, 404)

    def test_cannot_escape_the_media_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            with override_settings(MEDIA_ROOT=tmp, DEBUG=False):
                for path in ("/media/../manage.py", "/media/..%2fmanage.py", "/media/catalog/../../config/settings.py"):
                    response = self.client.get(path, secure=True)
                    self.assertIn(response.status_code, (301, 400, 404))
