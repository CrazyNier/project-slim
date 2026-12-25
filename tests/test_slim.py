"""Exercise the published helper using only synthetic projects and the Python stdlib."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


HELPER = Path(__file__).resolve().parents[1] / "skills/project-slim/scripts/slim.py"
PYTHON = [sys.executable, "-I", "-B", "-X", "utf8"]

QUOTE = """\
import json
from pathlib import Path
import sys

try:
    quantity = int(sys.argv[1])
    if quantity < 1:
        raise ValueError
except (IndexError, ValueError):
    sys.exit("positive quantity required")

rates = json.loads(Path("rates.json").read_text(encoding="utf-8"))
print(quantity * rates["unit"])
"""


def write_json(path, value):
    path.write_text(json.dumps(value), encoding="utf-8")
    return path


def read_files(root):
    return {f.relative_to(root): f.read_bytes() for f in root.rglob("*") if f.is_file()}


def quote_cases(root):
    cases = {}
    for case, qty, expected in (("normal", "3", "15"), ("boundary", "1", "5"),
                                ("invalid", "0", "positive quantity required")):
        result = subprocess.run(
            [*PYTHON, "quote.py", qty], cwd=root, capture_output=True, encoding="utf-8", timeout=10
        )
        output = [result.returncode, result.stdout.strip(), result.stderr.strip()]
        wanted = [1, "", expected] if case == "invalid" else [0, expected, ""]
        cases[case] = {"status": "pass" if output == wanted else "fail", "observed": output}
    return cases


class ProjectSlimTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix="slim-")
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name).resolve()
        self.source = self.work / "quote 报价"
        self.source.mkdir()
        for name, body in {
            "quote.py": QUOTE,
            "rates.json": '{"unit": 5}',
            ".gitignore": "rates.json\ndebug.log\n.env\n",
            "README.md": "Run python quote.py 3",
            "quote_v1.py": "# Retired flat-rate prototype",
            "debug.log": "Previous run",
            ".env": "EXAMPLE_ONLY=",
        }.items():
            (self.source / name).write_text(body, encoding="utf-8")
        self.rules = [
            {"class": "A", "paths": ["quote.py", "rates.json"], "why": "Runtime and data"},
            {"class": "B", "paths": ["README.md", ".gitignore"], "why": "Usage and tooling"},
            {"class": "C", "paths": ["quote_v1.py"], "why": "Retired prototype"},
            {"class": "D", "paths": ["debug.log"], "why": "Regenerated output"},
        ]
        self.before = read_files(self.source)
        self.inv = self.work / "inventory.json"
        self.plan = write_json(self.work / "plan.json", self.rules)
        self.stats = self.cli("scan", self.source, self.inv)

    def cli(self, *args, code=0):
        proc = subprocess.run(
            [*PYTHON, HELPER, *args], cwd=self.work, capture_output=True, encoding="utf-8", timeout=20
        )
        self.assertEqual(proc.returncode, code, proc.stdout + proc.stderr)
        return json.loads(proc.stdout) if proc.stdout else proc.stderr

    def test_quote_end_to_end(self):
        base, draft, trial, final = (self.work / n for n in ("base", "draft", "trial", "quote-slim"))
        self.assertEqual(self.stats["files"], 6)
        self.assertEqual(self.stats["omitted"], {"sensitive-name": 1})
        self.cli("copy", self.inv, self.plan, base, "--baseline")
        self.assertTrue((base / "quote_v1.py").is_file())
        self.assertFalse((base / ".env").exists())
        before = write_json(self.work / "before.json", quote_cases(base))
        self.cli("copy", self.inv, self.plan, draft)
        frozen = self.work / "frozen.json"
        self.assertEqual(self.cli("scan", draft, frozen, "--protect", self.source)["files"], 4)
        self.assertTrue(self.cli("plan", self.inv, self.plan, "--candidate", frozen)["paths_match_plan"])
        self.cli("replica", frozen, trial, "--protect", self.source)
        after = write_json(self.work / "after.json", quote_cases(trial))
        self.assertEqual(self.cli("compare", before, after)["matched"], 3)
        (trial / "debug.log").write_text("test-only", encoding="utf-8")
        self.cli("check", self.inv)
        self.cli("check", frozen)
        self.cli("replica", frozen, final, "--protect", self.source)
        self.assertEqual({f.name for f in final.iterdir()}, {"quote.py", "rates.json", "README.md", ".gitignore"})
        self.assertFalse((final / "quote.py").samefile(self.source / "quote.py"))
        self.assertEqual(quote_cases(final), quote_cases(base))
        self.assertEqual(self.before, read_files(self.source))

    def test_missing_runtime_data_is_a_regression(self):
        self.rules[0]["paths"].remove("rates.json")
        self.rules[2]["paths"].append("rates.json")
        bad = write_json(self.work / "wrong.json", self.rules)
        self.cli("copy", self.inv, bad, "baseline", "--baseline")
        self.cli("copy", self.inv, bad, "trial")
        a = write_json(self.work / "a.json", quote_cases(self.work / "baseline"))
        b = write_json(self.work / "b.json", quote_cases(self.work / "trial"))
        report = self.cli("compare", a, b, code=1)
        self.assertEqual(report["issues"]["new_failure"]["ids"], ["boundary", "normal"])

    def test_protected_destinations_and_incomplete_plan(self):
        self.cli("copy", self.inv, self.plan, self.source / "nested", code=2)
        self.cli("scan", self.source, self.source / "inside.json", code=2)
        self.cli("copy", self.inv, self.plan, self.work, code=2)
        self.cli("plan", self.inv, write_json(self.work / "partial.json", self.rules[:-1]), code=2)
        self.assertEqual(self.before, read_files(self.source))

    def test_unresolved_items_and_source_drift(self):
        self.rules[2]["class"] = "E"
        self.cli("copy", self.inv, write_json(self.work / "pending.json", self.rules), "draft")
        self.assertTrue((self.work / "draft" / "quote_v1.py").exists())
        write_json(self.source / "rates.json", {"unit": 7})
        self.cli("check", self.inv, code=2)

    def test_equal_counts_can_hide_changed_or_missing_cases(self):
        passed = {"status": "pass"}
        a = write_json(self.work / "a.json", {"one": passed, "two": passed, "three": passed})
        b = write_json(self.work / "b.json", {
            "one": {"status": "skip"}, "two": {"status": "pass", "observed": 1}, "four": passed
        })
        result = self.cli("compare", a, b, code=1)
        self.assertEqual(set(result["issues"]), {"missing", "added", "new_skip", "changed"})
        self.cli("compare", a, write_json(self.work / "empty.json", {}), code=2)


if __name__ == "__main__":
    unittest.main()
