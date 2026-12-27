import subprocess

from devhub import auth


class Done:
    def __init__(self, code, out):
        self.returncode, self.stdout = code, out


def test_env_vars_win_in_order(monkeypatch):
    monkeypatch.setattr(auth.shutil, "which", lambda name: "/usr/bin/gh")
    never = lambda *a, **k: (_ for _ in ()).throw(AssertionError("gh should not run"))  # noqa: E731
    assert auth.resolve({"GITHUB_TOKEN": " a ", "GH_TOKEN": "b"}, run=never) == ("a", "GITHUB_TOKEN")
    assert auth.resolve({"GH_TOKEN": "b"}, run=never) == ("b", "GH_TOKEN")


def test_falls_back_to_the_gh_cli(monkeypatch):
    monkeypatch.setattr(auth.shutil, "which", lambda name: "/usr/bin/gh")
    seen = []

    def run(cmd, **kw):
        seen.append(cmd)
        return Done(0, "gho_example\n")

    assert auth.resolve({}, run=run) == ("gho_example", "gh auth token")
    assert seen == [["/usr/bin/gh", "auth", "token"]]


def test_no_token_anywhere_is_anonymous(monkeypatch):
    monkeypatch.setattr(auth.shutil, "which", lambda name: "/usr/bin/gh")
    assert auth.resolve({}, run=lambda *a, **k: Done(1, "")) == ("", "none")

    def boom(*a, **k):
        raise subprocess.TimeoutExpired("gh", 10)

    assert auth.resolve({}, run=boom) == ("", "none")
    monkeypatch.setattr(auth.shutil, "which", lambda name: None)
    assert auth.resolve({}) == ("", "none")
    monkeypatch.setattr(auth.shutil, "which", lambda name: "/usr/bin/gh")
    assert auth.resolve({"DEVHUB_NO_GH_CLI": "1"}, run=boom) == ("", "none")
