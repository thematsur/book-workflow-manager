<div align="center">
  <img src="logo.png" alt="Book Workflow Manager icon" width="112">
  <h1>Book Workflow Manager</h1>
  <p><strong>Your books. Your folders. One organized workflow.</strong></p>
  <p>A free, open-source, local-first macOS book library manager for organizing PDF, DOCX and EPUB collections, preparing book files and tracking publication.</p>
  <p>
    <img src="https://img.shields.io/badge/version-1.6.4-28634e" alt="Version 1.6.4">
    <img src="https://img.shields.io/badge/macOS-Intel%20%26%20Apple%20silicon-222222" alt="macOS Intel and Apple silicon">
    <img src="https://img.shields.io/badge/license-MIT-28634e" alt="MIT license">
  </p>
  <p><b><a href="https://github.com/thematsur/book-workflow-manager/archive/refs/heads/main.zip">Download version 1.6.4</a></b> · <a href="#installation">Installation</a> · <a href="#workflow">Workflow</a> · <a href="#optional-website-integration">Website integration</a> · <a href="https://github.com/thematsur/book-workflow-manager/issues">Feedback</a></p>
</div>

## What it does

Designed for digital librarians, publishers, editors and anyone maintaining a collection of books in multiple formats. It indexes the original files on your Mac instead of importing them into a second library.

| Catalog and organize | Prepare and check | Publish and export |
| --- | --- | --- |
| Search by title or author | Custom required file formats | Compare with an online catalog |
| Browse languages and categories | Detect missing files and suspicious formats | Reconcile metadata and publication status |
| Sort by readiness or recent completion | Convert DOC to real DOCX; create PDFs | Publish multiple books via a compatible website API |
| Group and merge author names | Embed/replace EPUB covers; generate and edit PNG mockups | Export selected books as ZIP archives |

**No online account is required for local use.** The interface is available in English, Русский, Azərbaycan dili and Türkçe. Book languages and categories are independent of the interface language.

## Workflow

```mermaid
flowchart LR
    A["Choose library folder"] --> B["Find books and files"]
    B --> C["Check readiness"]
    C --> D["Prepare missing items"]
    D --> E["Ready books"]
    E --> F["Export ZIP"]
    E --> G["Optional site publishing"]
```

### One book, one folder

Keep the formats of a title together. For example:

```text
My Library/
└── English/
    └── History/
        └── Example title - Example author/
            ├── Example title - Example author.pdf
            ├── Example title - Example author.docx
            ├── Example title - Example author.epub
            ├── Example title - Example author.jpg
            ├── Example title - Example author.png
            └── Example title - Example author.txt
```

The application uses the pattern **Library → Language → Category → Book folder**. The names are yours to choose; books may have no author or multiple authors separated by a spaced ampersand. Choose your required formats in **Settings → Required formats**. The default readiness check includes PDF, DOC/DOCX, EPUB (with embedded cover), JPEG cover, PNG mockup and TXT description. Kindle Create folders and OPF files do not count towards readiness.

## Installation

### Requirements

- macOS 10.15 Catalina or newer on Intel; macOS 11 Big Sur or newer on Apple silicon.
- Apple Command Line Tools (the installer offers installation if needed).
- Python 3.7+ with SQLite 3.24+. No third-party Python packages.
- Microsoft Word or LibreOffice for Word-to-PDF and true legacy DOC-to-DOCX conversion. Other catalog tools do not require them.
- A compatible layered PSD template is needed for automatic mockup creation.

### Install from GitHub

1. [Download the current source ZIP](https://github.com/thematsur/book-workflow-manager/archive/refs/heads/main.zip) and extract it.
2. Open Terminal, type `cd ` (including the space), drag the extracted folder into the Terminal window, then press Return.
3. Run:

   ```sh
   bash Install.command
   ```

   If Command Line Tools are needed, complete the macOS installation and run the command again.

Alternatively, clone the repository and run the installer:

```sh
git clone https://github.com/thematsur/book-workflow-manager.git
cd book-workflow-manager
bash Install.command
```

The installer builds, tests and ad-hoc signs the app locally, installs it in `~/Applications` and opens it. There is no notarized prebuilt DMG. The current release is **1.6.4**. Download the source archive or update from the application menu.

### First use

1. On first launch, choose the interface language and select an existing library or a new empty folder. The setup assistant previews recognized book folders without opening the books or moving files.
2. Set required formats and review the library before saving. The assistant is also available under **Settings → Setup assistant**.
3. Use **+ Book** to add one or more prepared files, then review detected titles and authors before saving. This action moves files into the book folder.
4. Open a book's card to check files, prepare missing assets or edit metadata.
5. Use table filters, column headers and the right-click menu for batch actions.

A new library defaults to PDF alone; you may add DOCX, EPUB, covers, descriptions and custom extensions. Upgrading an already configured library does not display the assistant automatically or change its settings.

To see an illustrative web preview using fictional books, open `index.html` locally in a browser (or `Source/index.html` in a packaged source tree). File changes require the native macOS app.

### Update the app

Use **Book Workflow Manager → Check for updates** in the macOS menu bar. The built-in updater reads the GitHub release manifest, downloads an explicitly listed set of files from the pinned commit, verifies SHA-256 checksums and opens the installer. The repository is the trusted update source; checksums are not an independent publisher signature.

## Optional website integration

Local catalog tools work without a website, Supabase or Vercel.

| Connection | What is supported | Requirements |
| --- | --- | --- |
| No website | Local catalog tools and manual publication tracking | None |
| Supabase | Read-only comparison with published books | HTTPS project URL, publishable/legacy anon key, a readable view |
| Compatible website API (beta) | Website login, catalog sync, uploading book files and covers | Administrator access to an implementation of the supported API |

For Supabase, a view must expose `id`, `title`, `author` and `language`, with correct read permissions for published books. Never use a `service_role` or secret key in a desktop app. Connection settings and the synchronized catalog are saved together only after a successful, nonempty read; a failed test preserves the old connection and catalog. An empty view is not treated as proof that all local books are unpublished.

For publication, your site needs compatible API routes and response formats for `/api/books`, `/api/authors`, `/api/categories` and file/cover presigned uploads and completion. The integration is not a universal plugin for every CMS: WordPress, custom websites and unrelated Supabase projects may need an adapter. In **Settings → Integrations**, enter the canonical HTTPS site origin, log in through the isolated admin window, and synchronize. See the [detailed API notes](https://github.com/thematsur/book-workflow-manager/blob/44a5b3d0cd7c679a8113830ba332d2ad014f3c87/README.md#experimental-website-api-adapter).

## Files, privacy and safety

- Selecting a library folder does not copy or upload your files. Local books remain on your disk. MEGA backup is disabled until you explicitly connect it.
- Explicit operations (attach, rename, convert, replace cover) can change files. Back up important files before batch operations.
- Catalog settings and metadata are stored separately from your books in the app support directory.
- Online access is optional. The website login session is held only until the app exits. Publication sends selected metadata and files to the configured website.
- Review author matches and possible duplicate publications before accepting them. File validation is structural, not a guarantee of complete file integrity.

## Additional Word files and background checks (1.6.3)

- When exactly one DOC/DOCX has the exact book-folder stem, distinctly named Word files are treated as additional working documents. They appear in the book card, are included in MEGA backups, and are not renamed, automatically corrected or sent to the website. Same-stem DOC/DOCX conflicts and folders without an unambiguous main document still require review.
- PDF validation, text extraction and native mockup rendering use a separately compiled command-line helper, not the GUI executable. PDF text checks begin after the catalog is displayed, run at reduced priority, and can be paused or resumed in the catalog status line. Existing revision-cache results are preserved.
- MEGA lock errors now list the temporary Office filenames; they are never deleted automatically.

## PDF text-layer checks and optional EPUB branding (since 1.6.2)

PDF text-layer checks run locally in the background using macOS PDFKit. The catalog reports whether meaningful text can be extracted (at least one page with 20 extractable Unicode letters) and shows the qualifying-page count. Missing text, restricted extraction and failed checks are reported under **Requires check → PDF text issues**. A readable PDF may contain blank or illustrated pages; these do not trigger a warning on their own. Each file revision is checked once and rechecked when it changes. This heuristic is for search/indexing suitability, not OCR, a guarantee of full-page coverage, or a guarantee that the website's extractor will produce identical results. The PDF is not modified and existing readiness criteria are unchanged.

Under **Settings → EPUB branding**, anyone can opt in to a custom text and/or public HTTPS link, without connecting a website. Choose a separate page after the cover, after a recognized standalone title page (otherwise after the cover), after a numbered text section, at the end of the book, or a small paragraph at the end of each text section. Reflowable EPUBs have no stable screen-page numbering, so a footer on every physical screen page cannot be guaranteed. The default is disabled; no library name or website is built into the public app. Saving settings does not rewrite existing books, and absence of branding is never a catalog error. Branding is inserted only as part of a future explicitly initiated cover embedding or replacement. Repeating it updates the application's own branding rather than appending duplicates. The original EPUB is kept as a hidden backup; ambiguous, signed, encrypted, fixed-layout, or other unsafe structures remain unchanged when the combined operation cannot be performed safely. Only add branding to content you have permission to distribute.

## Optional MEGA cloud backup (since 1.6.0)

1. Install [official MEGA CMD](https://mega.nz/cmd) for your macOS version.
2. Open its interactive console and run `login email@example.com`. Enter your password and MFA, if requested, **only in MEGA CMD**.
3. In Book Workflow Manager choose **Settings → MEGA backup → Connect MEGA**. This explicitly enables automatic copying of completed books to a new private `Book Workflow Manager-…` folder; no password or session token is stored by this app.
4. The sidebar shows free quota; open the panel for used/total quota, confirmed books, progress, errors, pause, verification and restore.

**Recovering MEGA errors:** Close any open Word documents, then choose **Repair MEGA errors** to retry only failed books. Previously interrupted transfers with known folder handles are verified by downloading and hashing their existing files; unmatched or uncertain copies are not overwritten. If MEGA CMD is unresponsive, the app stops that pass and reconnects automatically when possible. The restart button in an interrupted state requires confirmation because it may interrupt other MEGA CMD transfers. Unsupported symbols and edge whitespace are escaped in cloud-only names (prefix `~BWM~`); local and website names are unchanged. The catalog stores original file names for restores; keep its backup as well, especially for unusually long escaped names.

The backup follows the local language/category/book hierarchy. It copies recognized book files (including optional configured formats), not hidden/temporary files, Kindle Create working folders or OPF metadata. Only books meeting your configured 100% readiness rule are copied. It runs in the background while the app is open and rechecks approximately every two minutes when idle. Changed files upload separately; folder/file renames reuse existing cloud files where possible. Previous versions and individually deleted books are retained in separate archives without automatic permanent deletion; they count toward your quota. A missing drive, changed account/root, ambiguous name, mass disappearance or unconfirmed transfer blocks unsafe operations. Keep the managed cloud directory private and do not edit it during backups. Restore a missing book from the panel; existing local folders are never overwritten. If your Mac or catalog database is lost, download the private Library and archive folders directly from MEGA. This is an optional one-way backup, not a bidirectional file sync. A real MEGA account and compatible MEGA CMD installation are required; native macOS/real account verification must be done after installation.

## New in 1.5.0

- Guided setup for a first-time installation: language, library folder preview, required formats and optional website connection.
- Create a new library in an empty folder without altering existing book files.
- Review incomplete folder layouts before connecting them.
- Atomic read-only Supabase connection check; previous working connection is preserved if the test fails.
- Existing configured catalogs retain their settings.

## Development

Native Swift/AppKit and WebKit, HTML/CSS/JavaScript, Python and SQLite. On a Mac, the installer builds the app. Backend and UI logic tests can also run separately:

```sh
python3 -B test_manager.py
python3 -B test_updater.py
node test_ui.js
```

In a packaged source tree, use the same test files under `Tests/`. Native integration and visual testing require macOS.

[Version 1.4.0 release notes and previous history](https://github.com/thematsur/book-workflow-manager/blob/44a5b3d0cd7c679a8113830ba332d2ad014f3c87/README.md)

## Помощь · Kömək · Yardım

**Русский:** Выберите корневую папку библиотеки, настройте обязательные форматы и добавляйте книги через «+ Книга». Сайт подключается отдельно через «Настройки → Интеграции». Обновления — в меню Book Workflow Manager.

**Azərbaycan dili:** Kitabxananın əsas qovluğunu seçin, tələb olunan formatları təyin edin və kitabları əlavə edin. Sayta qoşulmaq vacib deyil. Yeniləmələr Book Workflow Manager menyusundadır.

**Türkçe:** Kütüphane ana klasörünü seçin, zorunlu biçimleri belirleyin ve kitapları ekleyin. Web sitesi bağlantısı isteğe bağlıdır. Güncellemeler Book Workflow Manager menüsündedir.

## License and feedback

The application code and original project documentation are provided under the [MIT License](LICENSE). This does not grant any rights to third-party books, translations, cover images, mockup templates, fonts, dictionaries or other materials you process. Use, convert, upload and distribute only material you own, have permission to use, or may lawfully use under applicable public-domain rules or exceptions. A book available online is not necessarily in the public domain.

Microsoft Word, LibreOffice and MEGA CMD, when installed separately, are external tools governed by their own terms and licenses. No affiliation with their developers or with any supported website is implied. The application does not include a publisher's catalog or credentials. Before reporting issues, remove personal information, private book content and access tokens from logs or screenshots. For copyright and security concerns, use the repository's issue tracker to request a private contact without including sensitive details.

Suggestions and bug reports are welcome in [GitHub Issues](https://github.com/thematsur/book-workflow-manager/issues). Please omit private book files and credentials from bug reports.

If the project is useful, consider starring the repository.


## Legal and project policies

The code remains under the existing MIT license. No catalog or book content is included.

- [Privacy and local data](PRIVACY.md)
- [Third-party licenses and notices](THIRD_PARTY_NOTICES.md)
- [Responsible use and limitations](DISCLAIMER.md)
- [Security reporting](SECURITY.md)
- [Contributing](CONTRIBUTING.md)
- [Changelog](CHANGELOG.md)
