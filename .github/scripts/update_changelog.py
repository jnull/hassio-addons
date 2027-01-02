#!/usr/bin/env python3
"""Add the current version of an app to its CHANGELOG.md, if it is missing.

Renovate raises the version of an app, but can't describe the update. This
compares the pinned versions with those of the last version in the changelog.
An entry you write yourself is never changed.

Usage: update_changelog.py <app folder>
"""

import re
import subprocess
import sys
from pathlib import Path

# Name and release notes of what the apps pin. Without an entry here, an update
# is listed with the name from the Dockerfile or requirements.in.
KNOWN = {
    "docker.io/semaphoreui/semaphore": (
        "Semaphore UI",
        "https://github.com/semaphoreui/semaphore/releases/tag/v{version}",
    ),
    "ghcr.io/getsops/sops": (
        "sops",
        "https://github.com/getsops/sops/releases/tag/v{version}",
    ),
    "ansible-core": (
        "ansible-core",
        "https://github.com/ansible/ansible/blob/v{version}/changelogs/CHANGELOG-v{minor}.rst",
    ),
    "libpass": ("libpass", "https://pypi.org/project/libpass/{version}/"),
    "requests": ("requests", "https://pypi.org/project/requests/{version}/"),
}


def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout


def show(commit, path):
    """The file in that commit, or nothing if it did not exist."""
    result = subprocess.run(["git", "show", f"{commit}:{path}"], capture_output=True, text=True)
    return result.stdout if result.returncode == 0 else ""


def app_version(config):
    match = re.search(r'^version:\s*"?([\w.+-]+)"?\s*$', config, re.MULTILINE)
    return match[1] if match else None


def pins(commit, app):
    """The pinned images and Python packages, in the order of the files."""
    images = re.findall(
        r"^FROM\s+([\w./-]+):v?([\d.]+)", show(commit, f"{app}/Dockerfile"), re.MULTILINE
    )
    packages = re.findall(
        r"^([\w.-]+)==([\w.]+)", show(commit, f"{app}/requirements.in"), re.MULTILINE
    )
    return dict(images + packages)


def commit_of(version, app):
    """The newest commit on this branch in which the app had that version."""
    path = f"{app}/config.yaml"
    for commit in git("log", "--first-parent", "--format=%H", "--", path).split():
        if app_version(show(commit, path)) == version:
            return commit
    sys.exit(f"{app}: no commit has version {version}, the last one in the changelog")


def describe(old, new):
    lines = []
    for pin, version in new.items():
        if old.get(pin) == version:
            continue
        name, url = KNOWN.get(pin, (pin, None))
        text = f"{name} {version}"
        if url:
            text = f"[{text}]({url.format(version=version, minor='.'.join(version.split('.')[:2]))})"
        lines.append(f"- Update {text}" if pin in old else f"- Add {text}")
    lines += [f"- Remove {KNOWN.get(pin, (pin,))[0]}" for pin in old if pin not in new]
    return lines or ["- Maintenance update, the main components keep their versions"]


def main(app):
    path = Path(app, "CHANGELOG.md")
    changelog = path.read_text(encoding="utf-8")
    version = app_version(show("HEAD", f"{app}/config.yaml"))
    documented = re.findall(r"^## ([\w.+-]+)", changelog, re.MULTILINE)
    if not version or not documented:
        sys.exit(f"{app}: no version in config.yaml or CHANGELOG.md")
    if version in documented:
        print(f"{app}: {version} is in the changelog")
        return

    lines = describe(pins(commit_of(documented[0], app), app), pins("HEAD", app))
    entry = "\n".join([f"## {version}", "", *lines, "", ""])
    start = changelog.index(f"## {documented[0]}")
    path.write_text(changelog[:start] + entry + changelog[start:], encoding="utf-8")
    print(entry)


if __name__ == "__main__":
    main(sys.argv[1].rstrip("/"))
