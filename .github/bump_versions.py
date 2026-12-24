#!/usr/bin/env python3
"""Bump the apps that track an upstream GitHub release.

For each app: read the latest release tag from GitHub, strip a leading "v" for
the app version, and update `version:` in config.yaml and `ARG UPSTREAM_VERSION=`
in the Dockerfile. Exits 0 with no edits when everything is already current.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

APPS = [
    {"repo": "open-webui/open-webui", "dir": "open_webui"},
    {"repo": "open-webui/open-terminal", "dir": "open_terminal"},
]


def latest_release(repo: str) -> str:
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "hassio-addons-bump", "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.load(response)["tag_name"]


def bump(app: dict) -> bool:
    tag = latest_release(app["repo"])
    version = tag[1:] if tag.startswith("v") else tag
    changed = False

    config_path = ROOT / app["dir"] / "config.yaml"
    config = config_path.read_text()
    match = re.search(r'(?m)^version:\s*"?([^"\n]+?)"?\s*$', config)
    # App versions carry a local revision suffix (0.14.3-2); compare the
    # upstream base only so the daily run does not strip the suffix.
    current_base = re.sub(r'-\d+$', '', match.group(1)) if match else None
    if current_base != version:
        config_new = re.sub(r'(?m)^version:\s*"?[^"\n]+"?\s*$', f'version: "{version}"', config, count=1)
        config_path.write_text(config_new)
        changed = True

    dockerfile_path = ROOT / app["dir"] / "Dockerfile"
    dockerfile = dockerfile_path.read_text()
    if not re.search(r'(?m)^ARG UPSTREAM_VERSION=', dockerfile):
        print(f"{app['dir']}: ARG UPSTREAM_VERSION line not found", file=sys.stderr)
        print("::error::UPSTREAM_VERSION ARG missing in " + str(dockerfile_path))
        return changed
    dockerfile_new = re.sub(
        r'(?m)^ARG UPSTREAM_VERSION=\S+\s*$', f'ARG UPSTREAM_VERSION={version}', dockerfile, count=1
    )
    if dockerfile_new != dockerfile:
        dockerfile_path.write_text(dockerfile_new)
        changed = True

    print(f"{app['dir']}: {version} ({'updated' if changed else 'already current'})")
    return changed


def main() -> int:
    for app in APPS:
        bump(app)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
