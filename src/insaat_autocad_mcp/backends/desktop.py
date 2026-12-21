"""Start desktop CAD programs with the user's normal Windows environment."""

import os
import subprocess
from contextlib import suppress
from pathlib import Path


def environment():
    """AI apps may pass their tools only a few variables. AutoCAD needs the rest for its profile."""
    env = dict(os.environ)
    if os.name == "nt":
        with suppress(Exception):
            import win32api
            import win32con
            import win32profile
            import win32security

            token = win32security.OpenProcessToken(
                win32api.GetCurrentProcess(), win32con.TOKEN_QUERY | win32con.TOKEN_DUPLICATE
            )
            known = {k.upper() for k in env}
            for key, value in win32profile.CreateEnvironmentBlock(token, False).items():
                if key.upper() not in known:
                    env[key] = value
    return env


def program_folders():
    env = {k.upper(): v for k, v in environment().items()}
    options = [
        env.get("PROGRAMW6432"),
        env.get("PROGRAMFILES"),
        env.get("PROGRAMFILES(X86)"),
        r"C:\Program Files",
    ]
    return [Path(p) for p in dict.fromkeys(o for o in options if o)]


def run(arguments, cwd, timeout):
    """Never lend the program our stdin. It carries the conversation with the AI app."""
    return subprocess.run(
        [str(a) for a in arguments],
        cwd=cwd,
        env=environment(),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=timeout,
        check=False,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
