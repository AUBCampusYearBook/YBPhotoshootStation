# Contributing

Development takes place in
[AUBCampusYearBook/YBPhotoshootStation](https://github.com/AUBCampusYearBook/YBPhotoshootStation).
The Windows station and the future student portal have separate repositories.

## Access and responsibilities

Organization owners administer membership, repository settings, and version tags.
The Developers team has Write access to this repository: members can clone,
push feature branches, open and review pull requests, and merge approved changes.
Team membership does not grant organization administration.

## Everyday workflow

1. Update your local `main`, then create a short-lived branch such as
   `feature/roster-search` or `fix/camera-reconnect`.
2. Make one focused change. Add regression coverage for meaningful behaviour
   changes; documentation-only edits do not need new tests.
3. Push the branch and open a pull request targeting `main`.
4. Describe the problem, resulting behaviour, and validation. Get one approval
   from another contributor and resolve review conversations.
5. Wait for the `windows` check to pass. If the branch is behind `main`, update
   it and let CI run again.
6. Squash-merge the pull request. GitHub deletes the merged branch automatically.

New pushes dismiss earlier approvals. Direct pushes, force pushes, and deletion
of `main` are blocked for regular contributors. Organization owners retain a
bypass for repository administration and exceptional fixes; use the same PR
workflow for routine work.

## Local Windows setup

Use Python 3.11 and the locked dependencies used by CI:

```powershell
git clone https://github.com/AUBCampusYearBook/YBPhotoshootStation.git
cd YBPhotoshootStation
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-build.lock
.\.venv\Scripts\python.exe -m pip install --no-deps --no-build-isolation -e .
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe tools/check_public_tree.py
```

CI runs backend and GUI tests, checks the public source tree, builds the portable
app and installer, and smoke-tests both Windows packages.

## Private data and Canon SDK

Use generated students and images for tests. Keep student rosters, photographs,
database files, backup ZIPs, credentials, and Canon SDK binaries outside Git.
When reporting a bug, remove student details and secrets from logs and screenshots.
Canon SDK access remains separate; follow the setup instructions in the README.

## Releases

Organization owners create `v*` version tags after checking the intended commit
and passing CI. Version-tag creation, changes, and deletion are protected. The
tag workflow tests and builds the application before publishing a preview release.
Existing releases from before the organization import remain available in the
[original release archive](https://github.com/Jiany-S/aub-yearbook-station/releases).

The student-facing website, student accounts, photo preferences, and quotes will
be developed in the portal repository. Shared interfaces can be documented here
without combining the two applications' release cycles.
