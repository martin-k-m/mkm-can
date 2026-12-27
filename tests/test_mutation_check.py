"""Can tools/mutation-check.sh fail?

It runs the script on a copy of the repository with a small table of its own. A planted bug that
nothing notices, or one that does not compile, must not look like a success.

    python3 tests/test_mutation_check.py
"""
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TABLE = re.compile(r"^MUTANTS='\n(.*?)^'$", re.M | re.S)

CAUGHT = "crc-not-compared|src/can.c|if (got_crc != want_crc) {|if (got_crc != want_crc \\&\\& 0) {"
SURVIVES = "only-a-comment|src/can.c|CRC polynomials, written without|CRC polynomials, shown without"
NO_BUILD = "does-not-compile|src/can.c|if (got_crc != want_crc) {|if (got_crc != ) {"
NOT_FOUND = "text-is-gone|src/can.c|no such text in the file|x"


class MutationCheck(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.tree = Path(cls.tmp.name) / "tree"
        shutil.copytree(ROOT, cls.tree, ignore=shutil.ignore_patterns(".git", "build", "third_party"))
        cls.script = cls.tree / "tools" / "mutation-check.sh"
        cls.real = cls.script.read_text()

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def check(self, *entries, names=()):
        table = "".join(e + "\n" for e in entries)
        self.script.write_text(TABLE.sub(lambda m: "MUTANTS='\n" + table + "'", self.real))
        return subprocess.run([str(self.script), *names], capture_output=True, text=True, timeout=900)

    def test_a_caught_bug_passes(self):
        p = self.check(CAUGHT)
        self.assertIn("caught by unit tests", p.stdout)
        self.assertEqual(p.returncode, 0, p.stdout)

    def test_a_bug_nothing_notices_fails(self):
        p = self.check(SURVIVES)
        self.assertIn("NOT CAUGHT", p.stdout)
        self.assertNotEqual(p.returncode, 0, p.stdout)

    def test_a_bug_that_does_not_compile_is_not_caught(self):
        p = self.check(NO_BUILD)
        self.assertNotIn("caught by", p.stdout)
        self.assertNotEqual(p.returncode, 0, p.stdout)

    def test_a_text_that_is_not_there_fails(self):
        p = self.check(NOT_FOUND)
        self.assertNotEqual(p.returncode, 0, p.stdout)

    def test_a_name_that_matches_nothing_fails(self):
        p = self.check(CAUGHT, names=["no-such-mutant"])
        self.assertNotEqual(p.returncode, 0, p.stdout)

    def test_tests_that_fail_without_a_planted_bug_fail(self):
        source = self.tree / "src" / "can.c"
        good = source.read_text()
        source.write_text(good.replace("if (got_crc != want_crc) {", "if (got_crc != want_crc && 0) {"))
        try:
            p = self.check(SURVIVES)
        finally:
            source.write_text(good)
        self.assertNotIn("caught by", p.stdout)
        self.assertNotEqual(p.returncode, 0, p.stdout)

    def test_no_table_entry_has_a_bar_in_its_replacement(self):
        """The bar separates the fields, so C's || cuts an entry in the wrong place."""
        for line in TABLE.search(self.real).group(1).splitlines():
            self.assertEqual(line.count("|"), 3, line)


if __name__ == "__main__":
    unittest.main()
