"""Exercise a simulated upstream update without credentials or network access."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from skills import CATALOG, PREFIX, fingerprint, plan, snapshot


class Updates(unittest.TestCase):
    def test_conflict(self):
        path = PREFIX + "example/SKILL.md"
        desired = {path: ("100644", b"upstream")}
        with self.assertRaises(ValueError):
            plan(desired, {path: "edited"}, {path: "original"})
        self.assertFalse(plan(desired, {path: "edited"}, {path: fingerprint(*desired[path])}))

    def test_change_and_add(self):
        def git(root, *args):
            return subprocess.check_output(["git", "-c", "core.autocrlf=false", "-c",
                "user.name=Test", "-c", "user.email=test@example.com", *args], cwd=root)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, target = root / "source", root / "target"
            source.mkdir()
            target.mkdir()
            for repo in [source, target]:
                git(repo, "init", "-q", "-b", "main")
            license_data = git(os.environ["UPSTREAM_DIR"], "show", "HEAD:LICENSE")
            (source / "LICENSE").write_bytes(license_data)
            def publish(name, text):
                directory = source / name
                directory.mkdir(exist_ok=True)
                (directory / "SKILL.md").write_bytes(
                    f"---\nname: {name}\ndescription: testing\n---\n{text}\n".encode())
                git(source, "add", ".")
                git(source, "commit", "-qm", "test update")

            publish("first", "initial")
            template = b"/tree/" + b"0"*40 + b"\n- [first](skills/first/SKILL.md)\n\nend"
            before = snapshot(source, template)
            publish("first", "updated")
            publish("second", "new")
            after = snapshot(source, template)
            self.assertIn(b"skills/second/", after[CATALOG][1])
            git(source, "update-index", "--add", "--cacheinfo", "120000",
                git(source, "rev-parse", "HEAD:LICENSE").decode().strip(), "first/link")
            git(source, "commit", "-qm", "unsafe link")
            with self.assertRaises(ValueError):
                snapshot(source, template)
            with patch.dict(os.environ, GITHUB_REPOSITORY_OWNER="test", GITHUB_REPOSITORY_OWNER_ID="1",
                            SOURCE_REPO="test", BUNDLE_DIR=temp):
                import sync
                url = target.as_uri()
                git(target, "symbolic-ref", "HEAD", "refs/heads/idle")
                with patch.object(sync, "bundle", return_value=before):
                    sync.bootstrap(url, "main")
                with patch.object(sync, "latest", return_value=after):
                    sync.bootstrap(url, "main", update=True)
                    for path in after:
                        self.assertEqual(git(target, "show", "main:" + path), after[path][1])
                    self.assertEqual(sync.bootstrap(url, "main", update=True), "already configured")



if __name__ == "__main__":
    unittest.main()
