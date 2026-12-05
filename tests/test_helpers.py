"""Unit tests for pure helpers in bin/lockshelf.

The command is imported with SourceFileLoader. STORE and HOME are pointed at a
throwaway directory for the duration of each test; the real home is untouched.
"""
import os
import tempfile
import unittest
from pathlib import Path

from lockshelf_harness import load_cli

cli = load_cli()


class HelperTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile_home()
        self.addCleanup(self.tmp.cleanup)
        # Resolve symlinks so HOME and getcwd agree. /var and /tmp on macOS
        # point at /private, and find() compares those strings directly.
        self.home = (Path(self.tmp.name) / "home").resolve()
        self.home.mkdir()
        self.store = self.home / "store"
        self._old = os.environ.get("HOME"), cli.HOME, cli.STORE, os.getcwd()
        os.environ["HOME"] = str(self.home)
        cli.HOME = self.home
        cli.STORE = self.store
        self.addCleanup(self._restore)

    def _restore(self):
        old_home, old_mod_home, old_store, old_cwd = self._old
        if old_home is None:
            os.environ.pop("HOME", None)
        else:
            os.environ["HOME"] = old_home
        cli.HOME = old_mod_home
        cli.STORE = old_store
        os.chdir(old_cwd)

    def test_die_exits_with_prefixed_message(self):
        with self.assertRaises(SystemExit) as caught:
            cli.die("boom")
        # sys.exit(string) prints that string and, when not caught, exits 1.
        self.assertEqual(caught.exception.code, "lockshelf: boom")

    def test_parse_env(self):
        cases = [
            ('export A=1\nB="two words"\nC=x # note\n',
             {"A": "1", "B": "two words", "C": "x"}),
            ("A=\nA2=\"\"\nA3=''\n", {"A": "", "A2": "", "A3": ""}),
            ('A="say \\"hi\\""\n', {"A": 'say "hi"'}),
            ('A="line\\nwith"\n', {"A": "line\nwith"}),
            ('A="tab\\there"\n', {"A": "tab\there"}),
            ('A="a\\r\\nb"\n', {"A": "a\r\nb"}),
            ('A="a\\\\b"\n', {"A": "a\\b"}),
            ("A='no\\nesc'\n", {"A": "no\\nesc"}),
            ("A=foo#bar\nA2=foo # bar\n", {"A": "foo#bar", "A2": "foo"}),
            ("# comment\n\nexport B=2\n", {"B": "2"}),
            ("  export   C = 3\n", {"C": "3"}),
            ('A="hello" # c\n', {"A": "hello"}),
            ("A=two words\n", {"A": "two words"}),
            ("A=  hi  \n", {"A": "hi"}),
            ("A=   # hi\n", {"A": ""}),
            ("A=foo\r\n", {"A": "foo"}),
            ('A="multi\nline"\nB=1\n', {"A": "multi\nline", "B": "1"}),
            ("1A=no\n_A=yes\n", {"_A": "yes"}),
            ('A="value with = sign"\n', {"A": "value with = sign"}),
            ("A=1\nA=2\n", {"A": "2"}),
            ('A="unterminated\n', {"A": '"unterminated'}),
            # "export" is only stripped when whitespace follows it, so this key is export.
            ("export =nope\n", {"export": "nope"}),
            ("", {}),
            ("# just a comment\n\n", {}),
        ]
        for text, expected in cases:
            with self.subTest(text=text):
                self.assertEqual(cli.parse_env(text), expected)

    def test_value_path_accepts_the_documented_alphabet(self):
        valid = ["A", "a", "_", "0", "A1", "my.key", "my-key", "a_b", "a..b", "a.", "a-", "Z9"]
        for name in valid:
            with self.subTest(name=name):
                self.assertEqual(cli.value_path(name), self.store / "values" / f"{name}.age")
        invalid = ["", ".a", "-a", "a/b", "a b", "a=b", "a:b", "a\\b", "../x", "foo\nbar",
                   "has\t", ".", "..", "*", "ü", "a/../b"]
        for name in invalid:
            with self.subTest(name=name):
                with self.assertRaises(SystemExit) as caught:
                    cli.value_path(name)
                self.assertEqual(caught.exception.code, "lockshelf: names can use letters, digits, _ . -")
        # A letter followed by a non-ascii word character is accepted by \\w.
        self.assertEqual(cli.value_path("aü"), self.store / "values" / "aü.age")

    def test_items_empty_without_a_store(self):
        self.assertEqual(cli.items(), {})

    def test_items_lists_values_and_files_and_skips_symlinks(self):
        value = self.store / "values" / "API_TOKEN.age"
        nested = self.store / "files" / "proj" / ".env.age"
        value.parent.mkdir(parents=True)
        nested.parent.mkdir(parents=True)
        value.write_bytes(b"cipher-v")
        nested.write_bytes(b"cipher-f")
        (self.store / "values" / "notes.txt").write_text("not a secret")
        (self.store / "values" / "alias.age").symlink_to(value)
        broken = self.store / "files" / "broken.age"
        broken.symlink_to(self.store / "files" / "missing.age")

        found = cli.items()
        self.assertEqual(set(found), {"API_TOKEN", "proj/.env"})
        self.assertEqual(found["API_TOKEN"], value)
        self.assertEqual(found["proj/.env"], nested)
        self.assertFalse(found["API_TOKEN"].is_symlink())
        self.assertTrue(broken.is_symlink())

    def test_find_resolves_names_and_paths(self):
        path = self.store / "files" / "proj" / ".env.age"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"x")
        (self.store / "values").mkdir()
        (self.store / "values" / "API_TOKEN.age").write_bytes(b"y")

        self.assertEqual(cli.find("API_TOKEN"), ("API_TOKEN", self.store / "values" / "API_TOKEN.age"))
        self.assertEqual(cli.find("proj/.env")[0], "proj/.env")
        self.assertEqual(cli.find(str(self.home / "proj/.env"))[0], "proj/.env")
        self.assertEqual(cli.find("~/proj/.env")[0], "proj/.env")

        os.chdir(self.home)
        self.assertEqual(cli.find("./proj/.env")[0], "proj/.env")

        with self.assertRaises(SystemExit) as caught:
            cli.find("missing")
        self.assertEqual(caught.exception.code, "lockshelf: nothing saved as 'missing' (see: lockshelf ls)")

        with self.assertRaises(SystemExit) as caught:
            cli.find("/etc/passwd")
        self.assertEqual(
            caught.exception.code, "lockshelf: nothing saved as '/etc/passwd' (see: lockshelf ls)")

        with self.assertRaises(SystemExit) as caught:
            cli.find("../nope")
        self.assertIn("nothing saved as '../nope'", caught.exception.code)

    def test_walk_skips_named_directories_and_files(self):
        top = self.home / "tree"
        keep = [
            top / "note.txt",
            top / "sub" / "a.txt",
            top / "empty",
        ]
        skip = [
            top / ".DS_Store",
            top / "known_hosts.old",
            top / "cache",
            top / "node_modules" / "pkg" / "index.js",
            top / "agent" / "y",
            top / "sub" / "cache" / "z",
        ]
        for path in keep + skip:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x" if path.name != "empty" else "")
        found = {p.relative_to(top).as_posix() for p in cli.walk(top)}
        self.assertEqual(found, {"note.txt", "sub/a.txt", "empty"})
        # walk itself yields empty files; save_files drops them later.
        self.assertEqual((top / "empty").stat().st_size, 0)


def tempfile_home():
    return tempfile.TemporaryDirectory()


if __name__ == "__main__":
    unittest.main()
