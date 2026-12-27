"""`python -m devhub [--config hub.yaml] [--host 127.0.0.1] [--port 8770]`"""

from __future__ import annotations

import argparse
import os
import sys

import uvicorn

from .config import ConfigError, load


def main() -> None:
    parser = argparse.ArgumentParser(prog="devhub", description="Read-only dashboard over the GitHub repos behind your apps.")
    parser.add_argument("--config", default=os.environ.get("HUB_CONFIG", "hub.yaml"), help="path to hub.yaml")
    parser.add_argument("--host", default=os.environ.get("HUB_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("HUB_PORT", "8770")))
    parser.add_argument("--check", action="store_true", help="validate the config and exit")
    args = parser.parse_args()
    try:
        cfg = load(args.config)
    except ConfigError as exc:
        sys.exit(f"devhub: {exc}")
    if args.check:
        print(f"{cfg.source}: {len(cfg.apps)} app(s), {len(cfg.repos)} repo(s): OK")
        for a in cfg.apps:
            print(f"  {a.id}: {', '.join(a.repos)} ({len(a.health)} health checks, {len(a.docs)} doc patterns)")
        return
    os.environ["HUB_CONFIG"] = str(cfg.source)
    uvicorn.run("devhub.main:build", factory=True, host=args.host, port=args.port, log_level="info")


if __name__ == "__main__":
    main()
