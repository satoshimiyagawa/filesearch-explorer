> RC.4の歴史資料です。RC.5では再ビルドと新しい配布候補の検証が必要です。

# RC.4 最終公開準備（ソース監査用、非公開）

実行ファイルの再ビルドは不要。RC.4の既存候補を維持する。この資料の追加はアプリのバージョン変更ではない。

## 確認済みの証跡
- 利用者のWindows画面でPython 3.15配布候補生成とmanifest照合の成功を確認。個別の監査ログ、テスト合格数は未取得。
- 利用者から通常動作に問題なしとの報告あり。W01～W12の個別合格は未認定。
- 提供された46件の固定lockを同梱し、書式を検証した。実wheelのハッシュはこの環境で再検証していない。

## 次にWindowsで行うこと
現在のRC.4フォルダに、このパッケージの inspect_candidate.py だけをコピーする。release_candidateは変更しない。PowerShellで以下を実行する。

```powershell
py -3.15 .\inspect_candidate.py .\release_candidate .\candidate_inventory.json
```

candidate_inventory.json と、release_candidate 内の dependency_inventory.json、third_party_notices/NOTICE_INVENTORY.json を共有する。パスや個人情報を確認し、実DBや原本は送らない。出力先に既存ファイルがある場合は別名を指定する。これはファイル名ベースの棚卸しであり、ネイティブバイナリの正確な版・ライセンスを自動認定しない。

Windows Defenderで候補フォルダをスキャンし、結果を記録する。テスト用コピーを使う。検証用JSONは配布物に含めない。

## 公開判定
- 本体MITライセンス案は作者の権利・選択確認後に採用する。現時点ではライセンス許諾なし。
- Qt/PySide6の実際のDLL・プラグインと対応するソース提供方法、通知、交換・再リンクの条件を確認。GPL専用モジュールがあれば別途判断。
- GitHubは新規privateリポジトリを推奨。初回コミット前にステージ済み差分を目視確認し、公開時にはprivate vulnerability reportingを有効化する。
- Windows試験票、ネイティブ依存の脆弱性確認、Defender、ライセンス、本体著作権確認が未完了。正式公開は保留。

参考: https://doc.qt.io/qt-6/licensing.html / https://doc.qt.io/qt-6/lgpl.html / https://docs.github.com/en/code-security/how-tos/report-and-fix-vulnerabilities/configure-vulnerability-reporting/configure-for-a-repository
