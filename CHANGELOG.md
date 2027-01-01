# Changelog

## 1.6.1 — MEGA compatibility fix (2027-01-01)

- Accept MEGAcmd’s absolute folder-path heading in long handle listings, including empty directories.
- Preserve fail-closed behavior on unexpected output, repeated sections and ambiguous entries.
- Added regression tests for the exact macOS listing structure.

## 1.6.0 — optional MEGA backup (2027-01-01)

- Background one-way backup of completed books, preserving language and category folders.
- Incremental changed-file updates and rename matching; retain previous versions and deleted books in cloud archives.
- Quota, backup progress, pause, cloud verification, safe missing-book restoration, and fail-closed account/folder checks.
- Optional official MEGA CMD dependency; no MEGA password stored in Book Workflow Manager.
- Added simulated transfer tests. Live MEGA and native macOS testing remain required.

## 1.5.0 — legal documentation and source availability (2026-12-27)

- Added or clarified license, third-party notices, privacy, responsible-use and vulnerability-reporting documentation.
- Existing MIT license and app code retained.

See [release history](https://github.com/thematsur/book-workflow-manager/releases) and repository history for earlier releases.
