# Book Workflow Manager

<img src="logo.png" alt="Book Workflow Manager icon" width="96">

A local-first macOS application for organizing a book collection and tracking the preparation of its files. It indexes your existing folders without importing or duplicating books.

**Version 1.3.1** · macOS 10.15+ (Intel), macOS 11+ (Apple silicon). Swift/AppKit, WebKit, Python 3.7+ and SQLite 3.24+. Native build on macOS required; no third-party Python packages.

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

In the app, choose **Help → Check for updates** (or Book Workflow Manager → Check for updates). When a later version is available, confirm the installation. The app downloads only the release manifest's fixed set of files from the pinned Git commit, verifies SHA-256 checksums, and opens the installer. The app closes and the installer builds, tests, replaces the previous app, and relaunches it. No manual archive extraction is required for later updates. The GitHub repository is the trusted update source; checksum verification is not a separate cryptographic signature. Updating requires Internet, Command Line Tools and Python.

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

Один раз установите программу командой выше или запустите Install.command. После этого для новых версий используйте «Помощь → Проверить обновления» в системной строке меню macOS. Каталог и исходные книги остаются на своих местах. Для подключения к сайту используйте «Настройки → Интеграции»; требуется доступное представление Supabase с полями id, title, author, language и только publishable/anon ключ. Автопубликация не реализована.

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
