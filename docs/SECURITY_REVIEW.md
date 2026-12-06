# alpha.11 公開前安全性レビュー（2026-12-03）

対象: alpha.10のZIP内ソースとalpha.11の差分。静的レビューおよびLinux上の自動テスト。Windows、実際のNAS・OneDrive、配布EXE、実際にインストールされる依存パッケージは未検証。第三者によるペネトレーションテストではない。

## 対応済みと残課題

| 優先度 | リスク | 今回の対策 / 残課題 |
|---|---|---|
| 高 | DB・WAL・バックアップ・ログ・CSVからの本文・パス漏えい | .gitignore、README警告。暗号化は未実装。保存先ACLとBitLocker等は利用者側で管理。既存Git履歴の検査は別途必要 |
| 高 | DB削除後の残存情報 | 論理削除のみ。バックアップ・WAL・未使用ページ・FTS・OS側コピーに残る可能性。安全な消去は保証しない |
| 高 | 実行ファイル・リンクの外部起動 | Explorer UIで許可リスト以外を拒否、マクロ対応形式と旧Office形式は確認。通常文書も外部アプリの脆弱性等に依存する。拡張子判定はファイルの安全性を保証しない |
| 高 | 悪意あるOffice XML | defusedxmlを使用しDTD・実体・外部実体を拒否。Office ZIPの展開上限128MiBは既存維持 |
| 高 | PDF/画像/圧縮本文/巨大ファイルのメモリ・CPU枯渇 | 既存の容量・文字数上限は維持。解析処理の別プロセス隔離・厳密なタイムアウト・展開メモリ上限は今後。入力DBの信頼が前提 |
| 高 | 依存関係のサプライチェーン | 起動時のpip自動導入を廃止、初回セットアップを専用venv・公式PyPI・wheel限定へ変更。全依存固定・ハッシュ検証・CVE確認は未完了 |
| 高 | 外部DBや共有書込可能なDBによる情報改変 | DBは信頼できるローカルのユーザー専用ディレクトリに置くこと。他人から受け取ったDBは開かない。署名・認証は未実装 |
| 中 | ジャンクション/シンボリックリンク経由の範囲外読込 | 登録・差分・個別再処理の本文読込直前に親階層と対象を検査。OneDriveの既知クラウドタグを維持。検査とopenの間の競合（TOCTOU）は残る。NASでの追加メタデータ照会負荷は未計測 |
| 中 | ローカルIPCでの意図しないウィンドウ生成 | UserAccessOptionと短い要求メッセージのチェック・タイムアウト。同一ユーザーからの連打などDoSは残る。Windows実機未検証 |
| 中 | CSV数式注入 | DB管理と監査・旧版除外ログのCSVで先頭の数式記号等をエスケープ。表計算ソフトで再保存した場合の安全性は保証しない |
| 中 | 画面のHTML解釈 | DB由来のプレビュー文字列は既存のHTML escapeを維持。動的QLabelの主要箇所をPlainTextに変更。すべてのQtダイアログの確認は今後 |
| 中 | NAS・UNC接続 | アプリ独自のクラウド送信処理はレビュー範囲内で確認されなかった。ただし閲覧・登録時にSMB等の通信があり、接続先へWindows認証情報が送られる場合がある。不明な共有パスには接続しない |
| 中 | 原本変更 | ExplorerのQFileSystemModelはreadOnly、編集・ファイルD&D無効。DB対象削除はSQLのみ。外部アプリからの変更は防げない。旧版UIは互換用で同じ制限ではない |

SQL: 通常検索のユーザー入力はパラメータで渡されている。任意SQL実行や外部送信の実装はレビュー範囲で確認されなかったが、無脆弱性の証明ではない。

## 公開判定: まだ一般公開しない

1. 新規クリーンリポジトリを作り、コード・文書・テストのみをステージする。`git status --short` と `git diff --cached --name-only` を確認し、既存履歴に私的情報がないか調べる。`.gitignore` は既に追跡済みのファイルには効かない。実データや会社情報をGitに追加しない。
2. Windowsのクリーン環境でセットアップ、起動、複数ウィンドウ、プレビュー、各種DB更新、削除後の原本保持、ネットワーク制限、OneDrive、IPC、EXE化を確認。
3. Windows用の全依存関係・ビルドツールのバージョンとハッシュを固定する。pip-audit等による既知脆弱性の検査を実行する。Qt/C++ライブラリ等も別途確認。未検証の固定バージョンをこの段階では指定しない。
4. PySide6/Qt・PyInstaller・pypdf・Pillow・cryptography・defusedxml等のライセンスと再配布条件を確認する。特にQtのLGPL/GPL/商用条件とonefile形式の配布方法。アプリのライセンスは作者が決定する。ライセンスファイルは未確定。
5. 解析のプロセス隔離・リソース上限、DBのアクセス権と機密データのライフサイクルを整理する。公開EXEはSHA-256、依存一覧、可能ならコード署名を提供する。ウイルス対策ソフト検証も行う。

参考: https://doc.qt.io/qtforpython-6/PySide6/QtNetwork/QLocalServer.html / https://pip.pypa.io/en/stable/topics/secure-installs/ / https://github.com/pypa/pip-audit

## alpha.12 追補
圧縮本文の展開上限256 MiB・不正ストリーム拒否、画像サイズ制限、Office XML累積展開量の確認、無効ルートのプレビュー除外を追加。巨大な既存本文は読み出し/FTSトリガー等で失敗しうる。DB形式は変えていないが、古い巨大本文との完全互換は保証しない。配布準備コマンドとチェックリストを追加したが、実際のWindows依存lock生成、監査、隔離、ライセンス確認は未完了。

## alpha.13 / alpha.14 追補
- 解析ワーカー隔離はリソース制限であり権限分離サンドボックスではない。Windows Job Objectの実機検証が必要。
- 新規DBをユーザー用ローカル領域へ保存し、既知のネットワーク・クラウド同期先、リンクされたDB関連ファイルを拒否する。ACL・暗号化は保証しない。バックアップ、ログ、本文は機密扱い。OSのアクセス制御・ディスク暗号化を推奨。Gitに実DBを含めない。
- 正規表現検索はregexモジュールのタイムアウトを使用し、候補ごとの照合と検索全体の予算を制限する。I/O、展開、SQLソート等の厳密な壁時計時間制限ではない。通常検索は従来方式。依存関係の固定、監査、ライセンス確認にregexを追加する必要がある。複数タブでの負荷・巨大DB性能は未測定。

## alpha.15
Removed obsolete Tk GUI and its auto-installing build script from the Explorer package. Retained the database engine and current search tests. Windows CI uses read-only repository permissions, pinned action commits, no persisted checkout credentials, no automatic publication, and strict Qt regression tests. The dependency lock now requires regex. The actual Windows lock and vulnerability scan remain pending. Development CI without a lock is not a release gate. No dependency vulnerability or license compliance claim is made.


## beta.1
通常検索の結果用一時テーブルをディスク利用可能に変更（巨大な結果集合のメモリ負荷対策）。一時データにはファイル名・パス等が含まれるため、OSの一時領域も機密データとして保護すること。異常終了時のコミット済み/未コミットDB、FTS索引、バックアップを検証するテストを追加。`python benchmark_quality.py` は模擬DBのみを生成し、既存DBに触れない。Windows GUI/EXE、実データ、依存監査、ライセンスは未検証。詳細は QUALITY_REPORT.md。

## beta.2
- PDF・画像ライブラリを必要な形式の解析時にだけ読み込む。Office解析では不要な依存の初期化を避ける。
- 起動・ビルドの入口を launcher.py に変更。spawn子プロセスがGUIを読み込まないようにする。
- ファイルごとの解析プロセス隔離、メモリ制限、タイムアウト、ネットワーク速度制限を維持。プロセス再利用は採用しない。
- 同一Linux環境で模擬Office 20件を比較: 15.159秒 → 14.045秒（7.35%短縮、各1回）。ランチャー変更による実際のGUI/EXEでの性能差は未測定。
- 全119テスト中114合格、5スキップ（Qtなし）。Windows GUI/EXE/Job Object、実環境性能、依存監査・ライセンスは未検証。DBスキーマ変更なし。

## beta.3 — release hardening
- Reviewed DB backup and connection paths, parser containment, launch policy, IPC, dependency lock/audit and build scripts, release manifest and Git exclusions. Review is targeted static inspection, not a comprehensive penetration test.
- Replaced predictable backup temporary filename with exclusive unique file; failed replacement preserves the previous backup, temporary file cleaned on handled failure. Forced termination may leave a sensitive `.tmp` file; keep it private. Trusted local storage remains required; concurrent hostile filesystem modification is not a supported threat model.
- Manifest rejects symlinks, reparse points, hardlinks and nonregular files; writes atomically after validation and includes nested files named SHA256SUMS.txt. Assumes a trusted, quiescent candidate directory; hashes are integrity checks, not signatures.
- Release preparation collects installed wheel notices and a review inventory before generating hashes. See THIRD_PARTY_REVIEW.md for actual bundle and source/relink obligations. No license selected on author's behalf. No actual Windows build or CVE audit performed.
- Outstanding: Windows lock/audit, native dependency CVEs, Qt runtime and Job Object tests, actual license compliance, large NAS tests, antivirus and publication. DB encryption remains deferred. No changes to DB schema or search algorithms.

## RC.5 expansion risk
Newly indexed names/paths can disclose sensitive filenames even without contents. Text source code, JSON and scripts use bounded plain-text reads; they are never executed. Recognizable secret names/path components are excluded from contents, not necessarily names/paths; arbitrary credentials embedded in ordinary code/configuration cannot be reliably detected. Configuration content is disabled by default. Hidden/system indexing is opt-in; existing protected and legacy exclusions remain. Own DB/WAL/SHM/scanlock and named backup/log/export files are excluded by pathname (not a complete hard-link/alias defense). No additional elevation; reparse validation remains best-effort, not an atomic sandbox. Disabling content logically removes it from live files and FTS rows, not historical backup, SQLite free pages, WAL snapshots or old exports. Hidden/system switches do not retroactively purge existing index rows. Policy changes may take time on large DBs; Windows and 1M-row validation outstanding.
