# deps-update リファレンス (deps-update Reference)

`/deps-update`（`SKILL.md`）から参照される，`gh` コマンド・GraphQL クエリ・分類規則・ローカル検証手順・台帳と PR コメントの書式．`{owner}/{repo}` は `gh` がカレントリポジトリから自動補完する．

## 不変条件 (Invariants)

`/deps-update` に関わる全エージェント（司令塔・ops-runner・deps-analyst）が厳守する．

1. **触るのは Dependabot が作った PR だけ**: author が `app/dependabot` の open PR のみを対象にする．人間や他のボットの PR には一切操作しない
2. **`main` への取り込みは `gh pr merge --merge` のみ**: ローカルで `main` に直接コミット・push しない．依存ファイル（マニフェスト・ロックファイル）を自分で書き換えて別 PR を作ることもしない（競合やビルド失敗の解消は `@dependabot rebase` / `@dependabot recreate` コメントで Dependabot にやり直させる）
3. **ゲートを満たした PR だけをマージする**（SKILL.md「フェーズ 2: 振り分け」の判定表）．**メジャー更新は自動マージしない**．検証（CI 緑またはローカル検証）無しにマージしない
4. **Dependabot PR を close しない**: 不要な PR の整理（supersede・`@dependabot ignore`）は Dependabot と人間に任せる．`@dependabot ignore ...` のコメントも自分では投稿しない（無視は人間の決定）
5. **作業ツリーを汚さない**: 開始時に作業ツリーがクリーンであることを確認し，ローカル検証で作ったブランチ・マージ状態は必ず破棄し，終了時に開始時のブランチへ戻す
6. **二重処理しない**: 台帳を読み，既に報告済みの項目は再分析せず，スキップ指定の項目は扱わない．**見送り中の項目**（「見送り中の判定」．GitHub 上の分析コメントと追跡 Issue だけで判定し，ローカル台帳は根拠にしない）は，着手条件を満たすまで再分析・再記録・判断待ちへの掲載をしない（件数だけ報告する．critical / high の alert が付いたものは 1 行で毎回報告する）．PR コメントも同じ PR に同じ趣旨で 2 度投稿しない
7. **ユーザーが起動した時だけ動く**: Claude が自発的に本スキルを呼んではならない（`/loop /deps-update` でのラップはユーザー起動とみなす）

## 実行手順 A: セットアップと収集 (Execution A: Setup & Collect)

司令塔（`/deps-update` のメインループ）から委譲された ops-runner が実行する．振り分けの判断はせず，結果を構造化して返す．

1. **前提の確認**: 「前提の確認」のコマンド一式を実行する．作業ツリーが汚れている・`gh` 未認証・リモートが GitHub でない場合は停止して報告する（stash もしない）．開始時のブランチ名を控える
2. **検証スイートの特定**: `docs/02_ENV/ENV_04_開発コマンド.md` があればそれを唯一の参照先とする．無ければ構成ファイル（`package.json`，`pubspec.yaml`，`Cargo.toml`，`go.mod`，`pyproject.toml` 等）から依存インストール・テスト・（あれば）ビルド／型チェック／リンタのコマンドを特定する．推測で試さず，特定できなければ「ローカル検証不可」として返す
3. **台帳の読み込み**: `.claude/deps-update-merged.md`・`.claude/deps-update-report.md`・`.claude/deps-update-skip.md`（無ければ空扱い．`.gitignore` で追跡除外されていなければ追記する）．台帳は再分析の重複防止とスキップ指定にだけ使い，見送り中の判定には使わない
4. **収集**: 「PR の収集」「alert の収集」に従い取得する
5. **見送り中の判定**: 「見送り中の判定」に従い，見送り中の PR（と PR が付かない alert）を見つけて着手条件を確認し，「見送り継続（条件未達）」「見送り継続（条件未確認）」「着手条件を満たした」「security 例外」のいずれかに分類する
6. **分類**: 見送り中でない各 PR を「更新規模の分類」に従い，規模（`patch` / `minor` / `major` / `unknown`）・依存スコープ（本番 / 開発）・種別（security / version）・`mergeable` / `mergeStateStatus`・CI 状況で整理する
7. **返すもの**: 前提状態（Dependabot 設定・CI の有無・検証スイート・開始ブランチ）・分類付き PR 一覧（見送り中のものを除く）・alert 一覧（紐づく PR・エラー含む．見送り中と判定した PR が付かない alert は除く）・見送り中の一覧（「見送り中の判定」の「返すもの」）・台帳の既出項目・skip 該当項目

## 実行手順 B: 検証とマージ (Execution B: Verify & Merge)

司令塔がマージ候補と判定した PR を，指定された順に 1 件ずつ処理する ops-runner の手順．

1. **rebase 依頼のみ指定の PR**: `@dependabot rebase` をコメントして次へ進む（マージしない）
2. **状態の取り直し**: マージのたびに Dependabot が残りの PR を自動 rebase するため，各 PR の処理前に `mergeable`・CI 状況を取り直す．`CONFLICTING` / `BEHIND` になっていれば rebase 依頼に切り替える
3. **検証**: CI があれば「CI の完了待ち」，無ければ「ローカル検証」を実行し，到達 Tier（A / B / C．「ローカル検証」の「検証結果の解釈」に従う）を判定する
4. **到達 Tier が司令塔の指定したマージ条件を満たす場合**: 「マージ」の手順どおり `gh pr merge <番号> --merge --delete-branch` でマージし，`deps-update-merged.md` へ「台帳の書式」で追記し，ローカル `main` を pull する
5. **満たさない場合（赤・Tier 不足・検証不能）**: マージせず，到達 Tier と失敗したコマンド／チェックの要約を添えて「分析行き」として結果に含める．マージ条件が渡されていない PR はマージせず確認事項として返す
6. **後片付け**: 全件終了後，ローカル検証で作ったブランチ・マージ状態を破棄して開始時のブランチへ戻り，`git status --short` が空であることを確認して結果（マージ済み・rebase 依頼済み・分析行き）を返す

## 前提の確認 (Prerequisites)

```bash
gh auth status
gh repo view --json nameWithOwner -q .nameWithOwner
git status --short                                          # 空であること
git branch --show-current                                   # 開始時のブランチを控える
gh api repos/{owner}/{repo}/vulnerability-alerts            # 204 なら Dependabot alerts 有効（404 なら無効）
gh api repos/{owner}/{repo}/automated-security-fixes        # {"enabled":true,...} なら security updates 有効
test -f .github/dependabot.yml                             # 終了コード 0 なら dependabot.yml あり，1 なら なし
ls .github/workflows/*.yml 2>/dev/null                      # CI の有無
```

※ 本書のコマンドは ops-runner の `tools` に挙げたコマンド（`git`・`gh`・`ls`・`test` 等）だけで書く．パイプ先の `grep`・`echo` や `$(...)` による変数への代入は使わず，値の取り出しは `gh` の `--jq`・`-q` で行い，取り出した値（ブランチ名等）は控えておいて次のコマンドに書き込む．Claude Code は `&&`・`|` 等でつないだコマンドを部分ごとに許可を判定し，1 つでも許可されていない部分があると確認を求めるため（[Configure permissions「Compound commands」](https://code.claude.com/docs/en/permissions#compound-commands)），無人の処理が止まりうる．

## PR の収集 (Collect PRs)

```bash
gh pr list --author app/dependabot --state open --limit 100 \
  --json number,title,body,url,headRefName,baseRefName,labels,mergeable,mergeStateStatus,statusCheckRollup,createdAt,isDraft
```

- 個別の詳細: `gh pr view <番号> --json number,title,body,mergeable,mergeStateStatus,statusCheckRollup,files,commits`
- チェック状況: `gh pr checks <番号>`（CI が無いリポジトリでは何も返らない）
- 変更ファイル: `gh pr diff <番号> --name-only`（マニフェストとロックファイルだけのはず．それ以外が含まれていたら報告に回す）
- 本スキルが既にコメント済みか: `gh pr view <番号> --json comments -q '[.comments[].body | select(contains("<!-- deps-update -->"))] | length'`（1 以上ならコメント済み）

## alert の収集 (Collect Alerts)

GraphQL で「紐づく PR」と「PR を作れなかった理由」まで一度に取る（REST の `/dependabot/alerts` には PR との紐づけが無い）．

```bash
gh api graphql -F owner='{owner}' -F repo='{repo}' -f query='
query($owner: String!, $repo: String!) {
  repository(owner: $owner, name: $repo) {
    vulnerabilityAlerts(states: OPEN, first: 100) {
      nodes {
        number
        vulnerableManifestPath
        vulnerableRequirements
        securityVulnerability {
          package { name ecosystem }
          severity
          vulnerableVersionRange
          firstPatchedVersion { identifier }
        }
        securityAdvisory { ghsaId summary permalink }
        dependabotUpdate {
          pullRequest { number url }
          error { title body errorType }
        }
      }
    }
  }
}'
```

- `-F` に渡した `{owner}`・`{repo}` は，`gh` がカレントリポジトリの値で埋める（`gh api --help`）．`-f` では埋められないので `-F` で渡す
- `dependabotUpdate.pullRequest` があれば，その PR は **security update**
- `dependabotUpdate.error` があれば，Dependabot は修正 PR を作れなかった（推移的依存・対応外マニフェスト・上限超過等）．`errorType` と `body` を報告に転記する
- `firstPatchedVersion` が `null` なら修正版が無い
- フォールバック（GraphQL が使えない場合）: `gh api "repos/{owner}/{repo}/dependabot/alerts?state=open&per_page=100"`．PR との紐づけは PR 本文の GHSA リンク（`securityAdvisory.ghsaId`）で照合する

## 見送り中の判定 (Detecting Deferred Updates)

一度「見送り」と判断した更新を，着手条件を満たすまで判断待ちに出さないための判定．**GitHub 上の情報（PR の分析コメントと open の Issue）だけで判定する**．ローカル台帳（`deps-update-report.md` 等）は別環境・別メンバーでは見えないので根拠にしない．判定の結果，見送り中の項目には PR コメントの投稿・台帳への記録をしない．

### 見送り中とみなす条件 (Deferred Criteria)

対象 PR ごとに次の 2 つを調べ，**どちらか一方でも当てはまれば見送り中**とする．

1. **分析コメントの推奨が見送り**: `<!-- deps-update -->` マーカー付きのコメントのうち最新のものに，`- **推奨**:` の行があり「見送り」を含む

   ```bash
   gh pr view <番号> --json comments \
     -q '[.comments[] | select(.body | contains("<!-- deps-update -->"))] | last | (.url + "\n" + .body)'
   ```

2. **追跡 Issue がある**: open の Issue のうち，タイトルか本文が PR 番号に言及している（`#<番号>` または `/pull/<番号>` の直後が数字でない），またはバッククォートで囲んだパッケージ名（例: `` `typescript` ``）と「見送り」の両方を含むもの

   ```bash
   # PR 番号での照合（例: #89）
   gh issue list --state open --limit 200 --json number,title,body \
     -q '.[] | select((.title + "\n" + (.body // "")) | test("#89([^0-9]|$)|/pull/89([^0-9]|$)")) | .number'
   # パッケージ名での照合（例: typescript．Dependabot が新しい版で PR を作り直した場合もここで拾える）
   gh issue list --state open --limit 200 --json number,title,body \
     -q '.[] | select((.title + "\n" + (.body // "")) | (contains("`typescript`") and contains("見送り"))) | .number'
   ```

   - パッケージ名は**前後をバッククォートで囲んだ形**（`` `<pkg>` ``）で照合する．囲まずに `contains("typescript")` とすると `@typescript-eslint/parser` や `typescript-eslint` にも当たり，別の更新が誤って見送り中になる．スコープ付きパッケージもそのまま囲む（例: `` contains("`@typescript-eslint/parser`") ``）．正規表現（`test`）は使わない（パッケージ名の `.`・`/` 等のエスケープが要らないようにするため）

- PR が付かない alert も，パッケージ名での照合で追跡 Issue が見つかれば見送り中として同じように扱う
- 照合に複数の Issue が当たった場合は，PR 番号で当たったものを優先し，すべての番号を返す
- 判定に使うコマンドが失敗した（権限・ネットワーク等）PR は見送り中とせず，通常どおり分類して失敗を返す

### 着手条件の確認 (Checking Start Conditions)

着手条件は，追跡 Issue の本文に `- **着手条件**:` の行があればそれを使い（人間の判断がより新しいため優先），無ければ分析コメントの `- **着手条件**:` の行を使う．書式は「PR コメントの書式」の「着手条件の書式」．条件が複数行あるときは全部を確認する．

| 種類 | 確認コマンド | 満たす | 満たさない |
| --- | --- | --- | --- |
| `release: npm <pkg> >= <版>` | `LATEST=$(npm view <pkg> version)` で最新版を取り，`npx --yes semver -r ">=<版>" "$LATEST"` | 終了コード 0 | 終了コード 1 |
| `release: github <owner>/<repo> <tag>` | `gh release view <tag> --repo <owner>/<repo> --json tagName` | 成功する | `release not found` |
| `peer: npm <pkg>@latest <dep> <版>` | `RANGE=$(npm view <pkg>@latest peerDependencies.<dep>)` で範囲を取り，`npx --yes semver -r "$RANGE" <版>` | 終了コード 0 | 終了コード 1 |
| `issue: <owner>/<repo>#<n> closed` | `gh issue view <n> --repo <owner>/<repo> --json state -q .state` | `CLOSED` | `OPEN` |
| `pr: <owner>/<repo>#<n> merged` | `gh pr view <n> --repo <owner>/<repo> --json state -q .state` | `MERGED` | `OPEN` / `CLOSED` |
| `other: <自由記述>` | 確認しない | - | - |

- 結果の決め方: 全条件が「満たす」→ **着手条件を満たした**．1 つでも「満たさない」→ **見送り継続（条件未達）**．それ以外（着手条件の行が無い・書式に合わない・`other`・コマンドの失敗や `npm` / `npx` が無い・上記以外の出力・`peerDependencies` に `<dep>` が無い）→ **見送り継続（条件未確認）**．判断に迷う場合は条件未確認に倒す（推測で「満たした」としない）
- `release:` / `peer:` では，`npm view` が失敗した（終了コードが 0 でない）場合や，取り出した `LATEST` / `RANGE` が空の場合は **semver に渡さず条件未確認**とする．`<dep>` が無いと `npm view ... peerDependencies.<dep>` は空を出力して終了コード 0 になるが，空の範囲を semver に渡すと `*` 扱いで終了コード 0（「満たす」と誤判定）になる．また semver は不正な版でも終了コード 1 を返すため，空の版を渡すと「満たさない」と誤分類される
  - 例: `npm view @typescript-eslint/parser@latest peerDependencies.typescript` → `>=4.8.4 <6.1.0`（`7.0.2` は含まれないので終了コード 1 → 条件未達）
- `<pkg>` の `@latest` は書式どおりに使う（自分で別の版に置き換えない）

### security 由来の例外 (Security Exception)

見送り中の項目のうち，「alert の収集」で得た alert が付いていて（PR は `dependabotUpdate.pullRequest.number` が一致する alert，PR が付かない alert はその alert 自身），その深刻度（`securityVulnerability.severity`）が `CRITICAL` / `HIGH` のものは飛ばさない．

- 着手条件を満たした → **着手条件を満たした**（security 由来として印を付ける）
- それ以外 → **security 例外**（見送り継続の件数には含めず，別に 1 件 1 行で毎回報告される．再分析・PR コメントの再投稿はしない）
- `MODERATE` / `LOW` は通常の見送り中と同じに扱う

### 返すもの (Output)

見送り中の項目ごとに，次を 1 行で返す．

- 分類（見送り継続（条件未達）／見送り継続（条件未確認）／着手条件を満たした／security 例外）．security 例外は見送り継続とは別の分類として返す（見送り継続の件数に含めない）
- PR 番号（alert のみの場合は alert 番号）・パッケージと版
- 追跡 Issue の番号（無ければ「なし」）・分析コメントの URL（無ければ「なし」）
- 見送り理由の要約（分析コメントの `- **推奨**:` の行，無ければ追跡 Issue のタイトル）
- 着手条件と各条件の確認結果（実行したコマンドと出力の要点）
- security 由来の場合は alert 番号・深刻度

## 更新規模の分類 (Classifying the Bump)

### 単独 PR (Single-package PR)

タイトル `Bump <pkg> from <A> to <B>`（`Update <pkg> requirement from ... to ...` の形もある）から版を取り，semver で比較する．

| 条件 | 規模 |
| --- | --- |
| メジャーが上がる（`1.x` → `2.x`） | `major` |
| メジャーが `0` でマイナーが上がる（`0.3.x` → `0.4.x`） | `major` 相当（破壊的変更を含みうる） |
| メジャー同じでマイナーが上がる | `minor` |
| パッチだけ上がる | `patch` |
| semver として解釈できない（日付版・ハッシュ・範囲指定等） | `unknown` |

- プレリリース（`-beta` 等）への更新は `unknown` として扱う
- `github-actions` の `v3` → `v4` のようなメジャータグ更新は `major`

### グループ PR (Grouped PR)

タイトル `Bump the <group> group (across N directories )?with N updates` の PR は，本文の `Updates \`<pkg>\` from <A> to <B>` 行（または本文の表）を全て取り，**最大の規模**で判定する．テンプレートの `dependabot.yml` では `minor-and-patch` グループがマイナー／パッチだけを含むので定義上 `minor` になるが，本文から実際に確認する．

### 依存スコープ (Dependency Scope)

マニフェストのセクションで判定する（`package.json` の `devDependencies`，`pubspec.yaml` の `dev_dependencies`，`pyproject.toml` の dev グループ／`[project.optional-dependencies]`，`Cargo.toml` の `[dev-dependencies]` 等）．`github-actions`・`docker` は CI／実行環境への影響として本番扱いにする．

## CI の完了待ち (Waiting for CI)

```bash
gh pr checks <番号> --watch --interval 30        # 全チェック完了まで待つ（Bash ツールの timeout を 10 分程度にする）
```

- 待ち切れなければ，CI が無い場合と同じく「ローカル検証」に切り替えるか，今回は見送って「CI 待ち」として報告する
- マージ直後は Dependabot が残りの PR を自動 rebase して CI が再実行される．次の PR に進む前にチェック状況を取り直す

## ローカル検証 (Local Verification)

CI が無い／CI 待ちに使う．**最新 `main` を取り込んだ状態**で検証し，終わったら必ず元に戻す．push は一切しない．

```bash
git fetch origin
gh pr checkout <番号>                               # PR のブランチをローカルに取得して切り替え
git branch --show-current                           # 出力を PR のブランチ名として控える
git merge --no-edit origin/main                     # 失敗（コンフリクト）なら: git merge --abort → この PR は見送り（@dependabot rebase）
# 依存インストール → 検証スイート（ENV_04_開発コマンド.md のコマンド）
# 例: npm ci / npm test / npm run build，flutter pub get / flutter test / flutter analyze，cargo test，go test ./...（1 つずつ実行する）
git checkout <開始時のブランチ>                     # 「前提の確認」で控えたブランチ名を書く
git branch -D <PR のブランチ>                       # 上で控えたブランチ名を書く
git status --short                                  # 空であることを確認
```

- 依存インストール後にロックファイル等が変わる（`git status` に差分が出る）場合は，`git checkout -- .` で破棄してからブランチを戻す
- 検証結果の解釈:
  - テスト＋（あれば）ビルド／型チェック／リンタが全緑 → **Tier A**
  - テストが無いがインストールとビルド／型チェックは通る → **Tier B**
  - インストール自体が失敗／検証コマンドが特定できない → **Tier C**
  - 赤 → 「CI 赤」と同じ扱いで報告（失敗したコマンドと要約を添える）

## マージ (Merge)

```bash
gh pr merge <番号> --merge --delete-branch          # Git 規約どおりマージコミット
git checkout main && git pull origin main            # ローカル main を追従（開始時のブランチが main でない場合は戻す）
```

マージできなかった場合は，次の 2 つの失敗モードを区別して報告する（どちらの場合もマージを迂回しない）．

| 失敗モード | 兆候 | 対処・報告内容 |
| --- | --- | --- |
| リポジトリ側の制約 | `gh` が実行され，ブランチ保護・必須レビュー・必須チェック未完了・権限不足でエラーを返す | その PR を「マージ可と判定したが権限・保護設定で拒否された」として報告し，人間の対応（Approve・設定変更）を促す |
| auto mode 分類器によるブロック | コマンドが**実行される前に**遮断され，`gh` の出力が返らない | `.claude/settings.json` の `permissions.allow` に `Bash(gh pr merge:*)` があるか確認する．無ければユーザーが手で追加してセッションを再起動する必要がある旨を報告する（Claude 自身は permissions を編集できず，設定変更はセッション再起動後に反映される）．その PR は「マージ可と判定したが未実行」として報告する |

- `--delete-branch` が「既に削除済み」で失敗しても無視してよい（Dependabot 側の設定でブランチが自動削除されることがある）

## Dependabot へのコメント指示 (Dependabot Commands)

PR コメントで Dependabot を操作できる．本スキルが使ってよいのは次の 2 つだけ．

```bash
gh pr comment <番号> --body "@dependabot rebase"     # base に追従させる（競合・BEHIND のとき）
gh pr comment <番号> --body "@dependabot recreate"   # PR を作り直させる（一時的なビルド失敗・壊れたブランチのとき）
```

- `@dependabot ignore this major version` / `@dependabot ignore this dependency` / `@dependabot close` は**人間が判断して投稿する**（本スキルは推奨として提示するだけ）

## メジャー更新の影響分析 (Analyzing a Major Bump)

報告に回す PR（`major`・`0.x` マイナー・`unknown`）は，人間が「そのままマージ」「`/implement` で追従」「見送り」を選べるだけの材料を揃える．

1. **変更内容**: PR 本文の Release notes / Changelog / Commits 節から **Breaking changes** を抜き出す．本文に無ければ `gh api repos/<upstream-owner>/<upstream-repo>/releases` や CHANGELOG を参照する（取れなければ「リリースノート未確認」と明記する）
2. **利用箇所**: コードベース内で当該パッケージを import／呼び出している箇所を Grep で列挙し，破壊的変更に該当する API を使っているか確認する
3. **影響範囲と推奨**:
   - 該当 API を使っていない／開発依存のみ → 「そのままマージ可（検証 Tier と根拠を添える）」
   - 該当 API を使っている → 「`/implement` で追従が必要（修正箇所の一覧）」
   - 互換性が取れない・移行コストが見合わない → 「見送り（`@dependabot ignore this major version` を人間が投稿）」．**見送りにするときは，何が満たされたら着手できるかを「着手条件の書式」で必ず書く**（例: 上流の対応版のリリース，依存先の peer 範囲が新しい版を含む，上流 Issue の close）．次回以降の `/deps-update` はこの条件を確認して，満たすまで判断待ちに出さない
4. `github-actions` のメジャー更新は workflow の入力・出力の変更点を確認する（CI が通っていれば「マージ可」でよい）

## PR コメントの書式 (PR Comment Format)

報告に回した PR には，通常モードで次の書式のコメントを 1 回だけ投稿する（先頭の HTML コメントは二重投稿防止のマーカー．削除しない）．

```markdown
<!-- deps-update -->
## /deps-update による分析

- **判定**: 自動マージ対象外（{メジャー更新 / 0.x マイナー更新 / CI 赤 / 検証不能}）
- **更新**: `{pkg}` {A} → {B}（{本番依存 / 開発依存}，{security / version}）
- **検証**: {CI 緑 / ローカル検証緑 / ビルドのみ / 未検証}
- **破壊的変更**: {抜き出した要点，無ければ「記載なし」}
- **影響箇所**: {ファイル:行 の一覧，無ければ「該当 API の利用なし」}
- **推奨**: {そのままマージ可 / `/implement` で追従後にマージ / 見送り（`@dependabot ignore this major version`）}
- **着手条件**: {推奨が見送りのときだけ．「着手条件の書式」で 1 行 1 条件}
```

- 見送り中の PR（「見送り中の判定」）には，着手条件を満たした場合も含めて再投稿しない

### 着手条件の書式 (Start Condition Format)

推奨が「見送り」のときは，`- **着手条件**:` の行を条件ごとに 1 行書く（複数行はすべて満たしたときに着手できる，の意味）．次回以降の収集（軽量モデルの ops-runner）が機械的に確認できるよう，次のいずれかの形で書く．確認の方法は「見送り中の判定」の「着手条件の確認」．

| 書式 | 意味 |
| --- | --- |
| `release: npm <pkg> >= <版>` | npm の `<pkg>` の最新版が `<版>` 以上になった |
| `release: github <owner>/<repo> <tag>` | 上流リポジトリに `<tag>` のリリースが出た |
| `peer: npm <pkg>@latest <dep> <版>` | `<pkg>` の最新版の `peerDependencies` の `<dep>` の範囲が `<版>` を含む |
| `issue: <owner>/<repo>#<n> closed` | 上流の Issue が close された |
| `pr: <owner>/<repo>#<n> merged` | 上流の PR がマージされた |
| `other: <自由記述>` | 上記で書けない条件（機械的に確認できないので，次回以降は「条件未確認」として飛ばされる．できるだけ上記の形に言い換える） |

例（typescript 5.9.3 → 7.0.2 を，typescript-eslint が TS 7 に対応するまで見送る）:

```markdown
- **着手条件**: peer: npm @typescript-eslint/parser@latest typescript 7.0.2
```

人間が見送りを決めて追跡用の Issue を作るときは，Issue 本文に PR 番号（`#<番号>`）・バッククォートで囲んだパッケージ名（例: `` `typescript` ``．「見送り中の判定」はこの形で照合する）・「見送り」の語と，この書式の `- **着手条件**:` 行を書く（Issue の着手条件は PR コメントのものより優先される）．report モードで分析した PR には分析コメントが投稿されないため，追跡 Issue を作るまで毎回判断待ちに出る．

## 台帳の書式 (Ledger Formats)

いずれも `.claude/` 直下のローカル運用状態（`.gitignore` 対象）．1 行 1 エントリ．別環境・別メンバーとは共有されないため，再分析の重複防止（`deps-update-report.md`）とスキップ指定（`deps-update-skip.md`）にだけ使い，見送り中の判定には使わない（「見送り中の判定」）．見送り中の項目は再記録しない．

- `.claude/deps-update-merged.md`:
  - `- [merged] #<番号> | <pkg> <A>→<B>（グループは件数） | <security / version> | <patch / minor> | <検証: CI / ローカル / ビルドのみ> | <推奨する動作確認（無ければ -）> | <日付>`
- `.claude/deps-update-report.md`:
  - `- [major] #<番号> | <pkg> <A>→<B> | <本番 / 開発> | <破壊的変更の要点> | <影響箇所> | <推奨> | <日付>`
  - `- [ci-fail] #<番号> | <pkg> <A>→<B> | <失敗したチェック／コマンドと要約> | <推奨> | <日付>`
  - `- [alert] <pkg>（<ecosystem>） | <重大度> | <GHSA> | <修正版 or 修正版なし> | <PR を作れなかった理由> | <推奨対応> | <日付>`
  - `- [other] #<番号> | <内容（依存以外のファイル変更・unknown 規模 等）> | <推奨> | <日付>`
- `.claude/deps-update-skip.md`（ユーザーが編集する）:
  - `- #<番号> または <pkg> | <理由> | <日付>`
