"""Shared fixtures for lockshelf CLI tests.

Secrets stay in a throwaway HOME. Nothing here reads or writes the real home
directory, keychain, or network. On a Mac, machine() plants a Secure Enclave
key with access control "none" so tests never wait for Touch ID. On Linux the
same flows use the device passphrase.
"""
import importlib.machinery
import importlib.util
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

CLI = str(Path(__file__).resolve().parent.parent / "bin" / "lockshelf")
RECOVERY, DEVICE = "correct horse test", "device pass"


def load_cli():
    """Import bin/lockshelf without executing main()."""
    name = "lockshelf_cli"
    cached = sys.modules.get(name)
    if cached is not None:
        return cached
    loader = importlib.machinery.SourceFileLoader(name, CLI)
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    loader.exec_module(module)
    return module


class LockshelfCase(unittest.TestCase):
    RECOVERY = RECOVERY
    DEVICE = DEVICE

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.remote = self.root / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(self.remote)], check=True)

    def machine(self, name):
        home = self.root / name
        conf = home / ".config/lockshelf"
        conf.mkdir(parents=True, exist_ok=True)
        enclave = conf / "enclave.txt"
        if sys.platform == "darwin" and not enclave.exists():
            subprocess.run(
                ["age-plugin-se", "keygen", "--pq", "--access-control", "none", "-o", str(enclave)],
                check=True, capture_output=True)
        return home

    def env(self, home, path=None):
        # A fresh environment: do not leak LOCKSHELF_STORE, gh tokens, or the real HOME.
        return {"HOME": str(home), "PATH": path or os.environ["PATH"], "TERM": "dumb"}

    def path_with(self, *names):
        """PATH of symlinks for exactly these tools. Keeps gh and clipboard tools out."""
        bindir = self.root / ("bin-" + "-".join(names))
        bindir.mkdir(exist_ok=True)
        for name in names:
            src = shutil.which(name)
            self.assertIsNotNone(src, f"{name} is not on PATH")
            dest = bindir / name
            if not dest.exists():
                dest.symlink_to(src)
        return str(bindir)

    def tool_path(self):
        names = ["age", "age-keygen", "git", "python3", "sh"]
        if sys.platform == "darwin":
            names.append("age-plugin-se")
        return self.path_with(*names)

    def pipe(self, home, *args, data="", cwd=None, path=None):
        return subprocess.run(
            [CLI, *args], input=data, text=True, capture_output=True,
            env=self.env(home, path), cwd=cwd)

    def tty(self, home, *args, answers=None, any_prompt=False, cwd=None, path=None):
        """Run the command on a terminal, answering prompts in order.

        Returns (exit_code, combined_output). Passphrase prompts are answered
        by default; any_prompt also answers other prompts that end with ':'.
        """
        if answers is None:
            answers = (self.DEVICE,)
        answers, seen, buf, start = list(answers), b"", b"", time.time()
        pid, fd = pty.fork()
        if pid == 0:
            try:
                if cwd:
                    os.chdir(cwd)
                os.execve(CLI, [CLI, *args], self.env(home, path))
            except OSError:
                os._exit(127)
        try:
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
                if answers and low.endswith(b":") and (
                    any_prompt or b"enter passphrase" in low or b"confirm passphrase" in low
                ):
                    time.sleep(0.2)
                    os.write(fd, answers.pop(0).encode() + b"\n")
                    buf = b""
            else:
                os.kill(pid, 9)
                os.waitpid(pid, 0)
                raise AssertionError("timed out:\n" + seen.decode(errors="replace"))
            return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), seen.decode(errors="replace")
        finally:
            try:
                os.close(fd)
            except OSError:
                pass

    def tty_split(self, home, args, answers=None, any_prompt=False, cwd=None, path=None):
        """Like tty(), but stdout is a pipe so prompts stay off the secret stream.

        Returns (exit_code, stdout_bytes, terminal_text).
        """
        if answers is None:
            answers = (self.DEVICE,)
        answers, buf, start = list(answers), b"", time.time()
        out_r, out_w = os.pipe()
        pid, fd = pty.fork()
        if pid == 0:
            try:
                os.close(out_r)
                os.dup2(out_w, 1)
                os.close(out_w)
                if cwd:
                    os.chdir(cwd)
                os.execve(CLI, [CLI, *list(args)], self.env(home, path))
            except OSError:
                os._exit(127)
        os.close(out_w)
        os.set_blocking(out_r, False)
        os.set_blocking(fd, False)
        stdout, term = b"", b""
        try:
            while time.time() - start < 90:
                readable, _, _ = select.select([fd, out_r], [], [], 0.4)
                if fd in readable:
                    try:
                        data = os.read(fd, 4096)
                    except OSError:
                        data = b""
                    if data:
                        term += data
                        buf += data
                if out_r in readable:
                    try:
                        data = os.read(out_r, 4096)
                    except OSError:
                        data = b""
                    if data:
                        stdout += data
                low = buf.lower().rstrip()
                if answers and low.endswith(b":") and (
                    any_prompt or b"enter passphrase" in low or b"confirm passphrase" in low
                ):
                    time.sleep(0.2)
                    os.write(fd, answers.pop(0).encode() + b"\n")
                    buf = b""
                wpid, status = os.waitpid(pid, os.WNOHANG)
                if wpid:
                    deadline = time.time() + 0.5
                    while time.time() < deadline:
                        readable, _, _ = select.select([fd, out_r], [], [], 0.1)
                        if not readable:
                            break
                        if fd in readable:
                            try:
                                data = os.read(fd, 4096)
                            except OSError:
                                data = b""
                            if data:
                                term += data
                        if out_r in readable:
                            try:
                                data = os.read(out_r, 4096)
                            except OSError:
                                data = b""
                            if data:
                                stdout += data
                    return os.waitstatus_to_exitcode(status), stdout, term.decode(errors="replace")
            os.kill(pid, 9)
            os.waitpid(pid, 0)
            raise AssertionError(
                f"timed out running {args}\nstdout={stdout!r}\n{term.decode(errors='replace')}")
        finally:
            for desc in (fd, out_r):
                try:
                    os.close(desc)
                except OSError:
                    pass

    def init_autogenerated(self, home, *args, path=None):
        """Press Enter at the recovery prompt so age generates a passphrase.

        Returns (exit_code, passphrase or None, combined_output).
        """
        pid, fd = pty.fork()
        if pid == 0:
            try:
                os.execve(CLI, [CLI, *args], self.env(home, path))
            except OSError:
                os._exit(127)
        seen, buf, start = b"", b"", time.time()
        generated, confirmed, device_sent = None, False, 0
        try:
            while time.time() - start < 90:
                if select.select([fd], [], [], 0.4)[0]:
                    try:
                        data = os.read(fd, 4096)
                    except OSError:
                        break
                    if not data:
                        break
                    seen += data
                    buf += data
                match = re.search(rb'using autogenerated passphrase "([^"]+)"', seen)
                if match and generated is None:
                    generated = match.group(1)
                low = buf.lower().rstrip()
                prompted = low.endswith(b":") and (
                    b"enter passphrase" in low or b"confirm passphrase" in low)
                if prompted:
                    time.sleep(0.2)
                    if generated is None and b"confirm passphrase" not in low:
                        os.write(fd, b"\n")
                        buf = b""
                    elif generated is not None and not confirmed and b"confirm passphrase" not in low:
                        os.write(fd, generated + b"\n")
                        confirmed = True
                        buf = b""
                    elif confirmed and device_sent < 2:
                        os.write(fd, (self.DEVICE + "\n").encode())
                        device_sent += 1
                        buf = b""
            else:
                os.kill(pid, 9)
                os.waitpid(pid, 0)
                raise AssertionError("timed out:\n" + seen.decode(errors="replace"))
            code = os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1])
        finally:
            try:
                os.close(fd)
            except OSError:
                pass
        phrase = generated.decode() if generated else None
        return code, phrase, seen.decode(errors="replace")

    def init_home(self, name="one", remote=None, home=None):
        if home is None:
            home = self.machine(name)
        url = str(self.remote if remote is None else remote)
        code, stdout, term = self.tty_split(
            home, ["init", url], answers=[self.RECOVERY] * 3 + [self.DEVICE] * 2)
        self.assertEqual(code, 0, term)
        self.assertIn("Ready and synced. Try: lockshelf add NAME", stdout.decode())
        return home

    def secret(self, home, name):
        code, stdout, term = self.tty_split(home, ["get", name])
        self.assertEqual(code, 0, term)
        return stdout

    def assert_exact_error(self, proc, message):
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(proc.stderr, f"lockshelf: {message}\n")

    def store_of(self, home):
        return home / ".local/share/lockshelf"

    def store_git(self, home, *args):
        return subprocess.run(
            ["git", "-C", str(self.store_of(home)), *args],
            capture_output=True, text=True, check=True)
