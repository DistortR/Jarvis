import json
import os
import selectors
import signal
import subprocess
from pathlib import Path
from time import monotonic


def run_command(argv, folder, confirm, stopped, input_text=None):
    if (not isinstance(argv, list) or not 1 <= len(argv) <= 40
            or any(not isinstance(arg, str) or "\x00" in arg or len(arg) > 4096 for arg in argv)
            or not argv[0] or not isinstance(folder, str) or not Path(folder).is_absolute()):
        raise ValueError("Expected a command argument list and an absolute working directory.")
    if input_text is not None and (not isinstance(input_text, str) or len(input_text) > 8192):
        raise ValueError("Text input must be at most 8192 characters.")
    home = Path.home().resolve()
    directory = Path(folder).resolve(strict=True)
    if not directory.is_relative_to(home) or not directory.is_dir():
        raise ValueError("Choose a working directory inside your home folder.")

    # Pin the directory during approval so a renamed path or symlink cannot change the grant.
    fd = os.open(directory, os.O_PATH | os.O_DIRECTORY | os.O_NOFOLLOW)
    input_fd = None
    try:
        review = {"argv": argv, "directory": str(directory), "network": False}
        if input_text is not None:
            review["standard_input"] = input_text
        details = json.dumps(review, indent=2)
        if not confirm or not confirm("Run command", details, "Run once"):
            return "Command declined, sir."
        if stopped():
            return "Command cancelled before execution, sir."
        command = [
            "/usr/bin/bwrap", "--unshare-all", "--die-with-parent", "--clearenv",
            "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin",
            "--symlink", "usr/lib", "/lib", "--symlink", "usr/lib", "/lib64",
            "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
            "--setenv", "PATH", "/usr/bin:/bin", "--setenv", "HOME", "/tmp",
            "--setenv", "LANG", "C.UTF-8",
            "--bind-fd", str(fd), str(directory), "--remount-ro", "/", "--chdir", str(directory), "--", *argv,
        ]
        if input_text is not None:
            input_fd = os.memfd_create("jarvis-command-input", os.MFD_CLOEXEC)
            os.write(input_fd, input_text.encode())
            os.lseek(input_fd, 0, os.SEEK_SET)
        with subprocess.Popen(command, stdin=input_fd if input_fd is not None else subprocess.DEVNULL,
                              stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, start_new_session=True, pass_fds=(fd,)) as process:
            deadline = monotonic() + 25
            output = bytearray()
            truncated = False
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(process.stdout, selectors.EVENT_READ)
                    while True:
                        if stopped():
                            return "Command cancelled. Inspect the folder for any partial changes, sir."
                        if monotonic() >= deadline:
                            return "Command timed out. Inspect the folder for any partial changes, sir."
                        if not selector.select(timeout=0.15):
                            if process.poll() is not None:
                                break
                            continue
                        chunk = os.read(process.stdout.fileno(), 4096)
                        if not chunk:
                            if process.poll() is not None:
                                break
                            selector.unregister(process.stdout)
                            continue
                        remaining = 4096 - len(output)
                        truncated |= len(chunk) > remaining
                        output.extend(chunk[:remaining])
                return json.dumps({"exit_code": process.returncode,
                                   "output": output.decode(errors="replace"), "truncated": truncated})
            finally:
                if process.poll() is None:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
    finally:
        if input_fd is not None:
            os.close(input_fd)
        os.close(fd)
