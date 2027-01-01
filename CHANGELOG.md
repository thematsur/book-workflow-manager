# Changelog

## 1.6.4 — macOS installer test fix (2027-01-01)

- Compare additional Word file identity rather than literal path spelling, including a symlink alias regression check. Fix the false installation failure on macOS when temporary paths use /var versus /private/var. No changes to book files, MEGA behavior or publication.

## 1.6.3 — background PDF checks and additional Word files (2027-01-01)

- Compile and sign a separate CLI helper for native PDF and mockup tasks so checks do not relaunch the graphical app. Start PDF checks after catalog display, reduce worker priority, and add persistent pause/resume.
- Allow distinctly named additional DOC/DOCX documents when one uniquely matching main file exists. Back up and restore both in MEGA, display auxiliary files separately, preserve their names, and publish only the main document. Ambiguous main files remain blocked.
- Show temporary Office filenames in MEGA editing-lock errors without automatically deleting them.


## 1.6.2 — MEGA recovery, PDF checks and EPUB branding (2027-01-01)

- MEGA: escape unsupported cloud path components without renaming local books; restore original file names from the catalog.
- MEGA: repair only failed books, verify existing cloud bytes before resuming interrupted uploads; retain ambiguous records for review.
- MEGA: stop a batch when the daemon is unresponsive, retry read-only commands, resume on reconnection, and offer an explicit verified-daemon restart.
- MEGA: show clear completed/paused/interrupted states, live counts and periodic quota refresh.

- Disable native spell correction and automatic text replacement for multilingual searches and book/author names; preserve the literal typed query when selecting a search result.

- Background local PDF text-layer checks with two readability outcomes, informational per-page counts, revision cache and a separate issues group for insufficient, restricted or unverified text.
- Opt-in EPUB branding independent of website integration: configurable text/link, after-cover, after-title-page, numbered-section, end-of-book or per-section footer placement, with no retroactive changes or readiness requirement.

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
