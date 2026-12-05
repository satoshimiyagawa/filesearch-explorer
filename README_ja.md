# FileSearch Explorer

**[Windows x64 ポータブル版をダウンロード](https://github.com/satoshimiyagawa/filesearch-explorer/releases/download/v2.0.0-rc.6.1/FileSearch_Explorer_v2_0_rc6_Windows_x64.zip)**

[English](README.md)

Windows向けのファイルブラウザー兼全文検索ツールです。登録したフォルダのファイル名・パス・対応形式の本文をローカルDBから検索できます。日本語の全文検索、正規表現、21分類・拡張子による絞り込み、DB本文プレビューに対応します。

## 使い方

1. Windows x64にPython 3.15をインストールします。
2. PowerShellで `.\setup_Explorer.bat 3.15` を実行します。
3. `.\run_Explorer.bat --portable-db` で起動します。
4. ファイルメニューの「DB管理」で検索対象フォルダを追加し、DB更新を開始します。

`--portable-db` を指定した場合、検索DBはソースと同じフォルダに作成されます。普段使いのDBを試す場合は、旧版を閉じてからバックアップのコピーで確認してください。

検索や登録は元ファイルを編集しません。ファイルを外部アプリで開いた後は、そのアプリの操作が元ファイルに影響することがあります。DBにはパスや抽出本文が入るため、DB・ログ・バックアップを共有しないでください。

## リリース

現在のソースは **2.0.0 RC.6** です。Windows Python 3.15で100万件の合成DBを検証し、実データのコピーで旧版からの移行・差分更新・復元を確認しました。実NASの転送・復旧と、OneDriveのオンライン専用文書は追加確認中です。

Windows版は [GitHub Releases](https://github.com/satoshimiyagawa/filesearch-explorer/releases) のポータブルZIPを展開し、FileSearchExplorer.exeを起動してください。本体は [MITライセンス](LICENSE) です。
