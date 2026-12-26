# Book Workflow Manager

<img src="logo.png" alt="Book Workflow Manager icon" width="96">

A local-first macOS application for organizing a book collection and tracking the preparation of its files. It indexes your existing folders without importing or duplicating books.

**Version 1.4.0** · macOS 10.15+ (Intel), macOS 11+ (Apple silicon). Swift/AppKit, WebKit, Python 3.7+ and SQLite 3.24+. Native build on macOS required; no third-party Python packages.

## Install (once)

Open Terminal on macOS and run:

```sh
git clone https://github.com/thematsur/book-workflow-manager.git
cd book-workflow-manager
bash Install.command
```

If prompted, install Apple's Command Line Tools and run the installer again. It builds, tests and ad-hoc signs the app locally, installs it in `~/Applications`, and opens it. Quit any older copy before installation. Existing catalog data stays in `~/Library/Application Support/Book Workflow Manager`.

Alternatively, download the source ZIP from GitHub, extract once, and open `Install.command` (or run it in Terminal). The app is not notarized; local compilation is used instead of distributing an unsigned binary.

## Online updates

In the app, choose **Book Workflow Manager → Check for updates**. When a later version is available, confirm the installation. The app downloads only the release manifest's fixed set of files from the pinned Git commit, verifies SHA-256 checksums, and opens the installer. The app closes and the installer builds, tests, replaces the previous app, and relaunches it. No manual archive extraction is required for later updates. The GitHub repository is the trusted update source; checksum verification is not a separate cryptographic signature. Updating requires Internet, Command Line Tools and Python.

## Your library

```
Books/
  English/
    History/
      Example title - Example author/
        Example title - Example author.pdf
        Example title - Example author.docx
        Example title - Example author.epub
        Example title - Example author.jpg
        Example title - Example author.png
        Example title - Example author.txt
```

- Browse, filter, search and sort by book title, author, language and category.
- Readiness defaults to PDF, DOC/DOCX, EPUB, JPEG, PNG and TXT. Customize required formats; KC and OPF do not count.
- See cover/mockup, inspect files, edit descriptions and book names, attach prepared files, and embed a JPEG in supported EPUBs.
- Track preparation status, duplicates and automatic file warnings. Optional read-only Supabase integration compares published books; no website is configured by default.
- English, Russian, Azerbaijani and Turkish interface options; interface language is independent of book languages.
- Metadata is local. Selecting a folder does not copy its books. Explicit attach, rename, description and cover operations modify files only when requested. Keep backups of important files.

## Testing

```sh
python3 -B test_manager.py
python3 -B test_updater.py
node test_ui.js
```

The backend and JavaScript logic can be tested independently of macOS. Visual and native integration testing needs a Mac.

## Установка и обновления

Один раз установите программу командой выше или запустите Install.command. После этого для новых версий используйте «Book Workflow Manager → Проверить обновления» в системной строке меню macOS. Каталог и исходные книги остаются на своих местах. Для подключения к сайту используйте «Настройки → Интеграции»; требуется доступное представление Supabase с полями id, title, author, language и только publishable/anon ключ. Для совместимого API сайта предусмотрена экспериментальная публикация через отдельное окно входа.

MIT license. See LICENSE.


## What is new in 1.3.0

- A native menu bar, a cleaner library sidebar, and adaptive dialogs with visible action buttons.
- A custom macOS app icon, based on the approved book-and-checkmark design.
- Automatic bounded file validation: required file presence, matching basenames, duplicate formats, empty content, common file signatures, DOCX/EPUB structure, TXT encoding and marked EPUB cover.
- Cached diagnostics in the local SQLite catalog. New and changed files are checked whenever the catalog is refreshed. No book files are edited during validation.
- The **Need attention** filter lists warnings separately from preparation completeness. Green means no detected issue, orange means attention needed, red means a required file is missing.
- PDF header recognition accepts small leading prefixes (for example whitespace). PDF checks are structural heuristics, not full rendering or a guarantee that the entire file is valid.
- The legacy priority field remains in existing local metadata for compatibility but is no longer displayed.


## What is new in 1.3.1

- Diagnostic groups with per-book counts and filters; authors are optional. Correct matching file names and DOC/DOCX extensions with a preview, individually or in bulk. Word validation recognizes actual CFB DOC streams (including embedded ZIP themes), OOXML, RTF, HTML, encrypted and ODT documents. Warnings can be dismissed for an unchanged file; required EPUB covers cannot be dismissed.
- Add one or several books with prepared files selected through Finder. The folder structure is language/category/book. Uncategorized books use the stable folder `_Uncategorized`, localized in the UI. Assign a category later via the pencil in the card. Required file completeness, a category, and a marked embedded cover in required EPUB now determine readiness.
- Selected prepared files are moved and renamed; input from inside the library is rejected to protect existing books. Cross-volume moves verify contents before deleting the original. Replaced files are retained as hidden recovery backups.
- Category column and progressive scrolling; simpler card and filters. ZIP export of the entire library, selected languages/categories/books or search results, selecting formats or all files. ZIP preserves relative paths and does not change originals; choose a destination outside the library.
- Installer re-registers the installed bundle with Launch Services and falls back to launching its executable if necessary.

File validation is structural, not a full-render check. Batch operations report collisions and never intentionally overwrite other books. Native compilation and integration testing still require macOS.

## What is new in 1.3.2

- Select several downloaded files at once. Files with matching normalized stems and different formats are grouped; title and author are inferred from the last spaced dash. Review and edit each book before moving files. Unknown categories are allowed locally.
- Cmd/Shift selection and right-click book actions: rename, change category, convert Word, embed covers, correct names, export selected files, or move book folders to the macOS Trash. Batch progress can stop between books. History and conservative undo for canonical folder renames; not a full filesystem rollback.
- DOCX conversion uses Microsoft Word or LibreOffice if installed. It validates the new OOXML package before replacing the file, keeping the original as a hidden backup. Review formatting after conversion. Word automation may require macOS permission. Files which are already genuine DOCX are not converted again.
- File statistics and experimental site API integration. No site is configured by default. The original read-only Supabase connection remains available in Integrations.

### Experimental website API adapter

Use Settings → Integrations, enter the canonical HTTPS site origin (including www if required), and sign in in the separate admin window. The WebView has no local filesystem bridge. Close the login window after signing in and choose Website → Sync with website. The session is ephemeral; login is required on a new launch. No passwords or session cookies are written to the catalog. Only same-origin HTTPS admin pages are allowed; cross-origin SSO is not supported.

This adapter is intended for websites with compatible `/api/books`, `/api/authors`, `/api/categories`, `/api/books/{id}/cover/{presign,complete}` and `/api/books/{id}/files/{presign,complete}` routes. It uses the confirmed upload payloads and R2 signed PUT URLs returned by the website, never stored credentials. The author/category and paginated catalog response shapes must be verified on the actual installation. If the returned data is unexpected, the operation stops; the previous catalog remains intact.

Review authors, category and PDF page count before publishing a fully prepared book. The server creates a record before all files are uploaded; publishing is not atomic. If a create or complete response is lost, the local journal blocks an automatic repeated POST. Inspect the admin panel before resolving the record manually. Successful uploads are verified against the website catalog formats and cover. No website database, server configuration, or indexing is changed by installing the application.

Backend and JavaScript tests use local fixtures and simulated API replies only. Native macOS compilation, Word conversion and live website authorization/publishing still require testing on macOS.


## What is new in 1.3.3

- Website catalog requests use numbered pages of 20 books, with explicit totals and hasMore checks. Synchronization shows progress and preserves the previous cache if any page fails.
- Office owner/lock files are excluded from library scans and exports. Close open Word documents before renaming their folders.
- Catalog → Authors: browse authors by language and book count, search similar spellings, select variants and choose the canonical name. Review the complete folder/file rename preview before applying. Conflicts block the batch, and failed moves are rolled back where possible. Author merges do not have a separate undo command; review the preview carefully.
- Remembered author aliases and similar spelling suggestions assist import, editing and publication. Names are never automatically merged, and website authors are never modified by this local operation.
- OPF and KC contents remain untouched. All renames apply only to local folders and recognized book files.

## What is new in 1.3.4

- Create a missing PDF directly from an existing DOC or DOCX, individually or for the current filtered list / selection. Uses Microsoft Word when installed; LibreOffice is used only if Word is absent. Original documents and existing PDFs are never overwritten. Output is checked with PDFKit before it enters the library. Review converted layout, fonts, pagination and footnotes. macOS may request Automation permission for Word.
- Automatic fixes preview and correction for unambiguous file names, actual DOC/DOCX extensions, and missing EPUB covers with a single validated JPEG. Ambiguous, signed or encrypted EPUBs, conflicts, duplicates and locked documents are left for manual review. Original EPUB files are backed up as hidden files. Corrections are revalidated before writing.
- Editing book information keeps the current catalog section, filters and list scroll position; books that no longer match disappear from the list.
- No EPUB editor is included.

## What is new in 1.3.6

- Recently completed books are sorted by when the catalog first observes 100% readiness. On the initial scan, existing completed books receive an approximate date based on their files and folder.
- The publication queue excludes books verified on the connected site or marked manually published. Manual marks are local, reversible, and never change the remote website.
- Right-click one or more books for available operations, including PDF creation, automatic corrections, EPUB cover insertion/replacement, and manual publication marks. Use Command+A to select all currently filtered books.
- Replace a cover already embedded in an EPUB using the current JPG in the book folder. The original EPUB is retained in a hidden backup before replacement.
- Search only book titles and authors. Website status statistics live in the sidebar, and the local summary and toolbar take less space.

## What is new in 1.3.5

- Word-to-PDF conversion now uses a private temporary directory in Word's existing sandbox cache for the Word input and output. This avoids exposing a new library path to Word on each conversion. Converted output is copied back to a temporary location on the target volume, validated and moved without overwriting any existing PDF. The working files are cleaned up, including after a failed conversion.
- On macOS 14 or newer, macOS may ask for access to Word's app data; allow this if you want to use conversion. Existing automation permissions still apply. If the Word container is not present, start Word once first. No security settings are changed. Native Word behavior must still be tested on a Mac.

## What is new in 1.3.7

- Restored the Create PDF action in the missing PDF row of the book card.
- Create a PNG website mockup from a JPG cover directly in the book card or from the selected books’ context menu. Import a compatible 8-bit RGB PSD once via Settings → Mockup template. The template must contain separate named Background, Shadows, Cover and Highlights layers with a flat front cover; complex PSD effects are not reproduced. The cover is stretched to the template dimensions. The extracted layers stay local. Automatic creation never overwrites existing PNGs. For manual edits, select Edit mockup in the PNG row; the editor previews the real composition, lets you stretch width and height, fit the full cover without cropping, drag or offset its placement, and reset to automatic sizing. Save replaces the current PNG only after checking its revision and retains the previous PNG as a hidden backup. Source JPGs are never changed.

## What is new in 1.4.0

- Compact catalog navigation: the website queue is the ready, confirmed-not-found subset; recent readiness, manual publication and other states are available as filters/sorting. A manual publication mark remains distinct from confirmed website status.
- Compact toolbar with independent local refresh and site synchronization, collapsible filters, sortable columns, persistent sorting, hideable/resizable side panels, and window frame autosave. Folder creation date uses macOS folder birth time (not the download or publication date).
- Author dialog layout fixes, file action menus and safe description save/discard/cancel before changing books. Creation, conversion and publication safeguards are unchanged.
- Category comparison treats slash/colon spellings and their surrounding whitespace as equivalent. Real category differences still require reconciliation, and ambiguous category mappings are not selected automatically.
- No website changes or native Word operations are performed by the interface upgrade itself.

## What is new in 1.3.13

- Word conversion now resolves temporary documents again by their unique input/output names after Save As, rather than closing a stale document reference. It explicitly confirms that only those temporary documents have been closed before accepting the conversion and opening another book.
- A failed or unconfirmed Word automation attempt runs separate targeted cleanup and stops the queue rather than accumulating open Word documents. The original is retained; unrelated Word documents are never closed. Previously converted genuine DOCX files are skipped by the Word audit.

## What is new in 1.3.12

- Catalog → Check Word formats audits the current filtered books or the selection from the context menu. It distinguishes true DOCX, actual legacy DOC, mislabeled DOCX, and files requiring manual attention. Bulk DOC conversion uses Microsoft Word or LibreOffice, verifies the resulting Word structure, leaves the original hidden as a correctly suffixed backup, and never overwrites an unrelated file. Check the formatting of sample books first.
- Treat explicit unknown-author labels in four languages as equivalent to an authorless local book. The publication dialog selects a unique matching website placeholder if present. Do not add its name to local filenames. DOC and DOCX count as the same editable document type for catalog comparison, but newly published files must be real DOCX.
- Refresh the entire language catalog immediately before each creation, including batch publication, and block close title variants. Use the review dialog to manually match ambiguous records instead of republishing. Existing exact-ID links remain intact.
- Right-click a matched book → Check Word on website: download and inspect its actual Word structure using public storage, limited to 100 MB per file. This is read-only. Replace any problematic file through editing the existing website record; the application does not automatically overwrite server files.

## What is new in 1.3.11

- Support same-origin website popup windows/new-tab links (including the site's Add Author form) and JavaScript dialogs in the isolated WebKit sign-in session. Remote windows share that session without receiving the local file bridge; navigation to other origins and local files stays blocked. An optional In browser button opens author administration in the default browser using its own session. Refresh the author list after saving to continue the same publication queue. Direct author-creation API requests are still not guessed.

## What is new in 1.3.10

- Recognize the site's observed legacy `doc` response key when the download URL actually points to a DOCX. This corrects final publication verification and catalog format reconciliation. Synchronization also confirms previously completed, unverified publications by their exact remote ID and all required files; no new book or uploads are initiated.

## What is new in 1.3.9

- Fixed the installation self-test for temporary library paths with filesystem aliases on macOS (such as /var and /private/var). The three-book concurrency limit is still verified, including five successful jobs and canonical paths. No change to publication behavior or library files.

## What is new in 1.3.8

- Website publication transfers PNG, PDF, DOCX and EPUB concurrently (up to four independent uploads). File confirmations remain sequential to protect the shared website record. A failed transfer can be resumed without uploading confirmed files again if the book has not changed; ambiguous create or confirmation responses still block retries.
- Opening the publish dialog no longer downloads the whole language catalog. A fresh full duplicate check at publication uses up to four concurrent page requests. Final verification stops when the new book ID is found.
- Publication displays the current stage and each file's transfer/confirmation status. Actual speed depends on the website and network; no production upload was performed during automated tests.

- Select multiple books and choose Publish selected in their context menu. Review authors, categories and page counts, exclude individual books if necessary, then start the queue. Up to three books run concurrently, with at most six simultaneous file transfers in total. The catalog check is shared across books of the same language for up to one minute; create operations and catalog scans are serialized to avoid pagination changes caused by the queue. Results and per-file statuses are shown separately. Failed or uncertain publications retain their existing safety journal.
- The author button opens the existing site's author administration in the isolated signed-in window. Refresh the author list without discarding publication selections. Direct author creation requires the site's exact author-creation API contract; this version does not guess or issue that POST.

- Compare published metadata by remote book ID. After synchronization, the review section shows differing title, ordered authors, category, language and missing website formats when returned by the API. An unambiguous exact match can be remembered by ID. Local reconciliation previews a rename/move and requires confirmation; ambiguous matches, duplicate files, stale previews and nonexistent categories are blocked. Website-side edits remain in the admin panel; remote storage URLs are never renamed.
- Separate co-authors with a spaced ampersand (or spaced English "and"). Each is available in author filtering, publication selection and author merging; merging an author's spelling preserves other co-authors. Authorless local books remain valid and can match explicitly authorless website records. Publication without an author still requires verification of the website API's rules.
