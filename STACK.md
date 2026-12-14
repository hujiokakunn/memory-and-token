# AI が選ぶ実行手順

このファイルの親を基準にする。依頼と権限、秘密の保護、記憶規約、費用の承認が優先。外部送信、モデル変更、課金、常駐設定は手順に書いてあっても自動許可されない。Claude Code は初回だけ [対応表](pstack/docs/harness/claude-code.md) を読む。未提供の機能は実行済みにせず、代替と差を明記する。

## 必要なファイルだけ読む

- 小さな変更は [RUN.md](RUN.md) の固定条件で検証。開発全体を任されたら [poteto-mode](pstack/skills/poteto-mode/SKILL.md) で手順を選び、同階層の playbooks から該当するものだけを使う。
- 同一課題の競争は arena、分担は swarm。別々の作業領域に同じ基準点と合格条件を渡し、相互評価、統合、再検証まで行う。エージェントが使えなければ現在の AI が候補を作り、下の並列評価を使う。
- 性能改善は benchmark-checklist と [hillclimb](pstack/skills/poteto-mode/playbooks/hillclimb.md)。品質を固定し、仮説ごとに変更して測定。改善した候補だけを採用し、実際の依頼の入口で回帰検査。目標、試行上限、停滞時の停止条件を事前に固定する。
- 設計は architect、影響は blast-radius、振る舞いの証明は create-verification-skill、形式検証は create-formal-verification-skill、状態遷移は statechart。課題の分類と再現は [Benny](pstack/automations/benny/README.md) を参照し、接続や投稿は承認の範囲内で行う。
- その他も /名前 または /pstack:名前 の指定で pstack/skills/名前/SKILL.md を読む。実在するディレクトリ名だけを使う。[全機能一覧](pstack/README.md) と [使い方](pstack/docs/guide/README.md) は必要時だけ参照する。

## ローカルの比較と探索

AI が課題ごとに信頼できる測定プログラムを作る。最後の引数に候補名または整数を受け、品質検査失敗なら非ゼロ終了、合格なら標準出力に有限な数値を1個だけ出す。次は PowerShell 用の動作例。

```powershell
py -B bin/experiment.py --arena 0 4 7 --jobs 3 -- py -c "import sys; print((int(sys.argv[1])-7)**2)"
py -B bin/experiment.py --tune 0 0 12 --target 0 -- py -c "import sys; print((int(sys.argv[1])-7)**2)"
```

arena は先頭が基準。tune は下限・初期値・上限で指定し、左右を比較して改善が止まれば刻みを半減する。既定は小さいほど良い。大きいほど良い指標には --maximize を使う。全試行の値と中央値、採用候補を JSON 行で返す。設定の適用と最終確認は AI が行う。局所探索のため大域最適の保証はない。

既定は各3回、探索5ラウンド、1回60秒、直列。--repeat、--rounds、--timeout、--jobs で変更する。時間測定は資源競合を避け直列で行う。終了0は比較成立（目標指定時は達成）、1は目標未達、2は測定不成立や引数エラー。候補の失格も確認する。各回は異なる空の一時ディレクトリで動くためスクリプト等は絶対パスで渡す。環境変数やファイル権限は継承し、孫プロセスは停止できない。未信頼コード、機密、常駐処理を渡さない。
