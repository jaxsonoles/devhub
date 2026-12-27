import sys
from pathlib import Path

import httpx
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from devhub import config  # noqa: E402
from devhub.github import GitHub  # noqa: E402
from devhub.poller import Poller  # noqa: E402
from devhub.store import Store  # noqa: E402


def hub_config(tmp_path: Path, apps: list[dict] | None = None, **settings) -> config.HubConfig:
    data = {
        "settings": {"db_path": str(tmp_path / "hub.db"), "static_dir": str(tmp_path / "no-frontend"), **settings},
        "apps": apps or [
            {"id": "web", "name": "Web", "repos": ["o/web", "o/shared"], "docs": ["README.md", "docs/*.md"],
             "health": [{"name": "Site", "url": "https://example.com"}]},
            {"id": "cli", "name": "CLI", "repos": ["o/cli", "o/shared"],
             "labels": {"needs_you": ["blocked-on-me"]}},
        ],
    }
    return config.parse(data)


def make_poller(tmp_path: Path, handler=None, cfg: config.HubConfig | None = None) -> Poller:
    cfg = cfg or hub_config(tmp_path)
    handler = handler or (lambda r: httpx.Response(404, json={}))
    return Poller(cfg, Store(cfg.db_path), GitHub("t", transport=httpx.MockTransport(handler)))


@pytest.fixture
def poller(tmp_path):
    return make_poller(tmp_path)
