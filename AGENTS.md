# 新しいエージェントへの導入

Python 3.9 以上。既定は変更予定の表示のみ。対象のプロジェクトとハーネス本体は別フォルダに置く。インストール前に、利用者の指示と既存のエージェント設定を確認する。対象の外への公開や追加課金の承認は含まれない。

## エージェントが実行する手順

1. ハーネスのルートから下記を実行。既存の記憶と分ける場合は最初に HARNESS_MEMORY_DIR と HARNESS_STATE_DIR を対象専用の非公開フォルダに設定し、以後も同じ環境を使う。
2. `python -B bin/bootstrap.py` で OS、Python、起動元の環境変数を確認。候補なし・複数なら自動選択しない。下例の codex を対象に合わせる。Claude だけはユーザー全体の設定に作用する。
3. 自己テストとプレビューを確認し、対象が正しければ適用。診断が失敗したら出力の false を解決して再診断する。予算超過の解消を目的に上限を緩めない。
4. 新規セッションで ENTRY.md の指示を読めるか確認し、導入済みと未確認を分けて報告する。ホストがファイルを読んだか、フックを許可したかは静的検査では判定できない。

```powershell
python -B bin/selftest.py
python -B bin/bootstrap.py --agent codex --project ../my-project
python -B bin/bootstrap.py --agent codex --project ../my-project --apply
python -B bin/doctor.py --agent codex --project ../my-project
python -B bin/token_budget.py --agent codex --cwd ../my-project
```

| --agent | 導入先 | 起動時の動作 |
|---|---|---|
| claude | ~/.claude の CLAUDE.md と settings.json | 従来のフック。--project は設定先を変えない |
| codex | AGENTS.md | 入口を参照。直下に AGENTS.override.md があれば競合停止 |
| gemini | GEMINI.md | 入口を参照 |
| cursor | .cursor/rules/memory-and-token.mdc | 常時適用のルールから入口を参照 |

Claude 以外は自動フックなし。指示ファイルの適用範囲・優先順位・外部パス参照の可否はホストで確認する。指示にはローカルの絶対パスが入るため、共有前に差分を確認する。予算は候補ファイルの静的推定。上位フォルダ等を含むため過大・過小の両方があり得る。agent_budgets の値が budget_bytes より優先する。プロファイル別に履歴を分離する。

## 記憶と改善

- memory.py search は共通分のみ。--agent alice は Alice のみ。これは検索範囲の指定であり、アクセス制御にはならない。機密境界には別の保存先と OS 権限を使う。
- 本文ハッシュで同サイズ・同一日時の変更も検出。全件をローカルで読むため大規模な記憶や低速な同期先では遅くなる。モデルへの入力は検索結果のみ。
- 説明を更新したら `python -B bin/memory.py sync` で既存の定型 global 行を同期し、重複を除き検索索引も再構築する。手書き行は保持。壊れたリンクや欠落した行は利用者の意図を確認する。Claude 起動時は表示範囲内で説明を再取得する。
- [RUN.md](RUN.md) で目標を固定し、失敗時は根拠から原因を絞る。性能課題には [比較実験](STACK.md) を用いる。改善後に同一条件で再検証し、`python -B bin/improve.py task-id` で履歴を読む。成功後は再利用できる教訓を選び、同じコマンドに `--name stable-key --lesson "次回の判断を変える短い教訓"` を付ける。既存名の上書き、未検証の昇格、常時指示への追記はしない。特定の役割だけなら --agent も付ける。

## 更新と復旧

[機能表](capabilities.json) の version と `git rev-parse HEAD` を控える。更新前に git status で未保存変更を確認し、変更がなければ `git pull --ff-only`。自己テスト、プレビュー、診断を再実行する。旧版の prove.py が使っていた終了コード方式は明示指定に変更。旧試行の履歴は保持し、新規タスク ID で新しい検証計画を始める。

接続解除は対象と同じ bootstrap コマンドに --rollback を追加してプレビューし、--apply で確定する。記憶と台帳は残る。プロジェクト版は管理部分だけを外し、専用ファイルは空で残る場合がある。管理部分を編集した場合は自動上書きを止める。旧版へ戻す場合は新しい接続を解除後、保存したコミットを別のクリーンなコピーでチェックアウトして旧版の導入手順を使う。個人データの自動巻き戻しは行わない。
