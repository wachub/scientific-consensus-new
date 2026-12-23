"""Transport credential checks for the optional TLS clients."""
import unittest
from scripts.client_auth import validate_base, NoRedirect


class ClientAuthTests(unittest.TestCase):
    def test_validate_origin(self):
        for value in ("http://127.0.0.1:8000", "http://localhost:8443/",
                      "http://[::1]:8000", "https://example.org", "https://localhost:8443"):
            self.assertEqual(validate_base(value), value.rstrip("/"))
        for value in ("http://example.org", "http://localhost:80@evil.example",
                      "https://user@server.example", "https://server.example?token=foo",
                      "https://server.example/path", "https://server.example:99999",
                      "https://server.example#fragment", "https://server.example\n"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                validate_base(value)

    def test_redirects_rejected(self):
        self.assertIsNone(NoRedirect().redirect_request(
            None,None,302,"redirect",{},"http://remote.example/"))
