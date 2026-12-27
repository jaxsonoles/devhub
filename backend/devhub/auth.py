"""Find a GitHub token at runtime. It is never written to disk, logged, or sent
to the browser.

Order: $GITHUB_TOKEN, then $GH_TOKEN, then `gh auth token` (the GitHub CLI's
signed-in account). No token still works for public repos, at GitHub's much
lower anonymous rate limit (60 requests/hour).
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess

log = logging.getLogger("devhub.token")


def resolve(env: dict[str, str] | None = None, run=subprocess.run) -> tuple[str, str]:
    """Return (token, where it came from). The token may be empty."""
    env = os.environ if env is None else env
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        if value := (env.get(name) or "").strip():
            return value, name
    if env.get("DEVHUB_NO_GH_CLI") != "1" and (gh := shutil.which("gh")):
        try:
            out = run([gh, "auth", "token"], capture_output=True, text=True, timeout=10, check=False)
        except (OSError, subprocess.TimeoutExpired):
            out = None
        if out is not None and out.returncode == 0 and (value := out.stdout.strip()):
            return value, "gh auth token"
    return "", "none"
