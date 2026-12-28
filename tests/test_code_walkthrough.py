"""Tests for code-walkthrough. Each runs the real generator on a tiny project and reads the page it wrote."""
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parent.parent / "code-walkthrough"
BUILD = Path(os.getenv("BUILD", SKILL / "scripts" / "build.py"))


def run(files, config, scenario_extra="", env=None, relative=False):
    """Writes a project to a temporary folder, builds its page and returns (data, page text, output)."""
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "project"
        for name, text in files.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(textwrap.dedent(text))
        base = {"title": "t", "command": "python app.py", "entry": "app.py", "numbering": "trace", "out": "page.html"}
        (root / "scenario.py").write_text(f"CONFIG = {dict(base, **config)!r}\n" + textwrap.dedent(scenario_extra))
        script = os.path.relpath(BUILD, root) if relative else str(BUILD)
        extra = {k: v.replace("{root}", str(root)) for k, v in (env or {}).items()}
        done = subprocess.run([sys.executable, "-B", script, "scenario.py"], cwd=root, capture_output=True, text=True,
                              env={**os.environ, **extra}, timeout=120)
        assert done.returncode == 0, done.stdout + done.stderr
        page = (root / "page.html").read_text()
        found = re.search(r"const (?:D|S) = (.*?);\nconst", page, re.S)
        return json.loads(found.group(1).replace("<\\/", "</")), page, done.stdout


def named(data, name):
    """The steps with this name."""
    return [s for s in data["steps"] if s["name"] == name]


SAME_NAMES = {"app.py": '''
    import functools


    class Cat:
        def speak(self):
            return "meow"


    class Dog:
        @functools.lru_cache
        def speak(self):
            return "woof"


    def first():
        def helper():
            return 1
        return helper()


    def second():
        def helper():
            return 2
        return helper()


    def never_called():
        return 0


    def main():
        Dog().speak()
        first()
        second()


    if __name__ == "__main__":
        main()
    '''}


class SameNames(unittest.TestCase):
    """The page must show the code that ran, not another function with the same name."""

    def test_the_method_that_ran_is_the_one_shown(self):
        data, _, _ = run(SAME_NAMES, {})
        speak = [s for s in data["steps"] if s["name"].endswith("speak")]
        self.assertEqual(["Dog.speak"], [s["name"] for s in speak])
        self.assertIn('return "woof"', speak[0]["code"][-1])

    def test_two_nested_helpers_stay_apart(self):
        data, _, _ = run(SAME_NAMES, {})
        self.assertEqual(["return 1", "return 2"], [s["code"][-1].strip() for s in named(data, "helper")])

    def test_numbered_comments_mode(self):
        files = {"app.py": '''
            class Cat:
                # ① Cat speaks
                def speak(self):
                    return "meow"


            class Dog:
                # ② Dog speaks
                def speak(self):
                    return "woof"


            if __name__ == "__main__":
                Dog().speak()
            '''}
        data, _, _ = run(files, {"numbering": "comments"})
        self.assertEqual(["②"], [s["label"] for s in data["steps"]])

    def test_what_did_not_run_is_listed(self):
        data, _, _ = run(SAME_NAMES, {})
        never = data["notrun"]["Functions that did not run"]
        self.assertIn("app.py: never_called()", never)
        self.assertIn("app.py: Cat.speak()", never)


class Secrets(unittest.TestCase):
    """Keys must not reach the page, from the code, the environment or the data."""

    def test_secrets_are_hidden_everywhere(self):
        files = {"app.py": '''
            import os

            API_KEY = "plain-literal-secret-value"


            def connect(api_key, header, other):
                return {"token": other}


            def main():
                connect(API_KEY, os.environ["MY_SECRET"], "sk-abcdefghijklmnopqrstuvwx")


            if __name__ == "__main__":
                main()
            '''}
        _, page, out = run(files, {"values": True}, env={"MY_SECRET": "environment-secret-value"})
        for secret in ("plain-literal-secret-value", "environment-secret-value", "sk-abcdefghijklmnopqrstuvwx"):
            self.assertNotIn(secret, page)
            self.assertNotIn(secret, out)
        self.assertIn("Secrets hidden:", out)

    def test_a_pattern_named_token_is_left_alone(self):
        files = {"app.py": '''
            TOKEN = r"[A-Z][A-Z0-9_-]{6,}"

            if __name__ == "__main__":
                print(TOKEN)
            '''}
        _, page, _ = run(files, {})
        self.assertNotIn("<hidden>", page.split("const D = ")[1].split("\nconst")[0].replace("\\u003c", "<"))


FAKE_MODEL = '''
class Model:
    def stream(self, prompt):
        yield "hel"
        yield "lo"

    def invoke(self, prompt):
        return "rewritten: " + prompt
'''

USES_MODEL = {"app.py": '''
    from fakemodel import Model


    def ask(question):
        if question == "second":
            return Model().invoke(question)
        return "".join(Model().stream(question))


    def main():
        ask("first")
        ask("second")


    if __name__ == "__main__":
        main()
    ''', "../lib/fakemodel.py": FAKE_MODEL}

SERVICE = {"name": "Fake model", "short": "LLM", "sub": "test", "colour": "#000000", "path": "fakemodel.py",
           "functions": ["stream", "invoke"], "returns": ["stream", "invoke"]}


class Services(unittest.TestCase):
    """Calls into a library get their own lane, with what went out and what came back."""

    def setUp(self):
        self.data, _, _ = run(USES_MODEL, {"values": True, "services": [SERVICE]},
                              env={"PYTHONPATH": "{root}/../lib"}, relative=True)
        self.steps = {s["label"]: s for s in self.data["steps"]}

    def test_call_and_reply_steps(self):
        self.assertEqual(["LLM1", "LLM1 back", "LLM2", "LLM2 back"], [k for k in self.steps if k.startswith("LLM")])
        self.assertIn(["prompt", "'first'"], self.steps["LLM1"]["calls"][0]["args"])

    def test_stream_pieces_are_joined(self):
        self.assertIn("'hello'", self.steps["LLM1 back"]["calls"][0]["result"])

    def test_later_calls_keep_their_data(self):
        ask = named(self.data, "ask")[0]
        self.assertEqual(["[['question', \"'first'\"]]", "[['question', \"'second'\"]]"],
                         [str(c["args"]) for c in ask["calls"]])
        self.assertEqual("'rewritten: second'", ask["calls"][1]["result"])

    def test_a_relative_script_path_does_not_add_the_generator_as_a_caller(self):
        self.assertIsNone(self.data["steps"][0]["caller"])

    def test_values_are_off_unless_asked(self):
        data, _, _ = run(USES_MODEL, {"services": [SERVICE]}, env={"PYTHONPATH": "{root}/../lib"})
        self.assertEqual([], [c for s in data["steps"] for c in s["calls"]])


if __name__ == "__main__":
    unittest.main()
