# Agent project initializer

GitHub Actions utility that initializes new personal repositories with a portable set of agent instructions. Runs hourly on a standard Linux runner. Forks, archived repositories and previously recorded IDs are excluded. Target repositories are never checked out. Existing branch history is preserved.

The source repository supplies a bundle of 13 skills, agent entry points and a seen.json array of previously handled repository IDs. Set SOURCE_REPO, INIT_CLIENT_ID and INIT_PRIVATE_KEY as Actions secrets. Use a private GitHub App with repository contents write permission. Keep write access to this runner restricted to the owner.

Manual smoke mode checks runner availability without any installation credentials. A full manual run also tests initialization on three disposable local repositories before processing new projects.
