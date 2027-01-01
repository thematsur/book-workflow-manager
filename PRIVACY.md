# Privacy — Book Workflow Manager

Last updated: 2027-01-01. Describes version 1.6.4 and the documented local workflow.

The program indexes books and metadata in the selected local folders; local preferences and catalog data are stored separately in its application support directory, including a SQLite database. File paths, author/title information, publication status, and connection configuration may be retained locally. The app can move, rename, convert, export or replace files as directed by the user. Keep independent backups of your collections.

Internet use is optional. The update checker contacts GitHub. Optional catalog integration connects to the user's configured Supabase project or compatible site. Catalog synchronization retrieves metadata from that service, and explicit publication sends selected book files, covers and metadata to the configured service. The site's own authentication, storage providers and privacy terms apply. Use only an authorized account; never embed or enter a Supabase service-role secret. A website login session is intended to last only until app exit; connection settings and synchronized catalog data may persist locally. Use publishable/anon keys only when permitted, with appropriate server-side access rules.

If using an external editor or document converter, its own terms and privacy settings apply. The maintainer does not receive the local library through ordinary local use. Close the app before managing or deleting its support data; deleting it can remove catalog settings and history.

## Contact
For a privacy question, open a [GitHub issue](https://github.com/thematsur/book-workflow-manager/issues) requesting a private contact, without including private documents, identifiers, passwords, access tokens or other sensitive details. The GitHub platform and external services have their own privacy statements. This statement is not an assurance of compliance for every use or jurisdiction.


## Optional MEGA backup
When you explicitly enable MEGA backup, recognized files from completed books, their file names and language/category/book folder names are copied to a private dedicated folder in the MEGA account signed into official MEGA CMD. The app uses that separate tool's authenticated session; it does not request or store your MEGA password or session token. Local backup state retains an account identifier hash, cloud folder and file handles, file hashes, sizes and local paths. It may retain a temporary snapshot of changed files while transferring. Previous versions and deleted books stay in the cloud archive unless you independently remove them in MEGA. Pausing stops new work after the current book; it does not erase previously uploaded copies. MEGA's own terms and privacy policy apply. Use only accounts and materials you are authorized to back up.

PDF text-layer checks (unreleased) use local macOS PDFKit. Only status, page counts, file path and revision stamp are stored in the local catalog. Extracted PDF text is not retained or transmitted. The optional EPUB branding contains only user-configured text and/or an optional public HTTPS link; it does not require website integration or contain account credentials or tracking code. Settings are stored locally, and saving them does not modify existing EPUBs.
