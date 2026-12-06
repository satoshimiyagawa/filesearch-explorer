# 開発と配布

各コマンドはリポジトリ直下で実行します。

| 作業 | コマンド |
|---|---|
| 開発用のインストール | `python -m pip install -e ".[build]"` |
| 全体回帰テスト | `python -m scripts.ci_check` |
| 100万件の合成DBで性能測定 | `python -m scripts.benchmark_mixed --rows 1000000 --samples 3` |
| 配布候補のビルド | `python -m scripts.build_Explorer_EXE --release-candidate` |
| 配布候補の起動確認 | `python -m scripts.smoke_frozen release_candidate/FileSearchExplorer.exe` |
| 既存DBのコピーで起動確認 | 上のコマンドに `--existing-db <既存DBへのパス>` を追加 |
| 依存ロックからの候補作成 | `.\scripts\prepare_release.bat --reviewed-lock 3.15` |

ソース版のポータブルDBは起動時の作業フォルダ、配布EXEのポータブルDBはEXEと同じフォルダに作成されます。従来の `run_Explorer.bat` はリポジトリ直下から起動します。DBファイル名と保存形式は従来どおりです。

PyInstallerとソース版は同じ `filesearch_explorer.launcher` を入口として使います。解析子プロセスは `freeze_support()` から起動し、Qtの初期化は親プロセスの起動時に行います。

GitHub ActionsではWindows x64のPython 3.12～3.15でパッケージをインストールして全体回帰を実行します。3.15では配布候補も起動します。レビュー済みロックがあるバージョンではハッシュ付きで依存を導入し、依存監査を実行します。ビルド確認用の配布候補には、公開ZIPに必要なライセンス・対応ソースの同梱作業が別途必要です。

`docs/` 内のRC時点の記録には、当時のファイル配置と検証状況が記載されています。現行のコマンドは本ページを参照してください。

## 次版の公開前タスク

- src layout移行後のGitHub ActionsをWindowsの各対象Pythonで確認する。
- 配布用ZIPのライセンス・対応ソース・マニフェストを確認し、配布候補を検証する。
