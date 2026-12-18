#!/usr/bin/env bash
# SessionStart hook: ローカルブランチが origin と同期しているかをチェックし,
# JSON で systemMessage (UI 表示) と additionalContext (モデルに注入) を出力する.
# 読み取り専用 (git fetch のみ). 失敗してもセッション開始は阻害しない.
#
# GUIDE_03「作業の直列化」と「基本方針」の「main は常に動作可能な状態を保つ」を補助する目的で,
# 古い main から作業を始めるミスをセッション開始時に可視化する.

# JSON 整形は Python に任せる (jq 非依存. 既存 hook も Python を利用).
# python3 / python / py の差は run_python.sh が吸収する (見つからなければ非ブロックで失敗).
emit() {
  local msg="$1"
  PYTHONIOENCODING=utf-8 bash "$(dirname "$0")/run_python.sh" - "$msg" <<'PY'
import json, sys
msg = sys.argv[1]
print(json.dumps({
    "systemMessage": msg,
    "hookSpecificOutput": {
        "hookEventName": "SessionStart",
        "additionalContext": msg,
    },
}, ensure_ascii=False))
PY
}

# git リポジトリ外なら静かに終了
git rev-parse --is-inside-work-tree >/dev/null 2>&1 || exit 0

# origin が未設定なら静かにスキップ (個人 clone・ローカル実験用途)
git remote get-url origin >/dev/null 2>&1 || exit 0

# fetch を打ち切るコマンドを選ぶ. timeout は GNU coreutils のコマンドで macOS 標準には無いため,
# timeout → gtimeout (Homebrew の coreutils) の順に, 実際に `<cmd> 1 true` が成功するものを使う
# (名前だけで選ぶと Windows の timeout.exe 等, 書式の違う同名コマンドを拾って fetch が毎回失敗する).
# どちらも使えなければ打ち切りなしで fetch する (settings.json の SessionStart の timeout が上限になる).
pick_timeout() {
  local cmd
  for cmd in timeout gtimeout; do
    if command -v "$cmd" >/dev/null 2>&1 && "$cmd" 1 true >/dev/null 2>&1 </dev/null; then
      echo "$cmd"
      return 0
    fi
  done
  return 1
}

# fetch (5 秒で打ち切り). 失敗 = オフライン等. 警告だけ出して継続.
# 打ち切りコマンドがあれば位置パラメータで前置する (bash 3.2 でも使えるよう配列は使わない).
fetch_origin() {
  set -- git fetch --quiet origin
  [ -n "$TIMEOUT_CMD" ] && set -- "$TIMEOUT_CMD" 5 "$@"
  "$@" 2>/dev/null
}
TIMEOUT_CMD=$(pick_timeout)
if ! fetch_origin; then
  emit "[sync-check] origin への fetch に失敗 — オフラインの可能性"
  exit 0
fi

BRANCH=$(git branch --show-current)
# detached HEAD は判定できないので静かに終了
[ -z "$BRANCH" ] && exit 0

LOCAL=$(git rev-parse HEAD 2>/dev/null) || exit 0
# --verify --quiet: 解決できないとき何も出さない（付けないと "@{u}" がそのまま出力され，
# upstream が削除済みのブランチを「分岐」と誤表示する）
REMOTE=$(git rev-parse --verify --quiet "@{u}" 2>/dev/null)
if [ -z "$REMOTE" ]; then
  if [ -n "$(git config --get "branch.$BRANCH.merge" 2>/dev/null)" ]; then
    # upstream の設定はあるのに解決できない = origin 側のブランチが削除済み（PR マージ後の prune 等）
    emit "[sync-check] ⚠ $BRANCH の upstream は origin で削除済み — main に戻って pull 推奨"
  else
    emit "[sync-check] $BRANCH は upstream 未設定"
  fi
  exit 0
fi
BASE=$(git merge-base HEAD "@{u}")

DIRTY=""
[ -n "$(git status --porcelain)" ] && DIRTY=" / 未コミット変更あり"

if [ "$LOCAL" = "$REMOTE" ]; then
  emit "[sync-check] ✓ $BRANCH は origin と同期${DIRTY}"
elif [ "$LOCAL" = "$BASE" ]; then
  AHEAD=$(git rev-list --count "HEAD..@{u}")
  emit "[sync-check] ⚠ $BRANCH は origin より ${AHEAD} コミット遅れ — \`git pull\` 推奨${DIRTY}"
elif [ "$REMOTE" = "$BASE" ]; then
  AHEAD=$(git rev-list --count "@{u}..HEAD")
  emit "[sync-check] ℹ $BRANCH は origin より ${AHEAD} コミット先行${DIRTY}"
else
  AHEAD=$(git rev-list --count "@{u}..HEAD")
  BEHIND=$(git rev-list --count "HEAD..@{u}")
  emit "[sync-check] ⚠ $BRANCH は origin と分岐 (先行 ${AHEAD} / 遅れ ${BEHIND}) — rebase/merge が必要${DIRTY}"
fi
