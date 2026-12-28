"""Tests for lesson-page. A good lesson must pass, and a broken one must fail for the right reason."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "lesson-page" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import validate  # noqa: E402


@unittest.skipUnless(validate.find_chrome(), "Chrome or Chromium is needed")
class Lesson(unittest.TestCase):
    """Builds and validates a copy of the toy lesson."""

    def check(self, change=None, *extra):
        """Validates a copy of the toy lesson after change(work folder), and returns the result."""
        with tempfile.TemporaryDirectory() as tmp:
            shop = Path(tmp).resolve() / "toy-shop"
            shutil.copytree(ROOT / "examples" / "toy-shop", shop, ignore=shutil.ignore_patterns("shots", "draft.html"))
            work = shop / "lesson"
            if change:
                change(work)
            subprocess.run([sys.executable, "-B", SCRIPTS / "build.py", work], check=True, capture_output=True)
            return subprocess.run([sys.executable, "-B", SCRIPTS / "validate.py", work, *extra],
                                  capture_output=True, text=True, timeout=600)

    def test_the_toy_lesson_passes(self):
        done = self.check()
        self.assertEqual(0, done.returncode, done.stdout)

    def test_a_claim_must_point_at_a_sentence_on_the_page(self):
        def change(work):
            claims = json.loads((work / "claims.json").read_text())
            claims[0]["on_page"] = "This sentence is nowhere on the page."
            (work / "claims.json").write_text(json.dumps(claims))

        self.assertIn("'on_page' text is not in section", self.check(change).stdout)

    def test_outside_resources_fail(self):
        def change(work):
            body = (work / "body.html").read_text()
            (work / "body.html").write_text('<link href="https://fonts.googleapis.com/css2?family=Inter" rel="stylesheet">' + body)

        self.assertIn("[external]", self.check(change).stdout)

    def test_delivery_needs_a_verdict_for_each_claim(self):
        def change(work):
            (work / "review.json").write_text(json.dumps({"sha": "x", "screenshots": {}, "claims_reread": "x" * 30}))

        done = self.check(change, "--deliver", str(Path(tempfile.gettempdir()) / "never-written.html"))
        self.assertEqual(2, done.returncode, done.stdout)
        self.assertIn("needs verdict 'agrees'", done.stdout)


if __name__ == "__main__":
    unittest.main()
