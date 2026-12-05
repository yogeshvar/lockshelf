"""CLI coverage for every lockshelf subcommand, option, and error path.

Dummy secrets live in throwaway HOME directories. Tests run on macOS and Linux.
On a Mac the device key is a Secure Enclave key that needs no Touch ID; on Linux
it is the device passphrase. Expected failures document real bugs and do not fix them.
"""
import os
import shutil
import stat
import subprocess
import sys
import unittest

from lockshelf_harness import CLI, LockshelfCase, load_cli

cli = load_cli()
NOT_SET_UP = "not set up here. Run: lockshelf init (first machine) or lockshelf join <owner/repo>"


class HelpAndSetup(LockshelfCase):
    def test_help_and_unknown_command(self):
        usage = cli.__doc__.strip() + "\n"
        home = self.machine("h")
        for args, code in [((), 0), (("help",), 0), (("-h",), 0), (("--help",), 0),
                           (("nope",), 1), (("HELP",), 1), (("initx",), 1)]:
            with self.subTest(args=args):
                proc = subprocess.run([CLI, *args], text=True, capture_output=True, env=self.env(home))
                self.assertEqual(proc.returncode, code)
                self.assertEqual(proc.stdout, usage)
                self.assertEqual(proc.stderr, "")
        # Help is printed before the tool check, so a PATH without age still works.
        proc = subprocess.run(
            [CLI, "--help"], text=True, capture_output=True,
            env=self.env(self.machine("h2"), self.path_with("python3")))
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, usage)

    def test_missing_tools(self):
        home = self.machine("tools")
        proc = self.pipe(home, "init", path=self.path_with("python3"))
        self.assert_exact_error(proc, "age is not installed")
        self.assertFalse(self.store_of(home).exists())
        self.assertFalse((home / ".config/lockshelf/key.age").exists())

        names = ["python3", "age", "age-keygen"]
        if sys.platform == "darwin":
            names.append("age-plugin-se")
        proc = self.pipe(home, "init", path=self.path_with(*names))
        self.assert_exact_error(proc, "git is not installed")

    @unittest.skipUnless(sys.platform == "darwin", "age-plugin-se is only required on macOS")
    def test_missing_secure_enclave_plugin(self):
        home = self.machine("noplugin")
        proc = self.pipe(home, "ls", path=self.path_with("python3", "age", "age-keygen", "git"))
        self.assert_exact_error(proc, "age-plugin-se is not installed")

    def test_commands_before_setup(self):
        home = self.machine("fresh")
        commands = [
            ["ls"], ["get", "X"], ["add", "X"], ["rm", "X"], ["sync"],
            ["file", "x"], ["copy", "X"], ["restore"], ["restore", "--force"],
            ["run", "X", "--", "true"],
        ]
        for cmd in commands:
            with self.subTest(cmd=cmd):
                proc = self.pipe(home, *cmd, data="v\n")
                self.assert_exact_error(proc, NOT_SET_UP)

    def test_init_passphrase_failures_create_nothing_and_can_be_retried(self):
        home = self.machine("retry")
        code, stdout, term = self.tty_split(
            home, ["init", str(self.remote)], answers=[self.RECOVERY, "nope nope nope"])
        self.assertEqual(code, 1, term)
        self.assertEqual(stdout, b"")
        self.assertIn("lockshelf: no recovery passphrase set; nothing was created", term)
        self.assertFalse(self.store_of(home).exists())
        self.assertFalse((home / ".config/lockshelf/key.age").exists())

        code, stdout, term = self.tty_split(
            home, ["init", str(self.remote)],
            answers=[self.RECOVERY, self.RECOVERY, "still wrong passphrase"])
        self.assertEqual(code, 1, term)
        self.assertIn("lockshelf: that didn't match; nothing was created", term)
        self.assertFalse(self.store_of(home).exists())
        self.assertFalse((home / ".config/lockshelf/key.age").exists())

        self.init_home(home=home)

    def test_init_already_set_up(self):
        home = self.init_home("one")
        store = self.store_of(home)
        proc = self.pipe(home, "init", str(self.remote))
        self.assert_exact_error(proc, f"already set up ({store})")

        key_only = self.machine("key-only")
        (key_only / ".config/lockshelf/key.age").write_bytes(b"x")
        proc = self.pipe(key_only, "init", str(self.root / "other.git"))
        self.assert_exact_error(proc, f"already set up ({self.store_of(key_only)})")

        store_only = self.machine("store-only")
        self.store_of(store_only).mkdir(parents=True)
        proc = self.pipe(store_only, "init", str(self.root / "other.git"))
        self.assert_exact_error(proc, f"already set up ({self.store_of(store_only)})")

    def test_init_with_unreachable_remote_still_keeps_a_local_store(self):
        home = self.machine("bad-remote")
        code, stdout, term = self.tty_split(
            home, ["init", str(self.root / "not-a-repo")],
            answers=[self.RECOVERY] * 3 + [self.DEVICE] * 2)
        self.assertEqual(code, 0, term)
        self.assertNotIn(b"Ready and synced", stdout)
        self.assertIn("can't reach the remote", term)
        self.assertTrue((home / ".config/lockshelf/key.age").is_file())
        self.assertTrue((self.store_of(home) / "recovery.age").is_file())

    def test_init_without_remote_or_gh(self):
        home = self.machine("local")
        code, stdout, term = self.tty_split(
            home, ["init"], answers=[self.RECOVERY] * 3 + [self.DEVICE] * 2, path=self.tool_path())
        self.assertEqual(code, 0, term)
        self.assertNotIn(b"Ready and synced", stdout)
        self.assertIn("lockshelf: saved on this machine only (no remote)", term)
        self.assertNotIn("gh ", term)
        proc = self.pipe(home, "add", "LOCAL", data="only-here\n", path=self.tool_path())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("saved on this machine only", proc.stderr)
        self.assertEqual(self.secret(home, "LOCAL"), b"only-here")
        proc = self.pipe(home, "sync", path=self.tool_path())
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(proc.stderr, "lockshelf: saved on this machine only (no remote)\n")

    def test_init_autogenerated_recovery_passphrase_round_trips(self):
        home = self.machine("gen")
        code, phrase, out = self.init_autogenerated(home, "init", str(self.remote))
        self.assertEqual(code, 0, out)
        self.assertIsNotNone(phrase, out)
        self.assertIn("Ready and synced", out)
        self.assertNotIn(phrase.encode(), (self.store_of(home) / "recovery.age").read_bytes())

        other = self.machine("gen-two")
        code, out = self.tty(other, "join", str(self.remote), answers=["not-the-generated-one"])
        self.assertEqual(code, 1, out)
        self.assertIn("lockshelf: wrong passphrase; run lockshelf join again", out)
        self.assertFalse((other / ".config/lockshelf/key.age").exists())
        self.assertTrue((self.store_of(other) / "recovery.age").is_file())

        code, stdout, term = self.tty_split(
            other, ["join", str(self.remote)], answers=[phrase, self.DEVICE, self.DEVICE])
        self.assertEqual(code, 0, term)
        self.assertIn("Ready: 0 items", stdout.decode())


class AddGetLs(LockshelfCase):
    def setUp(self):
        super().setUp()
        self.home = self.init_home()

    def test_add_rejects_bad_arguments_and_empty_input(self):
        usage = "usage: lockshelf add NAME   (the value is typed or piped in, never an argument)"
        self.assert_exact_error(self.pipe(self.home, "add"), usage)
        self.assert_exact_error(self.pipe(self.home, "add", "A", "B", data="x\n"), usage)
        for name in ["../evil", ".hidden", "-bad", "has space", "a/b"]:
            with self.subTest(name=name):
                proc = self.pipe(self.home, "add", name, data="x\n")
                self.assert_exact_error(proc, "names can use letters, digits, _ . -")
        self.assert_exact_error(self.pipe(self.home, "add", "OK", data=""), "empty value, nothing saved")
        self.assert_exact_error(self.pipe(self.home, "add", "OK", data="\n"), "empty value, nothing saved")
        self.assert_exact_error(self.pipe(self.home, "add", "OK", data="\n\n"), "empty value, nothing saved")
        # A bad name is rejected before the value is read, so empty input is not the error.
        self.assert_exact_error(
            self.pipe(self.home, "add", "../evil", data=""), "names can use letters, digits, _ . -")
        self.assertEqual(self.pipe(self.home, "ls").stdout, "")

    def test_add_get_and_ls(self):
        proc = self.pipe(self.home, "add", "my-key", data="dash-val\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "")
        proc = self.pipe(self.home, "add", "MULTI", data="hello\n\nworld\n\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc = self.pipe(self.home, "add", "SPACES", data="  x  \n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc = self.pipe(self.home, "add", "my.key", data="dotted\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        proc = self.pipe(self.home, "add", "_u", data="under\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)

        self.assertEqual(self.secret(self.home, "my-key"), b"dash-val")
        self.assertEqual(self.secret(self.home, "MULTI"), b"hello\n\nworld")
        self.assertEqual(self.secret(self.home, "SPACES"), b"  x  ")
        self.assertEqual(self.secret(self.home, "my.key"), b"dotted")

        # A tty adds a trailing newline when the secret does not already end with one.
        # A pty turns the extra newline into CRLF, so accept either ending.
        code, out = self.tty(self.home, "get", "my-key")
        self.assertEqual(code, 0, out)
        self.assertRegex(out, r"dash-val\r?\n")

        proc = self.pipe(self.home, "add", "my-key", data="replaced\n")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.secret(self.home, "my-key"), b"replaced")

        listed = self.pipe(self.home, "ls")
        self.assertEqual(listed.returncode, 0)
        self.assertEqual(listed.stdout, "MULTI\nSPACES\n_u\nmy-key\nmy.key\n")
        # "key" is a substring of both my-key and my.key.
        self.assertEqual(self.pipe(self.home, "ls", "key").stdout, "my-key\nmy.key\n")
        self.assertEqual(self.pipe(self.home, "ls", "KEY").stdout, "my-key\nmy.key\n")
        self.assertEqual(self.pipe(self.home, "ls", "no-match").stdout, "")
        self.assertEqual(self.pipe(self.home, "ls", "my.").stdout, "my.key\n")

        self.assert_exact_error(self.pipe(self.home, "get"), "usage: lockshelf get NAME")
        self.assert_exact_error(
            self.pipe(self.home, "get", "missing"), "nothing saved as 'missing' (see: lockshelf ls)")

        blob = (self.store_of(self.home) / "values" / "my-key.age").read_bytes()
        self.assertTrue(blob.startswith(b"age-encryption.org/"))
        self.assertNotIn(b"replaced", blob)
        recovery = (self.store_of(self.home) / "recovery.age").read_bytes()
        self.assertTrue(recovery.startswith(b"age-encryption.org/"))
        self.assertNotIn(b"AGE-SECRET-KEY-", recovery)

    def test_add_from_the_terminal(self):
        code, out = self.tty(self.home, "add", "FROM_TTY", answers=["hidden value"], any_prompt=True)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.secret(self.home, "FROM_TTY"), b"hidden value")

        code, out = self.tty(self.home, "add", "EMPTY_TTY", answers=[""], any_prompt=True)
        self.assertEqual(code, 1, out)
        self.assertIn("lockshelf: empty value, nothing saved", out)
        self.assertNotIn("EMPTY_TTY", self.pipe(self.home, "ls").stdout)

    def test_ls_does_not_need_the_store_unlocked(self):
        self.pipe(self.home, "add", "STILL_LISTED", data="secret\n")
        key = self.home / ".config/lockshelf/key.age"
        saved = key.read_bytes()
        try:
            key.write_bytes(b"not a key\n")
            listed = self.pipe(self.home, "ls")
            self.assertEqual(listed.returncode, 0, listed.stderr)
            self.assertIn("STILL_LISTED", listed.stdout)
            code, stdout, term = self.tty_split(self.home, ["get", "STILL_LISTED"], answers=["wrong"])
            self.assertEqual(code, 1)
            self.assertEqual(stdout, b"")
            self.assertIn("lockshelf: not unlocked", term)
            self.assertNotIn("secret", term)
        finally:
            key.write_bytes(saved)


class FilesRestoreRemove(LockshelfCase):
    def setUp(self):
        super().setUp()
        self.home = self.init_home()

    def _tree(self):
        proj = self.home / "proj"
        (proj / "node_modules" / "pkg").mkdir(parents=True)
        (proj / "node_modules" / "pkg" / "index.js").write_text("skip")
        (proj / "sub" / "node_modules").mkdir(parents=True)
        (proj / "sub" / "node_modules" / "z").write_text("skip")
        (proj / "cache").mkdir()
        (proj / "cache" / "x").write_text("skip")
        (proj / "agent").mkdir()
        (proj / "agent" / "y").write_text("skip")
        (proj / "sub").mkdir(exist_ok=True)
        (proj / ".env").write_text('export A=1\nB="two words"\n')
        (proj / "tool").write_text("#!/bin/sh\necho tool\n")
        (proj / "tool").chmod(0o755)
        (proj / "empty").write_text("")
        (proj / ".DS_Store").write_text("junk")
        (proj / "note.txt").write_text("note")
        (proj / "known_hosts.old").write_text("old")
        (proj / "sub" / "a.txt").write_text("aaa")
        return proj

    def test_file_errors(self):
        self.assert_exact_error(self.pipe(self.home, "file"), "usage: lockshelf file PATH...")
        missing = self.home / "no-such"
        self.assert_exact_error(self.pipe(self.home, "file", str(missing)), f"no such file: {missing}")
        self.assert_exact_error(
            self.pipe(self.home, "file", "no-such", cwd=self.home), "no such file: no-such")
        outside = self.root / "outside.txt"
        outside.write_text("nope")
        self.assert_exact_error(
            self.pipe(self.home, "file", str(outside)), f"{outside} is outside your home folder")
        proc = self.pipe(self.home, "file", "../outside.txt", cwd=self.home)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("outside your home folder", proc.stderr)
        self.assertEqual(self.pipe(self.home, "ls").stdout, "")

    def test_file_tree_round_trip_and_restore(self):
        proj = self._tree()
        spaced = self.home / "my file.txt"
        spaced.write_text("spaced-body")
        proc = self.pipe(self.home, "file", str(proj), str(spaced))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "Saved 5 files\n")
        self.assertEqual(proc.stderr, "")
        listed = self.pipe(self.home, "ls").stdout
        self.assertEqual(
            listed, "my file.txt\nproj/.env\nproj/note.txt\nproj/sub/a.txt\nproj/tool\n")
        for skipped in ["node_modules", ".DS_Store", "known_hosts.old", "proj/cache", "proj/empty", "proj/agent"]:
            self.assertNotIn(skipped, listed)

        self.assertEqual(self.secret(self.home, "proj/.env"), b'export A=1\nB="two words"\n')
        self.assertEqual(self.secret(self.home, "proj/tool"), b"#!/bin/sh\necho tool\n")
        self.assertEqual(self.secret(self.home, str(proj / "note.txt")), b"note")
        self.assertEqual(self.secret(self.home, "~/proj/sub/a.txt"), b"aaa")
        self.assertEqual(self.secret(self.home, "my file.txt"), b"spaced-body")
        code, stdout, term = self.tty_split(self.home, ["get", "proj/note.txt"], cwd=self.home)
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout, b"note")

        modes = {}
        for line in self.store_git(self.home, "ls-files", "-s").stdout.splitlines():
            mode, _blob, _stage, path = line.split(maxsplit=3)
            modes[path] = mode
        self.assertEqual(modes["files/proj/tool.age"], "100755")
        self.assertEqual(modes["files/proj/note.txt.age"], "100644")

        shutil.rmtree(proj)
        spaced.unlink()
        code, stdout, term = self.tty_split(self.home, ["restore"])
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout.decode(), (
            "restored  my file.txt\n"
            "restored  proj/.env\n"
            "restored  proj/note.txt\n"
            "restored  proj/sub/a.txt\n"
            "restored  proj/tool\n"))
        self.assertEqual((proj / ".env").read_text(), 'export A=1\nB="two words"\n')
        self.assertEqual((proj / "tool").read_text(), "#!/bin/sh\necho tool\n")
        self.assertEqual(stat.S_IMODE((proj / ".env").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((proj / "note.txt").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE((proj / "tool").stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((proj / "sub" / "a.txt").stat().st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(proj.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((proj / "sub").stat().st_mode), 0o700)
        self.assertTrue(os.access(proj / "tool", os.X_OK))
        self.assertFalse((proj / "empty").exists())
        self.assertFalse((proj / "node_modules").exists())

        (proj / ".env").write_text("mine")
        (proj / "note.txt").write_text("mine-too")
        code, stdout, term = self.tty_split(self.home, ["restore", "proj/.env"])
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout.decode(), "kept      proj/.env\n")
        self.assertEqual((proj / ".env").read_text(), "mine")
        self.assertEqual((proj / "note.txt").read_text(), "mine-too")

        code, stdout, term = self.tty_split(self.home, ["restore", "proj/.env", "--force"])
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout.decode(), "restored  proj/.env\n")
        self.assertEqual((proj / ".env").read_text(), 'export A=1\nB="two words"\n')
        self.assertEqual((proj / "note.txt").read_text(), "mine-too")

        code, stdout, term = self.tty_split(self.home, ["restore", "--force", "proj/"])
        self.assertEqual(code, 0, term)
        self.assertIn("restored  proj/note.txt\n", stdout.decode())
        self.assertNotIn("my file.txt", stdout.decode())
        self.assertEqual((proj / "note.txt").read_text(), "note")

        code, stdout, term = self.tty_split(self.home, ["restore", "no/such"])
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout, b"")

        # Value secrets are not written back as files.
        self.pipe(self.home, "add", "API_TOKEN", data="hunter2\n")
        token = self.home / "API_TOKEN"
        self.assertFalse(token.exists())
        code, stdout, term = self.tty_split(self.home, ["restore", "--force"])
        self.assertEqual(code, 0, term)
        self.assertNotIn("API_TOKEN", stdout.decode())
        self.assertFalse(token.exists())

    def test_rm(self):
        self.pipe(self.home, "add", "GONE", data="temp\n")
        (self.home / "note.txt").write_text("file-body")
        self.assertEqual(self.pipe(self.home, "file", "note.txt", cwd=self.home).returncode, 0)
        self.assert_exact_error(self.pipe(self.home, "rm"), "usage: lockshelf rm NAME")
        self.assert_exact_error(
            self.pipe(self.home, "rm", "missing"), "nothing saved as 'missing' (see: lockshelf ls)")

        proc = self.pipe(self.home, "rm", "GONE")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "Deleted GONE\n")
        self.assertNotIn("GONE", self.pipe(self.home, "ls").stdout)
        self.assert_exact_error(
            self.pipe(self.home, "rm", "GONE"), "nothing saved as 'GONE' (see: lockshelf ls)")
        self.assert_exact_error(
            self.pipe(self.home, "get", "GONE"), "nothing saved as 'GONE' (see: lockshelf ls)")
        history = self.store_git(self.home, "log", "--oneline", "--", "values/GONE.age").stdout
        self.assertNotEqual(history.strip(), "")

        proc = self.pipe(self.home, "rm", "note.txt")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "Deleted note.txt\n")
        self.assertNotIn("note.txt", self.pipe(self.home, "ls").stdout)


class CopyAndRun(LockshelfCase):
    def setUp(self):
        super().setUp()
        self.home = self.init_home()
        self.assertEqual(self.pipe(self.home, "add", "API_TOKEN", data="hunter2\n").returncode, 0)
        (self.home / "proj").mkdir()
        (self.home / "proj/.env").write_text('export A=1\nB="two words"\nC=x # note\n')
        self.assertIn("Saved 1 files", self.pipe(self.home, "file", str(self.home / "proj")).stdout)
        self.assertEqual(self.pipe(self.home, "add", "my-key", data="dash-val\n").returncode, 0)
        self.assertEqual(self.pipe(self.home, "add", "A", data="from-secret\n").returncode, 0)

    def test_copy_usage(self):
        self.assert_exact_error(self.pipe(self.home, "copy"), "usage: lockshelf copy NAME")
        self.assert_exact_error(
            self.pipe(self.home, "copy", "missing"), "nothing saved as 'missing' (see: lockshelf ls)")

    @unittest.skipUnless(sys.platform == "darwin", "macOS copy uses the system pasteboard")
    def test_copy_to_clipboard(self):
        old = subprocess.run(["pbpaste"], capture_output=True).stdout
        self.addCleanup(lambda: subprocess.run(["pbcopy"], input=old))
        proc = self.pipe(self.home, "copy", "API_TOKEN")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(proc.stdout, "Copied API_TOKEN\n")
        self.assertNotIn("hunter2", proc.stdout)
        self.assertNotIn("hunter2", proc.stderr)
        self.assertEqual(subprocess.run(["pbpaste"], capture_output=True).stdout, b"hunter2")
        kinds = subprocess.run(
            ["osascript", "-l", "JavaScript", "-e",
             "ObjC.import('AppKit');"
             "var types = $.NSPasteboard.generalPasteboard.types;"
             "var out = ''; for (var i = 0; i < types.count; i++) out += types.objectAtIndex(i).js + '\\n'; out"],
            capture_output=True, text=True)
        self.assertEqual(kinds.returncode, 0, kinds.stderr)
        self.assertIn("org.nspasteboard.ConcealedType", kinds.stdout)

    @unittest.skipUnless(sys.platform != "darwin", "Linux copy needs wl-copy or xclip")
    def test_copy_without_a_clipboard_tool(self):
        proc = self.pipe(self.home, "copy", "API_TOKEN", path=self.tool_path())
        self.assert_exact_error(proc, "install wl-clipboard or xclip, or use: lockshelf get")

    def test_run_usage_and_missing_names(self):
        usage = "usage: lockshelf run NAME... -- COMMAND"
        self.assert_exact_error(self.pipe(self.home, "run"), usage)
        self.assert_exact_error(self.pipe(self.home, "run", "--", "true"), usage)
        self.assert_exact_error(self.pipe(self.home, "run", "API_TOKEN", "--"), usage)
        self.assert_exact_error(
            self.pipe(self.home, "run", "no-such", "--", "true"),
            "nothing saved as 'no-such' (see: lockshelf ls)")

    def test_run_loads_secrets_and_env_files(self):
        code, stdout, term = self.tty_split(
            self.home,
            ["run", "API_TOKEN", "my-key", "proj/.env", "--", "sh", "-c",
             'printf "[%s|%s|%s|%s|%s]" "$API_TOKEN" "$my_key" "$A" "$B" "$C"'])
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout, b"[hunter2|dash-val|1|two words|x]")
        self.assertNotIn("hunter2", term)

        code, stdout, term = self.tty_split(
            self.home, ["run", "A", "proj/.env", "--", "sh", "-c", 'printf %s "$A"'])
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout, b"1")
        code, stdout, term = self.tty_split(
            self.home, ["run", "proj/.env", "A", "--", "sh", "-c", 'printf %s "$A"'])
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout, b"from-secret")

        code, stdout, term = self.tty_split(self.home, ["run", "API_TOKEN", "--", "true"])
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout, b"")
        self.assertNotIn("hunter2", term)

        code, stdout, term = self.tty_split(
            self.home, ["run", "API_TOKEN", "--", "sh", "-c", "exit 3"])
        self.assertEqual(code, 3, term)

        code, stdout, term = self.tty_split(
            self.home, ["run", "API_TOKEN", "--", "no-such-lockshelf-bin"])
        self.assertEqual(code, 1)
        self.assertIn("lockshelf: command not found: no-such-lockshelf-bin", term)
        self.assertNotIn("Traceback", term)

        # A saved file that is not an env file contributes no variables.
        (self.home / "plain.txt").write_text("hello plain\n")
        self.pipe(self.home, "file", str(self.home / "plain.txt"))
        code, stdout, term = self.tty_split(
            self.home, ["run", "plain.txt", "--", "sh", "-c", 'printf "[%s]" "$plain_txt"'])
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout, b"[]")


class JoinAndSync(LockshelfCase):
    def test_join_usage_and_clone_failure(self):
        home = self.machine("j")
        self.assert_exact_error(
            self.pipe(home, "join"), "usage: lockshelf join <owner/repo|git-url>")
        self.assert_exact_error(
            self.pipe(home, "join", "a", "b"), "usage: lockshelf join <owner/repo|git-url>")
        # An absolute path does not match owner/repo, so this stays on local git and off the network.
        code, stdout, term = self.tty_split(home, ["join", str(self.root / "nope.git")])
        self.assertEqual(code, 1)
        self.assertEqual(stdout, b"")
        self.assertIn(
            "lockshelf: clone failed (signed in? try: gh auth login && gh auth setup-git)", term)
        self.assertFalse(self.store_of(home).exists())

    def test_sync_propagates_and_reports_remote_failures(self):
        one = self.init_home("one")
        self.assertEqual(self.pipe(one, "add", "ALPHA", data="a1\n").returncode, 0)

        two = self.machine("two")
        code, stdout, term = self.tty_split(
            two, ["join", str(self.remote)], answers=["wrong passphrase"])
        self.assertEqual(code, 1)
        self.assertIn("lockshelf: wrong passphrase; run lockshelf join again", term)
        self.assertFalse((two / ".config/lockshelf/key.age").exists())
        self.assertTrue((self.store_of(two) / "recovery.age").is_file())

        code, stdout, term = self.tty_split(
            two, ["join", str(self.remote)], answers=[self.RECOVERY, self.DEVICE, self.DEVICE])
        self.assertEqual(code, 0, term)
        self.assertIn("Ready: 1 items. Try: lockshelf ls", stdout.decode())
        self.assertEqual(self.pipe(two, "ls").stdout, "ALPHA\n")
        proc = self.pipe(two, "sync")
        self.assertEqual(proc.returncode, 0, proc.stderr)

        code, stdout, term = self.tty_split(two, ["join", str(self.remote)])
        self.assertEqual(code, 1)
        self.assertIn("lockshelf: this machine is already set up", term)

        store2 = self.store_of(two)
        subprocess.run(
            ["git", "-C", str(store2), "remote", "set-url", "origin", str(self.root / "missing.git")],
            check=True)
        proc = self.pipe(two, "add", "ALPHA", data="a2\n")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(
            proc.stderr, "lockshelf: saved here, but can't reach the remote. Run 'lockshelf sync' later\n")
        self.assertEqual(self.secret(two, "ALPHA"), b"a2")
        subprocess.run(
            ["git", "-C", str(store2), "remote", "set-url", "origin", str(self.remote)], check=True)

        self.assertEqual(self.pipe(one, "add", "ALPHA", data="a3\n").returncode, 0)
        proc = self.pipe(two, "sync")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("lockshelf: the same secret changed on two machines", proc.stderr)
        self.assertIn(str(store2), proc.stderr)
        self.assertFalse((store2 / ".git/rebase-merge").exists())
        self.assertFalse((store2 / ".git/rebase-apply").exists())
        self.assertEqual(self.secret(two, "ALPHA"), b"a2")

        hook = self.remote / "hooks" / "pre-receive"
        hook.write_text("#!/bin/sh\nexit 1\n")
        hook.chmod(0o755)
        proc = self.pipe(one, "add", "BETA", data="b\n")
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("lockshelf: saved here, but the push failed. Run 'lockshelf sync' later", proc.stderr)
        self.assertEqual(self.secret(one, "BETA"), b"b")
        proc = self.pipe(one, "sync")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("the push failed", proc.stderr)

        subprocess.run(
            ["git", "-C", str(self.store_of(one)), "remote", "set-url", "origin", "/no/such/lockshelf-remote"],
            check=True)
        proc = self.pipe(one, "sync")
        self.assertEqual(proc.returncode, 1)
        self.assertEqual(
            proc.stderr, "lockshelf: saved here, but can't reach the remote. Run 'lockshelf sync' later\n")


class KnownBugs(LockshelfCase):
    def setUp(self):
        super().setUp()
        self.home = self.init_home()

    @unittest.expectedFailure
    def test_failed_file_command_does_not_keep_earlier_files(self):
        # Bug: save_files() encrypts each path immediately, then die()s on a later
        # error before sync(). A failed `file` command still leaves the earlier
        # paths in the store, visible to ls and get, and exits 1.
        good = self.home / "kept-early.txt"
        good.write_text("should-not-stick")
        outside = self.root / "outside.txt"
        outside.write_text("nope")
        proc = self.pipe(self.home, "file", str(good), str(outside))
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("outside your home folder", proc.stderr)
        self.assertNotIn("kept-early.txt", self.pipe(self.home, "ls").stdout)

    @unittest.expectedFailure
    def test_secret_does_not_shadow_a_saved_file_of_the_same_name(self):
        # Bug: items() inserts files/ first and values/ second into one dict, so a
        # secret named TOKEN hides the saved file ~/TOKEN. restore never sees it.
        token = self.home / "TOKEN"
        token.write_text("file-body")
        self.assertEqual(self.pipe(self.home, "file", str(token)).returncode, 0)
        self.assertEqual(self.pipe(self.home, "add", "TOKEN", data="secret-body\n").returncode, 0)
        self.assertEqual(self.secret(self.home, "TOKEN"), b"secret-body")
        token.unlink()
        code, _stdout, term = self.tty_split(self.home, ["restore", "--force"])
        self.assertEqual(code, 0, term)
        self.assertEqual(token.read_text() if token.is_file() else None, "file-body")

    @unittest.expectedFailure
    def test_run_binary_file_reports_a_lockshelf_error(self):
        # Bug: cmd_run decodes every payload as UTF-8 and does not catch
        # UnicodeDecodeError, so a non-text saved file crashes with a traceback.
        blob = self.home / "bin.dat"
        blob.write_bytes(b"\xff\xfe not utf8")
        self.assertEqual(self.pipe(self.home, "file", str(blob)).returncode, 0)
        self.assertEqual(self.secret(self.home, "bin.dat"), b"\xff\xfe not utf8")
        code, _stdout, term = self.tty_split(self.home, ["run", "bin.dat", "--", "true"])
        self.assertNotEqual(code, 0)
        self.assertNotIn("Traceback", term)
        self.assertNotIn("UnicodeDecodeError", term)
        self.assertIn("lockshelf:", term)

    @unittest.expectedFailure
    def test_run_of_a_directory_reports_a_lockshelf_error(self):
        # Bug: cmd_run only catches FileNotFoundError around os.execvpe. Running a
        # directory (or any other OSError, such as a non-executable file) raises
        # PermissionError and the CLI dumps a traceback.
        self.pipe(self.home, "add", "API_TOKEN", data="hunter2\n")
        folder = self.home / "not-a-program"
        folder.mkdir()
        code, _stdout, term = self.tty_split(
            self.home, ["run", "API_TOKEN", "--", str(folder)])
        self.assertNotEqual(code, 0)
        self.assertNotIn("Traceback", term)
        self.assertNotIn("PermissionError", term)
        self.assertIn("lockshelf:", term)

    @unittest.expectedFailure
    def test_restore_force_onto_a_directory_reports_a_lockshelf_error(self):
        # Bug: cmd_restore uses Path.write_bytes on the destination. With --force,
        # a path that is already a directory raises IsADirectoryError instead of
        # a lockshelf error, and the directory is left in place only by luck.
        note = self.home / "note.txt"
        note.write_text("note")
        self.assertEqual(self.pipe(self.home, "file", str(note)).returncode, 0)
        note.unlink()
        note.mkdir()
        code, _stdout, term = self.tty_split(self.home, ["restore", "--force", "note.txt"])
        self.assertEqual(code, 1)
        self.assertNotIn("Traceback", term)
        self.assertNotIn("IsADirectoryError", term)
        self.assertIn("lockshelf:", term)
        self.assertTrue(note.is_dir())

    @unittest.expectedFailure
    def test_get_dot_slash_path_through_a_home_symlink(self):
        # Bug: find() uses os.path.abspath, which is based on the kernel's real
        # cwd, then Path.relative_to(HOME). When HOME is a symlink, a relative
        # name such as ./note.txt is left unchanged and get says nothing is saved.
        note = self.home / "note.txt"
        note.write_text("note")
        self.assertEqual(self.pipe(self.home, "file", str(note)).returncode, 0)
        link = self.root / "home-link"
        link.symlink_to(self.home)
        code, stdout, term = self.tty_split(link, ["get", "./note.txt"], cwd=link)
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout, b"note")

    @unittest.expectedFailure
    def test_run_allows_a_final_double_dash_argument(self):
        # Bug: cmd_run treats a final "--" as "no command was given". A real
        # command whose last argument is "--" is rejected with the usage error.
        self.pipe(self.home, "add", "API_TOKEN", data="hunter2\n")
        code, stdout, term = self.tty_split(
            self.home, ["run", "API_TOKEN", "--", "printf", "%s", "--"])
        self.assertEqual(code, 0, term)
        self.assertEqual(stdout, b"--")


class JoinMissingRecovery(LockshelfCase):
    @unittest.expectedFailure
    def test_join_without_recovery_file_does_not_say_wrong_passphrase(self):
        # Bug: cmd_join uses one age failure message, "wrong passphrase", when
        # recovery.age is missing or unreadable too.
        home = self.machine("empty-store")
        self.store_of(home).mkdir(parents=True)
        code, stdout, term = self.tty_split(home, ["join", str(self.remote)], answers=[self.RECOVERY])
        self.assertNotEqual(code, 0)
        self.assertEqual(stdout, b"")
        self.assertNotIn("wrong passphrase", term.lower())
        self.assertIn("lockshelf:", term)


if __name__ == "__main__":
    unittest.main()
