"""End-to-end test with dummy secrets in throwaway home folders. Runs on macOS and Linux.

On a Mac the test makes its own Secure Enclave key that needs no Touch ID.
"""
import os
import pty
import select
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

CLI = str(Path(__file__).resolve().parent.parent / "bin" / "lockshelf")
RECOVERY, DEVICE = "correct horse test", "device pass"


class EndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.remote = self.root / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True)

    def machine(self, name):
        home = self.root / name
        (home / ".config/lockshelf").mkdir(parents=True)
        if sys.platform == "darwin":
            subprocess.run(["age-plugin-se", "keygen", "--pq", "--access-control", "none", "-o",
                            str(home / ".config/lockshelf/enclave.txt")], check=True, capture_output=True)
        return home

    def env(self, home):
        return {"HOME": str(home), "PATH": os.environ["PATH"], "TERM": "dumb"}

    def pipe(self, home, *args, data=""):
        return subprocess.run([CLI, *args], input=data, text=True, capture_output=True, env=self.env(home))

    def tty(self, home, *args, answers=(DEVICE,)):
        """Runs the command on a terminal, answering passphrase prompts in order."""
        answers, seen, buf, start = list(answers), b"", b"", time.time()
        pid, fd = pty.fork()
        if pid == 0:
            os.execve(CLI, [CLI, *args], self.env(home))
        while time.time() - start < 90:
            if select.select([fd], [], [], 0.5)[0]:
                try:
                    data = os.read(fd, 4096)
                except OSError:
                    break
                if not data:
                    break
                seen += data
                buf += data
            low = buf.lower().rstrip()
            if answers and low.endswith(b":") and (b"enter passphrase" in low or b"confirm passphrase" in low):
                time.sleep(0.2)
                os.write(fd, answers.pop(0).encode() + b"\n")
                buf = b""
        return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), seen.decode(errors="replace")

    def test_two_machines(self):
        one = self.machine("one")
        code, out = self.tty(one, "init", str(self.remote), answers=[RECOVERY] * 3 + [DEVICE] * 2)
        self.assertEqual(code, 0, out)

        self.assertEqual(self.pipe(one, "add", "API_TOKEN", data="hunter2\n").returncode, 0)
        self.assertNotEqual(self.pipe(one, "add", "../evil", data="x").returncode, 0)
        (one / "proj").mkdir()
        (one / "proj/.env").write_text('export A=1\nB="two words"\nC=x # note\n')
        (one / "proj/tool").write_text("#!/bin/sh\n")
        (one / "proj/tool").chmod(0o755)
        self.assertIn("Saved 2 files", self.pipe(one, "file", str(one / "proj")).stdout)
        code, out = self.tty(one, "run", "API_TOKEN", "proj/.env", "--", "sh", "-c", 'echo "[$API_TOKEN|$A|$B|$C]"')
        self.assertIn("[hunter2|1|two words|x]", out)

        for f in (one / ".local/share/lockshelf").rglob("*"):
            if f.is_file():
                self.assertNotIn(b"hunter2", f.read_bytes(), f)

        two = self.machine("two")
        self.assertNotEqual(self.tty(two, "join", str(self.remote), answers=["wrong"])[0], 0)
        code, out = self.tty(two, "join", str(self.remote), answers=[RECOVERY, DEVICE, DEVICE])
        self.assertEqual(code, 0, out)
        self.assertIn("hunter2", self.tty(two, "get", "API_TOKEN")[1])

        (two / "proj").mkdir()
        (two / "proj/.env").write_text("mine")
        self.assertEqual(self.tty(two, "restore")[0], 0)
        self.assertEqual((two / "proj/.env").read_text(), "mine")   # existing files are kept
        self.assertTrue(os.access(two / "proj/tool", os.X_OK))

        self.assertEqual(self.pipe(two, "rm", "API_TOKEN").returncode, 0)
        self.assertEqual(self.pipe(one, "sync").returncode, 0)
        self.assertNotIn("API_TOKEN", self.pipe(one, "ls").stdout)


if __name__ == "__main__":
    unittest.main()
