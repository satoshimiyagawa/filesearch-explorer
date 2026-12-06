# Release status / 公開判定

## RC.6 検証版

**公開判定は保留。**

| 項目 | 状態 |
|---|---|
| 性能 | Windows Python 3.15で合成DB100万件、圧縮本文5万件、合成ファイル1万件を検証。検索の比較は同一DBで実行 |
| Windows実機 | ユーザーから動作確認済みの報告あり。対象操作の詳細は未記録。リンク、NAS、OneDrive、配布EXEの隔離解析は別途確認 |
| 既存DB | 旧スキーマを模したDBのテストあり。実際のRC.4 DBのコピーによる移行・差分更新・復元は未実施 |
| 配布バンドル | Qt Virtual Keyboardの除外を検証。OpenSSL修正版を含む実行環境で再ビルドし、最終バンドルの依存とQt再配布条件を確認する |
| 公開準備 | 本体MITは候補。権利確認、日英文書、第三者通知、GitHubの履歴と配布物の最終確認、別途の公開承認が必要 |

## RC.5 release status / 公開判定

**BLOCKED — not approved for public distribution.**

| Gate | Status |
|---|---|
| JP/EN README and current operation guide | Prepared |
| Windows acceptance matrix | Prepared; not executed |
| Dependency lock and explicit review | Tooling prepared; Windows py315 lock supplied and format validated |
| Python dependency vulnerability audit | RC.4 passed per user screenshot; RC.5 rerun required |
| Native dependency vulnerability and license inventory | Not verified |
| Frozen Windows EXE, isolation, NAS performance | RC.4 build succeeded; RC.5 build and acceptance pending |
| Source/asset ownership and application license | Owner decision pending; MIT candidate only |
| Qt redistribution obligations and source availability | Pending exact bundle review |
| Antivirus, signing/SmartScreen policy | Pending |
| Private vulnerability reporting and Git history review | Pending |
| Public repository/release | Not created by this work |

Hash comparison detects changes relative to a trusted manifest, not publisher identity or malicious replacement of both files and manifest. Keep an independently trusted hash of the manifest. Candidate generation and automated tests are not publication approval.

## RC.2
Python 3.12～3.15のインストール済みWindows x64安定版を自動検出。`prepare_release.bat 3.15` で明示指定し、lockをレビューしてから `prepare_release.bat --reviewed-lock 3.15` を実行（初回と同じバージョン）。バージョン別lockを使用し、依存解決失敗時は停止。実際のWindows互換性、依存監査、CI、EXEは未検証。

## RC.3
Offline acceptance checklist added. From source root after successful candidate generation:

```
py -3.15 acceptance_gate.py init release_candidate acceptance_record.json
py -3.15 acceptance_gate.py check release_candidate acceptance_record.json
```

Use the selected installed Python version instead of 3.15 if necessary. Fill each status and sanitized evidence after actual testing; the manifest hash binds the record to the candidate. The checklist cannot authenticate self-reported evidence. Human review remains required. No Windows run, license approval or publication is claimed.

## RC.4
Windows RC.3 test report: 132 tests, 2 failures, 2 errors, 3 skips. Corrected test fixtures for PDF existence, native path separators, and regex match precedence. Real loop test uses a directory junction on Windows and a symlink elsewhere; cloud exclusion test is independent. TabState now normalizes the initial folder as well as subsequent navigation. No search or database schema changes. Linux regression: 134 tests, 129 pass, 5 GUI skips. Windows junction and full Windows release run remain unverified. Reuse the previously reviewed py315 lock in a clean extraction (do not copy .release-venv or release_candidate).

## Final review
See FINAL_REVIEW_ja.md. Existing RC.4 binary remains unchanged. No publication approval.

## RC.5
All-file registration changes require new Windows build and acceptance evidence. Linux CPython 3.13.5: 143 tests, 138 passed, 5 Qt skips. Synthetic 100k metadata rows: integrity OK; see RC5_BENCHMARK.json. Million-row, actual NAS/OneDrive and Windows performance, final dependency/native license review, Defender and publication remain pending. RC.4 evidence cannot approve RC.5.
