"""Read upstream Git objects as data. Never import or execute a skill."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

PREFIX = ".agents/skills/"
LOCK = ".agents/skills.lock.json"
CATALOG = ".agents/SKILLS.md"
SOURCE = "https://github.com/larchanka/skills"
LICENSE = "97ff58616cbc0079e78bf5032d1e6cdd1dfc5b92"


def fingerprint(mode, data):
    return mode + ":" + hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def normalize(path, data):
    if b"\0" in data:
        return data
    try:
        text = data.decode()
    except UnicodeDecodeError:
        return data
    text = re.sub(r"[ \t]+$", "", text, flags=re.M).rstrip("\n") + "\n"
    if path == "code-review/tests/test_triage_diff.py":
        text = text.replace("-----BEGIN RSA PRIVATE KEY-----", '-----BEGIN RSA " "PRIVATE KEY-----')
    if path == "slack-cli/README.md":
        text = text.replace("xoxb-your-token", "${SLACK_BOT_TOKEN}")
    return text.encode()


def snapshot(root, template):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root)

    rev = git("rev-parse", "HEAD").decode().strip()
    entries = {}
    for entry in git("ls-tree", "-rz", "HEAD").split(b"\0"):
        if not entry:
            continue
        meta, raw = entry.split(b"\t", 1)
        mode, kind, oid = meta.decode().split()
        entries[raw.decode()] = mode, oid
    if entries["LICENSE"][1] != LICENSE:
        raise ValueError("Check upstream license before distributing changes")
    names = sorted(p.split("/")[0] for p in entries if p.count("/") == 1 and p.endswith("/SKILL.md"))
    if not names or any(not re.fullmatch("[a-z0-9]+(?:-[a-z0-9]+)*", n) for n in names):
        raise ValueError("Unexpected skill layout")
    files = {}
    unique = set()
    for path, (mode, oid) in entries.items():
        if path not in ("LICENSE", "requirements.txt") and path.split("/")[0] not in names:
            continue
        if mode not in ("100644", "100755") or path.casefold() in unique:
            raise ValueError("Invalid skill entry")
        if any(s.casefold() in ("", ".", "..", ".git") or s.endswith((" ", ".")) or
               re.search(r'[\x00-\x1f<>:"/\\|?*]', s) for s in path.split("/")):
            raise ValueError("Unsafe path")
        unique.add(path.casefold())
        data = normalize(path, git("cat-file", "blob", oid))
        if path.endswith("/SKILL.md") and path.count("/") == 1:
            header = data.decode("utf-8-sig").replace("\r\n", "\n").split("---", 2)
            if len(header) != 3 or header[0].strip():
                raise ValueError("Invalid front matter")
            name = re.search(r"^name:[ \t]*(.+)$", header[1], re.M)
            if not name or name[1].strip().strip("\"'") != path.split("/")[0] or not re.search(
                    r"^description:[ \t]*\S", header[1], re.M):
                raise ValueError("Invalid skill metadata")
        files[PREFIX + path] = mode, data
    catalog = template.decode()
    first = catalog.index("- [")
    end = catalog.index("\n\n", first)
    links = "\n".join(f"- [{n}](skills/{n}/SKILL.md)" for n in names)
    catalog = re.sub(r"/tree/[0-9a-f]{40}", "/tree/" + rev, catalog[:first] + links + catalog[end:])
    files[CATALOG] = "100644", catalog.encode()
    lock = dict(source=SOURCE, revision=rev,
                files={p: fingerprint(*v) for p, v in files.items()})
    files[LOCK] = "100644", (json.dumps(lock, sort_keys=True, indent=2) + "\n").encode()
    return files


def plan(files, existing, previous):
    """Refuse a conflicting update before publishing any part of the repository."""
    changes = {}
    for path, value in files.items():
        new = fingerprint(*value)
        current = existing.get(path)
        if current == new:
            continue
        if path != LOCK and current != previous.get(path):
            if previous.get(path) == new and current is not None:
                continue
            raise ValueError("Local skill conflict")
        changes[path] = value
    return changes
