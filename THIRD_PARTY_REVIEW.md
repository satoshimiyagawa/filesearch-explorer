# Third-party redistribution review / 第三者ライセンス確認

Status: preliminary review, not release approval. Application license is undecided (MIT candidate); no grant is made by this document.

| Component | License family / reference | Required verification |
|---|---|---|
| PySide6, Shiboken6, Qt | LGPLv3/GPLv3 or commercial; third-party terms also apply | Exact bundled modules, plugins, notices, LGPL/GPL texts, corresponding source, replacement/relinking and reverse-engineering rights; exclude GPL-only components unless compatible |
| PyInstaller | GPL with bootloader exception; some Apache-2.0 files | Actual version and notices; exception does not cover other dependencies |
| pypdf | BSD-3-Clause (upstream) | Exact version and copyright/license text |
| Pillow, cryptography, defusedxml, regex | Version-specific terms | Inspect installed wheel metadata and full license/notice files, bundled native code (e.g. OpenSSL, image codecs) |
| CPython, SQLite, zlib, native runtime DLLs | Separate upstream terms | Identify actual bundled binaries and versions; include applicable notices and verify redistribution rights |
| pip-audit and build tooling | Build-time dependencies | Verify not inadvertently shipped, check their own licenses if distributed |

## Qt / LGPL public release gate
- Keep onedir layout as the public candidate. This alone does not establish compliance.
- The Windows onedir build omits the optional Qt Virtual Keyboard DLL and input-context plugin. Before copying the release, the build checks normal and delay-load imports in the retained PE binaries for dependencies on either file. Review the actual bundle and upstream licenses at every release.
- Identify actual Qt DLLs, plugins, Python bindings and their exact versions and licensing options. Do not distribute GPL-only modules under an assumed LGPL license.
- Supply applicable copyright and license texts, a prominent Qt/LGPL notice and corresponding source or a compliant source provision method for the exact versions and modifications.
- Verify recipients can replace/relink the libraries and exercise LGPL rights; test with a compatible replacement. Do not prohibit reverse engineering for debugging modifications as required by LGPL.
- Check all native libraries and third-party notices separately. Wheel metadata and collected license files are only inputs, not a complete SBOM or certification.
- Author must choose the application license and confirm rights in source, icons and other assets before publication.

References (reviewed 2026-12-03):
- https://www.qt.io/development/open-source-lgpl-obligations
- https://www.qt.io/faq/qt-open-source-licensing
- https://doc.qt.io/qtforpython-6/licenses.html
- https://www.pyinstaller.org/en/stable/license.html
- https://github.com/py-pdf/pypdf/blob/main/pyproject.toml

`prepare_release.bat` now collects notices from installed distributions into `third_party_notices/` before hashing. Review missing notices and the actual frozen bundle manually. No actual Windows lock, frozen binary, vulnerability audit or license compliance approval exists yet.
