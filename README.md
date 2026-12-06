# FileSearch Explorer

**[Download Windows x64 portable ZIP](https://github.com/satoshimiyagawa/filesearch-explorer/releases/latest)**

[日本語](README_ja.md)

A Windows file browser with local full-text search. Index file names, paths, and text from supported formats. Search Japanese text with SQLite FTS5 trigram indexing, use regular expressions, filter by category or extension, and preview indexed text in the app.

## Run from source

1. Install Python 3.15 on Windows x64.
2. In PowerShell, run `.\setup_Explorer.bat 3.15`.
3. Start with `.\run_Explorer.bat --portable-db`.
4. Open DB Management from the file menu, add a search folder, and start an index update.

Portable mode creates the index in the application folder. To try an existing index, close older versions and work from a backup copy. The index contains file paths and extracted content. Keep databases, logs, and backups private.

A fresh database has no search folders. Existing databases keep their folder settings. Open `FileSearch.db` and `FileSearch_v1_8.db` with the corresponding older version. To use the current version with a separate index, extract the Windows ZIP to an empty local folder and run `.\FileSearchExplorer.exe --portable-db` in PowerShell.

Indexing and searching leave original files unchanged. Once you open a file in another application, that application controls its behavior.

## Release

The Windows release is **2.0.1**. Tests on Windows Python 3.15 covered a synthetic one-million-entry database and migration, incremental updates, and backup restore on a copy of an existing index. Live SMB throughput and reconnection, and online-only OneDrive documents, still need specific verification.

The portable Windows ZIP is available from [GitHub Releases](https://github.com/satoshimiyagawa/filesearch-explorer/releases). Extract it and run FileSearchExplorer.exe. The application is [MIT-licensed](LICENSE).

## Source layout

The application package lives in `src/filesearch_explorer/`. Use `tests/` for regression tests, `scripts/` for development and build tools, `docs/` for [project documentation](docs/development.md), and `assets/` for images.

From the repository root, install with `python -m pip install -e ".[build]"`, run `python -m scripts.ci_check`, or build the portable EXE with `python -m scripts.build_Explorer_EXE --release-candidate`. Run the source version with `python -m filesearch_explorer.launcher --portable-db` from the folder where the index should live. The frozen EXE uses its own directory for portable storage.
