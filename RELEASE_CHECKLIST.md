# Release gate / 公開前チェック (RC.2)

状態: 非公開の開発版。公開許可ではない。GitHubへのpush/release作成は実行していない。

## 1. Windows x64 / Python 3.12～3.15（候補）で候補作成

1. 本ZIPを新規のユーザー専用フォルダに展開する。実データ、既存DB、社内ネットワークは使用しない。
2. `prepare_release.bat` を初回実行。公式PyPIのwheelを解決し、選択したPython専用のlock（例: `requirements_windows_x64_py315.lock`） に全依存のバージョンとSHA-256を生成する。既存lockは自動上書きしない。終了コード2はレビュー待ち。
3. lockを目視レビュー（配布元、バージョン、依存、利用許可）。承認できなければ中止。lockを手動で改訂する場合も再監査する。
4. 再度 `prepare_release.bat --reviewed-lock 3.15`（初回と同じバージョンを指定）。新規仮想環境へハッシュ検証付きで導入、pip check、pip-audit、回帰テスト、onedir候補ビルド、依存一覧、SHA256SUMS.txt生成を順番に実行。どれか失敗すれば後続工程は実行しない。再実行は `.release-venv` と候補フォルダを確認して手動で削除するか新規展開先を使用する。
5. `release_candidate` は未承認の候補。監査結果が0件でも未知脆弱性やQtのC++依存の安全性を保証しない。ライセンス確認、Windows実機試験、署名等を済ませるまで公開禁止。

通常の `setup_Explorer.bat` / `build_Explorer_EXE.bat` は従来の開発用途（単体EXE）。公開候補には使用しない。単体EXEの正式配布を断念したわけではないが、Qtの再リンク・交換手段を整理するまではonedirを優先する。

## 2. 手動受入試験（すべて未実施）

- [ ] 管理者権限なしのWindows 10/11 x64、Python未導入のクリーン環境で起動。
- [ ] Qt画面のDPI 100/150/200%、複数タブ、複数ウィンドウ、プレビュー、フィルター、左パネル、DB管理。
- [ ] 旧DBのコピーで件数と検索内容を照合。圧縮/非圧縮の両方、DB整合性、バックアップ/再開。
- [ ] 無効化されたルートは検索/本文プレビューとも非表示。登録削除後も原本が同一ハッシュで残る。
- [ ] 低速・切断・再接続したテストSMB、OneDriveのオンライン専用ファイル、リンク・ジャンクション、読み取り拒否、ディスク不足。
- [ ] 悪意ある/壊れたPDF、Office、画像を隔離されたテスト環境で扱う。資源枯渇、応答性、中断を評価。
- [ ] 原本の変更コマンドがなく、実行ファイルの直接起動を拒否する。マクロ文書は確認が出る。
- [ ] Defender等でスキャン。誤検知・署名・SmartScreenの扱いを確認。
- [ ] 実データがないクリーンな候補ディレクトリから配布物を生成し、SHA-256を再計算する。テストで生成したDB/ログは配布しない。

## 3. 公開前の未解決項目（ブロッカー）

- Windows上のlock確定・pip-audit実行・GUI/EXE検証。Qt/Python/SQLite/OpenSSL等のネイティブ依存の既知脆弱性は別途確認。
- 解析処理の別プロセス化、タイムアウト・メモリ制限。既存ネットワーク速度制御を壊さない設計とWindows実機検証が必要。実装済みだがWindowsのJob Object・配布EXEと性能は未検証。
- DBの暗号化・アクセス制御。現行は平文または圧縮であり暗号化ではない。ユーザー専用ローカル保存先・NTFS ACL・BitLocker等を利用する。共有/クラウド同期先や他人が書き込める場所にDBを置かない。バックアップや削除済み本文の残存にも注意。
- アプリ自身のライセンスは作者が選ぶ（MIT候補、未決定）。第三者コードの権利確認。Qt/PySide6の実際に同梱されるモジュールとライセンスを調査し、ライセンス文書、対応ソースの提供方法、改変/交換/再リンク等の要件を満たす。onedirだけでは適合を保証しない。
- 依存一覧はメタデータであって正式なSBOMや完全なライセンス一覧ではない。PyInstallerの例外と他ライブラリの条件は別々に確認する。
- Gitの既存履歴、作者の勤務先情報・第三者情報・秘密の検査。新規非公開リポジトリから始め、`git diff --cached --name-only` と差分本文を確認してから公開する。

参考: https://pip.pypa.io/en/stable/topics/secure-installs/ / https://pip.pypa.io/en/stable/reference/installation-report/ / https://github.com/pypa/pip-audit / https://doc.qt.io/qt-6/licensing.html / https://doc.qt.io/qtforpython-6/overviews/qtdoc-lgpl.html / https://www.pyinstaller.org/en/stable/license.html

## alpha.15
- CI構成を追加。GitHub Actions上での実行は未確認。
- 旧Tkinter GUI専用ファイルを除外。旧版が必要ならalpha.14以前の別フォルダを利用する。
- lock生成時の必須依存にregexを追加。Windows上で実際に生成・レビューするまでlockは未確定。
- `ci_check.py` はQt未導入やGUIテストのスキップを失敗扱いとする。シンボリックリンク権限等の環境依存スキップは別途確認する。


## beta.1
通常検索の結果用一時テーブルをディスク利用可能に変更（巨大な結果集合のメモリ負荷対策）。一時データにはファイル名・パス等が含まれるため、OSの一時領域も機密データとして保護すること。異常終了時のコミット済み/未コミットDB、FTS索引、バックアップを検証するテストを追加。`python benchmark_quality.py` は模擬DBのみを生成し、既存DBに触れない。Windows GUI/EXE、実データ、依存監査、ライセンスは未検証。詳細は QUALITY_REPORT.md。

## beta.2
- PDF・画像ライブラリを必要な形式の解析時にだけ読み込む。Office解析では不要な依存の初期化を避ける。
- 起動・ビルドの入口を launcher.py に変更。spawn子プロセスがGUIを読み込まないようにする。
- ファイルごとの解析プロセス隔離、メモリ制限、タイムアウト、ネットワーク速度制限を維持。プロセス再利用は採用しない。
- 同一Linux環境で模擬Office 20件を比較: 15.159秒 → 14.045秒（7.35%短縮、各1回）。ランチャー変更による実際のGUI/EXEでの性能差は未測定。
- 全119テスト中114合格、5スキップ（Qtなし）。Windows GUI/EXE/Job Object、実環境性能、依存監査・ライセンスは未検証。DBスキーマ変更なし。

## beta.3
- [x] Targeted backup and distribution integrity hardening; regression fixtures added.
- [x] Preliminary Qt/PyInstaller license review and installed-wheel notice collection implemented.
- [ ] Verify actual frozen runtime license inventory and source provision; choose application's own license.
- [ ] Complete Windows dependency lock, actual audit, GUI/EXE validation and antivirus check. Do not publish merely because candidate generation succeeds.

## RC.1
- 公開候補の生成には `--reviewed-lock` を明示する。lock書式を検証し、生成後はハッシュ照合を行う。
- WINDOWS_ACCEPTANCE.md に試験証跡を記録し、RELEASE_STATUS.md の公開ブロッカーを解消する。
- 本体ライセンス未確定。公開はまだ不可。

## RC.2
Python 3.12～3.15のインストール済みWindows x64安定版を自動検出。`prepare_release.bat 3.15` で明示指定し、lockをレビューしてから `prepare_release.bat --reviewed-lock 3.15` を実行（初回と同じバージョン）。バージョン別lockを使用し、依存解決失敗時は停止。実際のWindows互換性、依存監査、CI、EXEは未検証。
