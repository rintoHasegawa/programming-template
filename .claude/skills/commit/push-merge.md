# push・PR・マージの手順とトラブルシューティング (Push, Merge & Troubleshooting)

`/commit` の実行フェーズ（ops-runner が担当）のうち，`push`／`merge` の指定があるとき，および問題が起きたときに参照する手順．コミットまでの手順は `.claude/skills/commit/reference.md`「コミット実行手順」にある．
ブランチ命名・コミットメッセージ等の規約は `.claude/rules/git-conventions.md` に従う．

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
gh pr create --title "[add] 新機能を実装" --body "{PR 本文}"
```

- `--title` はコミットメッセージと同じ書式（`[タグ] 内容`）とする．
- `--body` は次のテンプレートで書く．PR 本文はマージコミットのメッセージにも入り，git 履歴に残る（リポジトリ設定 `merge_commit_message=PR_BODY`．`.claude/skills/setup/reference.md`「マージコミットのメッセージ設定」）．記録先の振り分けは GUIDE_02「作業記録の残し方」．

  ```markdown
  ## 概要

  {何をなぜ変更したか．司令塔から渡された意図サマリ（無ければコミットメッセージの 1 行目）}

  ## 動機

  {記録メモの動機}

  ## 設計判断

  {記録メモの設計判断（採らなかった案とその理由を含む）}

  ## 失敗パターン

  {記録メモの失敗パターン}

  ## 後段（次にやること）

  {記録メモの後段．Issue にする場合は `/task-create` で起票する}

  Closes #{Issue 番号}

  {PR 帰属行}
  ```

  - 動機・設計判断・失敗パターン・後段には，司令塔から渡された記録メモと，作業ブランチの先行するコミットのメッセージ本文にある記録（`git log origin/main..HEAD --format=%B` の「動機:」「設計判断:」「失敗パターン:」「後段:」の行．コミットのみの `/commit` で書かれたもの．「コミット実行手順」ステップ 3）を合わせて転記する（言い換えたり補ったりしない）．どちらにも無い節は「なし」と書く（自分で推測して書かない）
- 司令塔から Issue 番号が渡された場合は，`--body` に `Closes #<番号>` を入れる（マージ時に Issue が自動クローズされる）．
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

解消後は衝突の種類によらず，必ずテスト（`/implement` の Tester）を行い，人間の確認が要る変更（`/implement` の「人間の確認ゲート」の基準）であれば作者による Phase 1 動作確認も行う．人間の判断は「どの意図が正しいか」を，テストは「実際に動くか」を担保するものであり，どちらか一方を省略してはならない．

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
