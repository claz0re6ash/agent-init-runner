# Agent project initializer

GitHub Actions utility that initializes new personal repositories with a portable set of agent instructions. Runs hourly on a standard Linux runner. Forks, archived repositories and previously recorded IDs are excluded. Target repositories are never checked out. Existing branch history is preserved.

The source repository supplies a bundle of 13 skills, agent entry points and a seen.json array of previously handled repository IDs. Set SOURCE_REPO, INIT_CLIENT_ID and INIT_PRIVATE_KEY as Actions secrets. Use a private GitHub App with repository contents write permission. Keep write access to this runner restricted to the owner.

Manual smoke mode checks runner availability without any installation credentials. A full manual run also tests initialization on three disposable local repositories before processing new projects.

Every 28 days the first available run checks three disposable repositories and commits a [verification report](HEALTH.md) to main. This records repository activity before GitHub's 60-day inactivity threshold. Manual full runs repeat the tests without refreshing a current report. The report contains only the date, a public workflow link and the scenarios verified.

## Skill updates

The hourly job reads [larchanka/skills](https://github.com/larchanka/skills) from main into a bare Git repository. It never runs code from that source. Directories with a root SKILL.md, their resources, the license and Python requirements go to .agents/skills. The catalog and .agents/skills.lock.json record the revision and installed file hashes. New projects get the current bundle and the owner rules. Existing projects get skill changes only.

When the reference lock changes, each eligible project is checked. A full manual run also reconciles unchanged versions. The reference is committed last, so failures trigger a retry. Existing custom files and retired upstream files are retained. A conflicting local edit blocks the affected repository. Resolve the file in main and rerun. Protected branches are respected. Changes in upstream licensing or unsupported paths stop ingestion for review. Review third-party instructions before using tools with sensitive access.
