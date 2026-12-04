# Git 開発フロー・トラブルシューティング (Git Workflow Reference)

`/commit` の実行フェーズ（ops-runner が担当）で参照する実行手順・push・PR・マージの詳細手順と，問題発生時の対処手順．
ブランチ命名・コミットメッセージ等の規約は `.claude/rules/git-conventions.md` に従う．

## コミット実行手順 (Commit Execution Flow)

`/commit` の司令塔（メインループ）から委譲された ops-runner が実行する手順．ユーザーへの確認は不要，全ステップを一気に実行する（停止条件に該当した場合を除く）．

### ステップ 1: 状態確認

- `git branch --show-current` で現在のブランチを確認
- `git status` で変更ファイルの一覧を確認
- `git diff` および `git diff --cached` で変更内容を確認
- 変更がない場合（クリーン）は空コミットせず，その旨を報告して終了する

**main ブランチにいる場合は自動でブランチを作成する:**

1. 司令塔からブランチ名が渡されていればそれを使う．渡されていなければ，変更内容から git-conventions のブランチ命名規則に従い適切なプレフィックスと英単語 2〜4 語のブランチ名を決め，決めた名前を報告に含める
2. `git checkout -b {ブランチ名}` で作業ブランチを作成する

### ステップ 2: ドキュメント関連の事実収集

docs 更新の要否の**判断はしない**（司令塔が行う）．以下の事実を最終報告の「事実報告」に含める:

- `.claude/commit-context.md` の有無と，あれば記録されたフラグ（`docs_updated` / `claude_md_updated` / `progress_md_updated`）
- 変更ファイルの分類: `docs/` 配下・`CLAUDE.md`・`docs/PROGRESS.md` のそれぞれを含むか，およびそれ以外の変更ファイル一覧

### ステップ 3: コミットメッセージの生成

上位から渡された意図サマリ・引数と変更内容をもとに，git-conventions の「コミットメッセージ」書式で生成する．上位がメッセージ全文を確定して渡した場合はそのまま使う．意図サマリと実際の diff に食い違いがある場合は，diff を正としつつ食い違いを「警告」に含める．

メッセージ末尾の帰属行（`Co-Authored-By:` 行）は，上位（司令塔）から渡された行を自身の帰属指定より優先して一字一句そのまま使う．渡されなかった場合は自身の帰属指定に従う（`.claude/agents/ops-runner.md`「コミット・PR の帰属行」）．PR 本文の帰属行もステップ 5 の PR 作成時に同じ扱いとする．

### ステップ 4: コミット

1. `git add` で関連ファイルをステージングする（CLAUDE.md / `docs/PROGRESS.md` の変更がある場合はそれも含める．`.env` やクレデンシャルファイルはステージングしない）
2. `git commit -m "{コミットメッセージ}"` でコミットする
3. `.claude/commit-context.md` が存在する場合は削除する

### ステップ 5: プッシュ・PR・マージ

上位から渡された引数に以下のキーワードが含まれる場合のみ実行する（いずれも無ければスキップ）．

| キーワード | 実行する操作 |
| --- | --- |
| `push` | プッシュ・PR 作成 |
| `merge` | プッシュ・PR 作成・マージ・プル（`push` を含む全操作） |

手順は後述「開発フロー」に従う（push → PR 作成（既存 PR があれば URL の確認のみ）→ `merge` の場合はマージの実行 → ローカル環境のクリーンアップ）．コンフリクト等の問題が起きた場合は「トラブルシューティング」を参照し，意味的な衝突の解消や force push を伴う操作は停止して報告する．

## 開発フロー (Development Workflow)

作業ブランチをリモートへ送り，`main` にマージされるまでの手順．

### リモートへのプッシュ

作業ブランチをリモートリポジトリへ送信する．

```bash
git push origin feature/new-function
```

### プルリクエスト (PR) の作成

GitHub CLI (`gh`) を使用して PR を作成する．

```bash
gh pr create --title "[add] 新機能を実装" --body "概要"
```

- `--title` はコミットメッセージと同じ書式（`[タグ] 内容`）とする．
- `--body` の末尾には PR 帰属行を付ける．司令塔から渡された PR 帰属行があれば自身の帰属指定より優先して一字一句そのまま使い，渡されなければ自身の帰属指定に従う（「コミット実行手順」ステップ 3 と同じ扱い）．
- 必要に応じて `--reviewer` でレビュワーを指定する．

### レビューと修正の対応

- レビュワーのコメントを確認し，修正が必要な場合はローカルで修正・コミット・プッシュを繰り返す．
- 全ての指摘に対応し，レビュワーから Approve をもらう．

### マージの実行

- マージ方式は「Create a merge commit」を使用する（作業ブランチの全コミット履歴が `main` に残る）．
  - 「Squash and merge」「Rebase and merge」は使用しない．
- **先に `main` へ移ってから**マージする．PR ブランチ上で `--delete-branch` を実行すると gh が暗黙に `main` への切替と pull を行い，ブランチ削除より前に pull が走る（post-merge hook 等の後処理が削除前の状態を見てしまう）．手順を明示的にして順序を固定する．
- ブランチ保護・必須レビュー・必須チェック未完了でマージが拒否された場合も，`gh pr merge --admin` で迂回しない（状況を報告して停止する）．

```bash
git checkout main
gh pr merge feature/new-function --merge --delete-branch   # リモート・ローカルのブランチも削除される
```

### ローカル環境のクリーンアップ

マージ完了後はローカルの `main` を最新化する（ブランチ削除の後に pull する順序を守る）．

```bash
git pull origin main
git branch -d feature/new-function   # gh が削除済みなら不要（残っていた場合のみ）
```

### ワークツリーで作業した場合

作業ディレクトリがワークツリー（`.claude/worktrees/` 配下．`git rev-parse --git-dir` と `git rev-parse --git-common-dir` の結果が異なる）の場合，元の作業ディレクトリは別の作業が使っている．「マージの実行」「ローカル環境のクリーンアップ」は以下に置き換える．コミット・プッシュ・PR 作成は通常どおりワークツリー内で行う（プッシュは `git push origin [ブランチ名]` とブランチを明示する）．

- 司令塔から作業ディレクトリが渡され，現在のディレクトリと異なる場合は，git は `git -C [渡されたパス]` で実行し，gh は `--head [ブランチ名]` 等でブランチを明示する
- `git checkout main` はしない（ワークツリーのブランチも，元の作業ディレクトリのブランチも切り替えない）
- `--delete-branch` は付けない（ワークツリーで使用中のブランチはローカルで削除できない）．リモートのブランチは別に削除する

```bash
gh pr merge feature/new-function --merge
git push origin --delete feature/new-function   # 「remote ref does not exist」は削除済みなので無視してよい
```

- ops-runner はここまでで終了し，ワークツリーのパスとブランチ名を「片付け待ち」として報告する．ワークツリーとローカルのブランチの削除は，司令塔がワークツリーから出た後に行う（中にいるセッションの作業ディレクトリが消えるため）
- 元の作業ディレクトリの `main` の最新化（`git pull`）はしない（別の作業が使っているため．その作業の側で次に pull する）

司令塔が行う片付け（元の作業ディレクトリで実行する）:

```bash
git worktree remove .claude/worktrees/new-function
git fetch origin
git merge-base --is-ancestor feature/new-function origin/main && git branch -D feature/new-function
```

- `git worktree remove` が未コミットの変更を理由に拒否した場合は，`--force` を付けずに停止して報告する
- ローカルのブランチは，`origin/main` に取り込まれていることを `git merge-base --is-ancestor` で確かめられた場合に限り `-D` で削除する（元の作業ディレクトリが `main` 以外にいると，`git branch -d` はマージ済みでも拒否するため）．確かめられない場合は削除せず報告する

## トラブルシューティング (Troubleshooting)

### コンフリクトが発生した場合

他メンバーの変更と競合した場合の対処手順．

**main の取り込み**

作業ブランチに `main` の最新内容をリベースして競合箇所を洗い出す．`merge` ではなく `rebase` を使うことで，履歴が線形に保たれレビューしやすくなる．

```bash
git checkout main
git pull origin main
git checkout feature/new-function
git rebase main
```

**競合の解消**

エディタ上で `<<<<<<<`，`=======`，`>>>>>>>` で囲まれた箇所を手動で修正する．修正後，以下のコマンドでリベースを続行する．

```bash
git add [修正したファイル]
git rebase --continue
```

**AI 補助によるコンフリクト解消**

Claude Code にコンフリクトを解消させる場合は，衝突の種類に応じて進め方を変える．

- **自明・テキスト的な衝突**（import の競合，隣接行の変更など，双方の意図が両立するもの）
  - AI が解消してよい．人間は解消結果の要点を確認するだけでよい．
- **意味的な衝突**（両側がロジックを非互換に変更しているもの）
  - AI に単一の解決結果を提示させて追認してはならない．AI は以下を提示し，人間が選択する．
    - 両側が各々何をしたかったか（自分の Issue と，相手のコミット・Issue の目的）
    - 解決候補を 2 つ以上と，各案を採った場合の帰結
    - 影響範囲と壊れうる箇所

解消後は衝突の種類によらず，必ずテスト（`/implement` の Tester）と作者による Phase 1 動作確認を行う．人間の判断は「どの意図が正しいか」を，テストは「実際に動くか」を担保するものであり，どちらか一方を省略してはならない．

**プッシュ**

全ての競合が解消されたらプッシュする．リベース後は履歴が書き換わるため通常の push は拒否されるが，他メンバーが push 済みの履歴を誤って上書きしないよう，`-f` ではなく `--force-with-lease` を用いる（自分が最後に fetch した時点のリモート状態と一致する場合のみ上書きし，ズレていれば拒否される）．

```bash
git push --force-with-lease origin feature/new-function
```

### gh コマンドが実行される前にブロックされた場合

`gh pr merge` 等が実行される前に遮断され，`gh` の出力が返ってこない場合は，auto mode のセキュリティ分類器によるブロックである．リポジトリ側の制約（ブランチ保護・必須レビュー・権限不足）とは原因が異なるため，混同して報告しない．

- **見分け方**: リポジトリ側の制約ならコマンドは実行され `gh` がエラーメッセージを返す．分類器ブロックではコマンド自体が実行されない．
- **対処**: `.claude/settings.json` の `permissions.allow` に `Bash(gh pr merge:*)` があるか確認する．無ければ**ユーザーが追加**し，セッションを再起動する（permissions の変更は再起動後に反映される．現状は Claude 自身が `settings.json` の permissions を編集することも分類器にブロックされるため，自分では追加できない）．
  - 追加の経路は 2 つある: `settings.json` を手で編集する，または `/permissions` ダイアログから allow ルールを追加する．
  - auto mode では `Bash(gh *)` のような広い allow ルールは分類器に回されるため効かない．`Bash(gh pr merge:*)` のように**操作を特定した狭いルール**にする必要がある．
  - ※ `~/.claude/settings.json`（ユーザー設定）に `autoMode.classifyAllShell: true` が設定されている場合は，狭い allow ルールも含めすべてのシェルコマンドが分類器に回るため，この対処自体が効かない．allow ルールを追加しても通らないときは，まず該当設定の有無を確認する．
- **やってはいけないこと**: 別コマンドでの迂回（`main` への直接 push 等）や，設定を緩めての強行．ブロックされた事実と対処法をそのままユーザーに伝えて停止する．

### 間違えて main にコミットしてしまった場合

**まだプッシュしていない場合**

コミットを取り消し，変更内容を保持したまま新しいブランチへ移動する．

```bash
git reset --soft HEAD^
git checkout -b feature/new-function
git commit -m "[add] ..."
```

**すでにプッシュしてしまった場合**

`main` への force push はチーム全員の履歴を壊す危険があるため，自分では対処しない．直ちにチームメンバーに報告し，全員で対応方針を決める．
