"""Utilities around uhubctl binary"""

import re
import shlex
import subprocess

UHUBCTL_BINARY = "uhubctl"

# Seconds to wait for uhubctl, None for no limit
TIMEOUT = 60


class UsbHubError(Exception):
    """uhubctl failed or returned an unexpected result"""


class UHubCtl:
    _version = None

    @staticmethod
    def _run(args: list) -> str:
        """
        Run uhubctl and return its output
        """
        cmd = shlex.split(UHUBCTL_BINARY) + args

        # subprocess.run() would wait for uhubctl even after a timeout. We can't kill it if it runs
        # with sudo or hangs in the kernel.
        # pylint: disable-next=consider-using-with
        process = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            stdout, stderr = process.communicate(timeout=TIMEOUT)
        except subprocess.TimeoutExpired as exc:
            try:
                process.kill()
                process.wait(timeout=1)
            except (PermissionError, subprocess.TimeoutExpired):
                pass
            raise UsbHubError(f"uhubctl did not finish within {TIMEOUT} seconds") from exc

        if process.returncode != 0:
            message = stderr.decode(errors="replace")

            if message.startswith("No compatible devices detected"):
                return ""

            raise UsbHubError(f"uhubctl failed: {message}")

        return stdout.decode(errors="replace")

    @classmethod
    def version(cls) -> str:
        if cls._version is None:
            cls._version = cls._run(["-v"]).split("-", maxsplit=1)[0].strip()

        return cls._version

    @classmethod
    def supports_nodesc(cls) -> bool:
        """
        Check for -N (skip device descriptions), added in uhubctl 2.5.0
        """
        match = re.match(r"(\d+)\.(\d+)", cls.version())

        return match is not None and (int(match.group(1)), int(match.group(2))) >= (2, 5)

    @classmethod
    def exec(cls, args: list = None, description: bool = False) -> list:
        cmd = []

        if not description and cls.supports_nodesc():
            cmd.append("-N")

        if args is not None:
            cmd += args

        stdout = cls._run(cmd)

        return stdout.split("\n") if stdout else []
