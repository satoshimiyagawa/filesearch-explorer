# Windows acceptance test record / 実機受入試験票

**Not run / 未実施**. Test on an isolated Windows account or VM using synthetic documents and a copied test DB. Never use confidential production data for evidence.

Record: candidate SHA-256 manifest hash, Windows build, CPU/RAM, Python version (build host), date, tester, result PASS/FAIL/NOT RUN, sanitized evidence. Run the frozen onedir executable on a clean non-admin account without Python. Do not modify the original release candidate directory; use a test copy.

| ID | Test | Acceptance condition | Result |
|---|---|---|---|
| W01 | Launch and exit | Starts without Python/admin; no crashes, no automatic scan | NOT RUN |
| W02 | UI | DPI 100/150/200%, tabs/windows, panel toggle, keyboard navigation | NOT RUN |
| W03 | Search | Literal/regex, Japanese, group and extension filters (including extensionless), paging, preview match expected fixtures | NOT RUN |
| W04 | DB migration | Existing copied DB opens; counts match; original test files unchanged | NOT RUN |
| W05 | DB maintenance | Disable/remove, backup, integrity, errors, restart/resume; all-file/metadata-only/selected modes; group policy changes and unchanged-file reparse; system/hidden attributes; DB self-exclusion and known secret content exclusion | NOT RUN |
| W06 | Isolated parser | Timeout, crash recovery, Job Object 1 GiB limit, child process cleanup | NOT RUN |
| W07 | SMB / OneDrive | Throttling, disconnect/reconnect, online-only entries, no forced hydration | NOT RUN |
| W08 | File safety | Block executable/script launch; macro confirmation; no original-file mutation commands | NOT RUN |
| W09 | Stress | 100k+ and 1M synthetic metadata entries plus representative data; record p50/p95, peak RAM, scan throughput | NOT RUN |
| W10 | Packaging | Manifest verification before/after transfer; clean package, no real data | NOT RUN |
| W11 | Defender | Record engine/definitions, scan outcome, SmartScreen status | NOT RUN |
| W12 | LGPL replacement | Exact Qt modules, applicable notices, source availability and compatible library replacement test | NOT RUN |

Any failed or unexecuted required test blocks public distribution. No automatic approval. Record evidence outside the candidate and redact private paths before sharing.
