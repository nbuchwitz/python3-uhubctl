"""Utilities around uhubctl binary"""

import re
import subprocess

UHUBCTL_BINARY = "uhubctl"


class UHubCtl:
    _version = None

    @classmethod
    def version(cls) -> str:
        if cls._version is None:
            cmd = UHUBCTL_BINARY.split(" ")
            cmd.append("-v")

            result = subprocess.run(cmd, capture_output=True, text=True, check=True)

            cls._version = result.stdout.split("-", maxsplit=1)[0].strip()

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
        cmd = UHUBCTL_BINARY.split(" ")

        if not description and cls.supports_nodesc():
            cmd.append("-N")

        if args is not None:
            cmd += args

        try:
            result = subprocess.run(cmd, capture_output=True, check=True)
            stdout = result.stdout.decode()

            return stdout.split("\n")
        except subprocess.CalledProcessError as exc:
            stderr = exc.stderr.decode()

            if stderr.startswith("No compatible devices detected"):
                return []

            raise Exception(f"uhubctl failed: {stderr}") from exc
