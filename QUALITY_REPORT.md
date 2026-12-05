# beta.1 quality validation

- Baseline: alpha.15. No schema changes. No new user-facing features.
- Normal search uses SQLite FILE temp store, allowing large temporary result tables to spill to disk. This is not a hard process memory limit. OS temporary storage can contain sensitive result metadata; use a trusted local account and encrypted local storage where appropriate.
- Added crash-recovery regression: abrupt exit after one committed insert and one uncommitted insert; verifies rollback, committed row search, FTS integrity, foreign keys, and backup recovery.
- Automated tests: 116 total, 111 passed, 5 skipped (Qt not installed), 0 failures. Linux, Python 3.13.5 / SQLite 3.46.1. No actual Windows Job Object or GUI/EXE test.
- Synthetic benchmark: see BENCHMARK_RESULTS.json. 25,000 rows, 5 samples per search, first 200 results plus count. Data is short and repetitive, not representative of a real large NAS. No before/after timing or peak RSS measurement; not evidence of a speedup or a memory ceiling.
- Actual local indexing: 20 minimal OOXML files with per-file process isolation; 1.18 files/s. Startup overhead is a concern; profile on Windows before considering bounded worker reuse. Do not weaken isolation without measuring the security impact.

## Windows validation
Run setup_Explorer.bat if needed; then `python ci_check.py` and `python benchmark_quality.py --rows 25000 --documents 20` from the prepared Python environment. To verify with a larger synthetic dataset, use `--rows 100000` (requires free local disk space). Test EXE startup, tabs, search filters, regex, preview, DB update/stop/resume on a disposable local copy of the existing DB. Verify memory limits, NAS rate control, and antivirus separately. Run prepare_release.bat for the Windows dependency lock and audit; review the generated lock first. Do not publicly distribute until dependencies, licenses and Windows tests pass.

## beta.2
- PDF・画像ライブラリを必要な形式の解析時にだけ読み込む。Office解析では不要な依存の初期化を避ける。
- 起動・ビルドの入口を launcher.py に変更。spawn子プロセスがGUIを読み込まないようにする。
- ファイルごとの解析プロセス隔離、メモリ制限、タイムアウト、ネットワーク速度制限を維持。プロセス再利用は採用しない。
- 同一Linux環境で模擬Office 20件を比較: 15.159秒 → 14.045秒（7.35%短縮、各1回）。ランチャー変更による実際のGUI/EXEでの性能差は未測定。
- 全119テスト中114合格、5スキップ（Qtなし）。Windows GUI/EXE/Job Object、実環境性能、依存監査・ライセンスは未検証。DBスキーマ変更なし。

## RC.5
Linux CPython 3.13.5: 143 tests, 138 pass, 5 Qt skips. Eight new all-file policy tests passed, including metadata-only no parser invocation, additive DB migration, group/extension filters, policy re-enable without mtime change, selected-mode queue restart, secret/hidden handling, self-DB exclusion and synthetic Windows attribute checks. Windows-specific real attribute branch and GUI assertions require Windows retest. Synthetic 100,000 metadata rows: 42,250,240 bytes, FTS integrity via regression tests and SQLite integrity OK; search medians 6.62–60.29 ms on four cases. See RC5_BENCHMARK.json. Direct insertion benchmark does not measure real file traversal. Million-row, Windows/NAS performance and full security review remain pending.
