"""A real browser on the two example pages: every planted fault, and no false alarm."""

import contextlib
import io
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from playwright.sync_api import Error, sync_playwright

from feel_test import pictures
from feel_test.cli import main

EXAMPLES = Path(__file__).parent.parent / "examples"
PLANTED = {
    ("JUMP BY ITSELF", "Late banner"),
    ("DEAD BUTTON", "button#dead"),
    ("SLOW BUTTON", "button#slow"),
    ("FREEZE", "flick"),
    ("CUT, NOT A MOVE", "div#box"),
    ("TINY", "button#tiny"),
    ("COVERED", "button#under"),
}


def browser_is_missing() -> bool:
    try:
        with sync_playwright() as playwright:
            playwright.chromium.launch().close()
    except Error:
        return True
    return False


@unittest.skipIf(browser_is_missing(), "run: playwright install chromium")
class BrowserTest(unittest.TestCase):
    def visit(self, page: str | Path) -> dict:
        with (
            tempfile.TemporaryDirectory() as folder,
            contextlib.redirect_stdout(io.StringIO()) as output,
        ):
            main([str(EXAMPLES / page), "--fast", "--flicks", "4", "--json", "--out", folder])
        return json.loads(output.getvalue())[0]

    def test_every_planted_fault_is_found(self):
        planted = PLANTED | ({("FLASH", "button#flash")} if pictures.available() else set())
        found = self.visit("faults.html")["findings"]
        missed = {
            (kind, what)
            for kind, what in planted
            if not any(f["kind"] == kind and what in f["text"] for f in found)
        }
        self.assertEqual(missed, set())

    def test_clean_page_is_silent(self):
        report = self.visit("clean.html")
        self.assertEqual(report["findings"], [])
        self.assertEqual(report["taps"], 3)  # all three buttons

    def test_a_page_that_does_not_scroll_is_never_called_clean(self):
        with tempfile.TemporaryDirectory() as folder:
            page = Path(folder, "locked.html")
            page.write_text("<body style='height: 3000px; overflow: hidden'><h1>Locked</h1>")
            kinds = [finding["kind"] for finding in self.visit(page)["findings"]]
        self.assertEqual(kinds, ["DID NOT SCROLL"])

    def test_a_page_that_did_not_open_is_never_called_clean(self):
        class Broken(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(500 if self.path == "/error" else 200)
                self.send_header("Content-Type", "text/html")
                self.end_headers()
                self.wfile.write(b"Sorry" if self.path == "/error" else b"<div></div>")

            def log_message(self, *_):
                pass

        server = HTTPServer(("127.0.0.1", 0), Broken)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        site = f"http://127.0.0.1:{server.server_port}"
        with contextlib.redirect_stdout(io.StringIO()) as output:
            code = main([f"{site}/error", f"{site}/empty", "--fast"])
        server.shutdown()
        self.assertEqual(code, 2)
        self.assertIn("NOT TESTED: the site answered with error 500", output.getvalue())
        self.assertIn("NOT TESTED: the page is empty", output.getvalue())


if __name__ == "__main__":
    unittest.main()
