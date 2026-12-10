import os
import unittest
from unittest.mock import patch, MagicMock
from urllib.error import HTTPError
from us_sniper.provider_check import check

class ProviderCheckTests(unittest.TestCase):
    def test_missing(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(check("TEST_KEY", "https://example.com"), "MISSING")

    def test_success(self):
        opener = MagicMock()
        opener.return_value.__enter__.return_value.status = 200
        with patch.dict(os.environ, {"TEST_KEY": "fake-test-only"}):
            self.assertEqual(check("TEST_KEY", "https://example.com", opener), "200")

    def test_denied(self):
        opener = MagicMock(side_effect=HTTPError("https://example.com", 401, "denied", {}, None))
        with patch.dict(os.environ, {"TEST_KEY": "fake-test-only"}):
            self.assertEqual(check("TEST_KEY", "https://example.com", opener), "401")
