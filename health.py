"""Run periodic integration checks and publish only their public run reference."""
import base64
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import sys

REPORT = Path("HEALTH.md")
INTERVAL = dt.timedelta(days=28)


def due(previous, today):
    return previous is None or today - previous >= INTERVAL


def main():
    today = dt.datetime.now(dt.timezone.utc).date()
    previous = None
    if REPORT.exists():
        previous = dt.date.fromisoformat(REPORT.read_text().splitlines()[2].split()[-1])
    check = due(previous, today)
    if not check and os.environ["GITHUB_EVENT_NAME"] != "workflow_dispatch":
        print("Periodic checks are current.")
        return
    env = os.environ.copy()
    env.pop("GH_TOKEN", None)
    subprocess.run([sys.executable, "-B", "test_sync.py"], env=env, check=True)
    if not check:
        print("Verified again. Existing report is current.")
        return

    repo = os.environ["GITHUB_REPOSITORY"]
    run_id = int(os.environ["GITHUB_RUN_ID"])
    report = (
        "# Project initializer checks\n\n"
        f"Verified in UTC on {today}\n\n"
        f"[Workflow run](https://github.com/{repo}/actions/runs/{run_id})\n\n"
        "The current skills loaded in disposable repositories with an empty history, "
        "an existing main branch and a different default branch. "
        "Existing instructions survived and a second pass created no extra commit.\n"
    )
    payload = dict(branch="main", message=f"test: record repository initialization checks for {today}",
                   content=base64.b64encode(report.encode()).decode())
    if REPORT.exists():
        payload["sha"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD:HEALTH.md"], text=True).strip()
    subprocess.run(["gh", "api", "--method", "PUT", f"repos/{repo}/contents/{REPORT}",
                    "--input", "-", "--silent"], input=json.dumps(payload).encode(), check=True)


if __name__ == "__main__":
    main()
