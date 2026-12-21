"""進捗記録の廃止と，作業記録の振り分け（GUIDE_02「作業記録の残し方」）のテスト.

対象は手順書（skill・ルール・ガイド・CLAUDE.md）の文章であり，実行されるコードではない．
ここでは「後から編集されても落としてはいけない要点」だけを固定する．

    1. 廃止したファイル（`.claude/rules/progress-log.md`・`docs/PROGRESS.md`）がテンプレートに無い
    2. CLAUDE.md に「開発進捗」節が無く，直近の流れの見方（git log・gh pr list --state merged）を案内している
    3. テンプレート内に，廃止した進捗記録を前提とする記述が残っていない
       （移行手順・廃止理由など，廃止・削除を述べる行での言及は許容する）
    4. commit-context の項目名が /implement（書き出す側）と /commit（読む側）で一致する
    5. GUIDE_02「作業記録の残し方」に振り分け表（正本）がある
    6. 記録メモの行き先: PR 本文テンプレート（push-merge.md）とコミットのみの本文書式（reference.md）
    7. マージコミットのメッセージ設定（merge_commit_title=PR_TITLE・merge_commit_message=PR_BODY）
    8. /sync-template: docs/PROGRESS.md はマージ対象から外れ，移行で未完了事項・教訓を移すかと削除してよいかを
       確認してから git rm で消す（記録として残す仕組み RETIRED_KEEP_FILES・旧手順の更新停止の注記は無い）

本ファイルはテンプレート自身のメタテストであり，`/sync-template` の同期対象外
（`SKIP_FILES`）として派生プロジェクトには配布しない．
"""

from __future__ import annotations

import os
import re
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(TESTS_DIR))


def path(*parts: str) -> str:
    return os.path.join(REPO_ROOT, *parts)


PROGRESS_LOG_RULE = path(".claude", "rules", "progress-log.md")
PROGRESS_MD = path("docs", "PROGRESS.md")
CLAUDE_MD = path("CLAUDE.md")
GUIDE_02 = path("docs", "01_GUIDE", "GUIDE_02_エージェント運用ルール.md")
IMPLEMENT_SKILL = path(".claude", "skills", "implement", "SKILL.md")
COMMIT_SKILL = path(".claude", "skills", "commit", "SKILL.md")
COMMIT_REFERENCE = path(".claude", "skills", "commit", "reference.md")
COMMIT_PUSH_MERGE = path(".claude", "skills", "commit", "push-merge.md")
SETUP_REFERENCE = path(".claude", "skills", "setup", "reference.md")
SYNC_SKILL = path(".claude", "skills", "sync-template", "SKILL.md")
SYNC_REFERENCE = path(".claude", "skills", "sync-template", "reference.md")

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
FENCE_RE = re.compile(r"^\s*(`{3,})")

# 走査対象（テンプレートとして配布・参照される文章）
SCAN_DIRS = (".claude", "docs", ".github")
SCAN_ROOT_FILES = ("CLAUDE.md", "README.md")
SCAN_EXTS = (".md", ".json", ".yml", ".yaml", ".sh", ".py")
SCAN_EXCLUDE_DIRS = {
    os.path.normcase(path(".claude", "tests")),  # 本テスト群（廃止したパスを名指しで検査する）
    os.path.normcase(path(".claude", "worktrees")),  # 別作業のワークツリー
}

# 廃止した進捗記録を指す語
RETIRED_PATTERNS = (
    re.compile(r"progress-log"),
    re.compile(r"PROGRESS\.md"),
    re.compile(r"開発進捗"),
    re.compile(r"claude_md_updated|progress_md_updated"),  # 旧 commit-context のフラグ
)
# 意図的な言及（廃止理由・移行手順・残っていたら消す手順）と見なす語．行単位で判定する
INTENTIONAL_MARKERS = ("廃止", "削除")

COMMIT_CONTEXT_KEYS = {"docs_updated", "note", "motivation", "decisions", "pitfalls", "next"}
RECORD_MEMO_KEYS = {"motivation", "decisions", "pitfalls", "next"}


def read(file_path: str) -> str:
    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()


def section(text: str, title_part: str) -> str:
    """見出しに `title_part` を含む最初の節の本文（下位の見出しを含む）を返す．無ければ空文字列."""
    lines = text.splitlines()
    fence = None
    start = level = None
    for i, line in enumerate(lines):
        m = FENCE_RE.match(line)
        if m:
            if fence is None:
                fence = m.group(1)
            elif line.strip().startswith(fence):
                fence = None
            continue
        if fence is not None:
            continue
        h = HEADING_RE.match(line)
        if not h:
            continue
        if start is None:
            if title_part in h.group(2):
                start, level = i + 1, len(h.group(1))
        elif len(h.group(1)) <= level:
            return "\n".join(lines[start:i])
    return "" if start is None else "\n".join(lines[start:])


def headings(text: str) -> list[str]:
    result = []
    fence = None
    for line in text.splitlines():
        m = FENCE_RE.match(line)
        if m:
            if fence is None:
                fence = m.group(1)
            elif line.strip().startswith(fence):
                fence = None
            continue
        if fence is None:
            h = HEADING_RE.match(line)
            if h:
                result.append(h.group(2))
    return result


def scan_files() -> list[str]:
    files = [path(f) for f in SCAN_ROOT_FILES if os.path.exists(path(f))]
    for d in SCAN_DIRS:
        for root, dirs, names in os.walk(path(d)):
            dirs[:] = [
                x for x in dirs
                if x != "__pycache__" and os.path.normcase(os.path.join(root, x)) not in SCAN_EXCLUDE_DIRS
            ]
            files.extend(os.path.join(root, n) for n in names if n.endswith(SCAN_EXTS))
    return files


def bash_array(text: str, name: str) -> list[str] | None:
    m = re.search(rf"^{name}=\((.*?)\)", text, flags=re.MULTILINE | re.DOTALL)
    return None if m is None else re.findall(r'"([^"]*)"', m.group(1))


class TestRetiredFilesRemoved(unittest.TestCase):
    """1. 廃止したファイル."""

    def test_progress_log_rule_is_removed(self):
        self.assertFalse(os.path.exists(PROGRESS_LOG_RULE), ".claude/rules/progress-log.md が残っている")

    def test_progress_md_is_removed(self):
        self.assertFalse(os.path.exists(PROGRESS_MD), "docs/PROGRESS.md が残っている")


class TestClaudeMd(unittest.TestCase):
    """2. CLAUDE.md."""

    @classmethod
    def setUpClass(cls):
        cls.text = read(CLAUDE_MD)

    def test_no_progress_section(self):
        for h in headings(self.text):
            self.assertNotIn("進捗", h, f"CLAUDE.md に進捗の節が残っている: {h}")

    def test_git_section_points_to_git_log_and_merged_prs(self):
        git = section(self.text, "Git 運用")
        self.assertNotEqual("", git, "CLAUDE.md に「Git 運用」節が無い")
        self.assertIn("git log", git)
        self.assertIn("gh pr list --state merged", git)
        self.assertIn("作業記録の残し方", git)


class TestNoResidualProgressLogPremise(unittest.TestCase):
    """3. 廃止した進捗記録を前提とする記述が残っていない."""

    def test_no_residual_references(self):
        offenders = []
        for f in scan_files():
            try:
                text = read(f)
            except UnicodeDecodeError:
                continue
            for n, line in enumerate(text.splitlines(), 1):
                if not any(p.search(line) for p in RETIRED_PATTERNS):
                    continue
                if any(m in line for m in INTENTIONAL_MARKERS):
                    continue
                offenders.append(f"{os.path.relpath(f, REPO_ROOT)}:{n}: {line.strip()[:120]}")
        self.assertEqual([], offenders, "廃止した進捗記録を前提とする記述が残っている")

    def test_scan_actually_covers_template_files(self):
        """走査範囲が空にならないこと（パスの取り違えで常に緑になるのを防ぐ）."""
        files = {os.path.normcase(f) for f in scan_files()}
        for f in (CLAUDE_MD, GUIDE_02, IMPLEMENT_SKILL, COMMIT_SKILL, SYNC_REFERENCE):
            self.assertIn(os.path.normcase(f), files)

    def test_intentional_mentions_remain_in_migration_and_rationale(self):
        """意図的な言及（移行手順・廃止理由）は残っていること（誤って消していないか）."""
        migration = section(read(SYNC_REFERENCE), "進捗記録の廃止に伴う移行")
        self.assertNotEqual("", migration, "sync-template/reference.md に「進捗記録の廃止に伴う移行」節が無い")
        for word in ("docs/PROGRESS.md", "開発進捗", "progress-log.md"):
            self.assertIn(word, migration)
        self.assertIn("進捗記録の廃止に伴う移行", read(SYNC_SKILL))
        records = section(read(GUIDE_02), "作業記録の残し方")
        self.assertRegex(records, r"廃止")


class TestCommitContextKeys(unittest.TestCase):
    """4. commit-context の項目名が /implement と /commit で一致する."""

    @classmethod
    def setUpClass(cls):
        text = read(IMPLEMENT_SKILL)
        m = re.search(r"^# commit-context\n(.*?)^```", text, flags=re.MULTILINE | re.DOTALL)
        cls.block = "" if m is None else m.group(1)
        cls.implement_keys = set(re.findall(r"^-\s+([a-z_]+):", cls.block, flags=re.MULTILINE))
        commit_text = read(COMMIT_SKILL)
        lines = [l for l in commit_text.splitlines() if "commit-context.md" in l]
        cls.commit_keys = set()
        for l in lines:
            cls.commit_keys |= set(re.findall(r"`([a-z_]+)`", l))

    def test_implement_writes_expected_keys(self):
        self.assertNotEqual("", self.block, "implement/SKILL.md に commit-context の書式ブロックが無い")
        self.assertEqual(COMMIT_CONTEXT_KEYS, self.implement_keys)

    def test_commit_reads_record_memo_keys(self):
        self.assertTrue(RECORD_MEMO_KEYS <= self.commit_keys,
                        f"commit/SKILL.md が読む項目に不足: {RECORD_MEMO_KEYS - self.commit_keys}")
        self.assertIn("docs_updated", self.commit_keys)

    def test_commit_reads_only_keys_that_implement_writes(self):
        self.assertTrue(self.commit_keys <= self.implement_keys,
                        f"implement が書かない項目を commit が読んでいる: {self.commit_keys - self.implement_keys}")

    def test_commit_reference_flags_match(self):
        line = next((l for l in read(COMMIT_REFERENCE).splitlines()
                     if "commit-context.md" in l and "フラグ" in l), "")
        self.assertNotEqual("", line, "commit/reference.md に commit-context のフラグの記述が無い")
        self.assertTrue(set(re.findall(r"`([a-z_]+)`", line)) <= self.implement_keys)

    def test_phase4_does_not_write_progress_to_claude_md(self):
        phase4 = section(read(IMPLEMENT_SKILL), "Phase 4")
        self.assertIn("作業記録の残し方", phase4)
        self.assertNotIn("PROGRESS.md", phase4)
        self.assertRegex(phase4, r"`CLAUDE\.md` に進捗を書かない")


class TestWorkRecordsTable(unittest.TestCase):
    """5. GUIDE_02「作業記録の残し方」の振り分け表."""

    @classmethod
    def setUpClass(cls):
        cls.body = section(read(GUIDE_02), "作業記録の残し方")
        cls.rows = {}
        for m in re.finditer(r"^\|\s*([^|]+?)\s*\|\s*([^|]+?)\s*\|\s*$", cls.body, flags=re.MULTILINE):
            cls.rows[m.group(1)] = m.group(2)

    def test_section_exists(self):
        self.assertNotEqual("", self.body, "GUIDE_02 に「作業記録の残し方」節が無い")

    def test_routing(self):
        def dest(key: str) -> str:
            for k, v in self.rows.items():
                if key in k:
                    return v
            self.fail(f"振り分け表に「{key}」の行が無い")

        self.assertIn("PR", dest("動機"))
        self.assertIn("本文", dest("動機"))
        self.assertRegex(dest("教訓"), r"ドキュメント")
        self.assertIn("Issue", dest("次にやること"))
        direct = dest("直近の流れ")
        self.assertIn("記録しない", direct)
        self.assertIn("git log", direct)
        self.assertIn("gh pr list --state merged", direct)

    def test_commit_only_goes_to_commit_message_body(self):
        self.assertRegex(self.body, r"コミットだけ.*コミットメッセージの本文")


class TestRecordMemoDestinations(unittest.TestCase):
    """6. 記録メモの行き先."""

    def test_pr_body_template(self):
        pr = section(read(COMMIT_PUSH_MERGE), "プルリクエスト (PR) の作成")
        self.assertNotEqual("", pr)
        for h in ("## 概要", "## 動機", "## 設計判断", "## 失敗パターン", "## 後段"):
            self.assertIn(h, pr, f"PR 本文テンプレートに「{h}」が無い")
        self.assertIn("Closes #", pr)
        self.assertIn("なし", pr)  # 無い節は推測で書かず「なし」

    def test_commit_only_body_format(self):
        step3 = section(read(COMMIT_REFERENCE), "ステップ 3")
        self.assertNotEqual("", step3)
        for label in ("動機:", "設計判断:", "失敗パターン:", "後段:"):
            self.assertIn(label, step3)

    def test_pr_body_picks_up_commit_only_labels(self):
        """コミットのみで書いた本文のラベルを，PR 作成時に拾う（ラベルの綴りが一致する）."""
        pr = section(read(COMMIT_PUSH_MERGE), "プルリクエスト (PR) の作成")
        for label in ("「動機:」", "「設計判断:」", "「失敗パターン:」", "「後段:」"):
            self.assertIn(label, pr)

    def test_commit_skill_passes_memo_to_ops_runner(self):
        step2 = section(read(COMMIT_SKILL), "ステップ 2")
        self.assertIn("記録メモ", step2)


class TestMergeCommitMessageSetting(unittest.TestCase):
    """7. マージコミットのメッセージ設定."""

    CMD = re.compile(
        r"gh api -X PATCH repos/\{owner\}/\{repo\}.*merge_commit_title=PR_TITLE.*merge_commit_message=PR_BODY"
    )

    def test_setup_reference_has_procedure(self):
        body = section(read(SETUP_REFERENCE), "マージコミットのメッセージ設定")
        self.assertNotEqual("", body, "setup/reference.md に「マージコミットのメッセージ設定」節が無い")
        self.assertRegex(body, self.CMD)
        self.assertRegex(body, r"merge_commit_title.*merge_commit_message")  # 検証手順

    def test_claude_md_gh_api_exception_covers_it(self):
        line = next((l for l in read(CLAUDE_MD).splitlines() if "例外" in l and "gh api" in l), "")
        self.assertIn("マージコミット", line)

    def test_guide02_points_to_setup(self):
        body = section(read(GUIDE_02), "作業記録の残し方")
        self.assertIn("merge_commit_message=PR_BODY", body)
        self.assertIn("/setup", body)


class TestSyncTemplateProgressMdMigration(unittest.TestCase):
    """8. /sync-template の docs/PROGRESS.md の扱い（確認してから削除する）."""

    @classmethod
    def setUpClass(cls):
        cls.text = read(SYNC_REFERENCE)
        cls.skill = read(SYNC_SKILL)
        cls.migration = section(cls.text, "進捗記録の廃止に伴う移行")
        cls.deletions = section(cls.text, "削除候補の抽出")

    def _progress_md_item(self) -> str:
        """移行手順の「1. **`docs/PROGRESS.md`**」の項目（次の番号付き項目の手前まで）."""
        m = re.search(r"^1\. \*\*`docs/PROGRESS\.md`\*\*(.*?)(?=^2\. )", self.migration, re.MULTILINE | re.DOTALL)
        self.assertIsNotNone(m, "移行手順に docs/PROGRESS.md の項目が無い")
        return m.group(1)

    def test_sections_exist(self):
        self.assertNotEqual("", self.migration, "「進捗記録の廃止に伴う移行」節が無い")
        self.assertNotEqual("", self.deletions, "「削除候補の抽出」節が無い")

    def test_progress_md_not_in_merge_files(self):
        merge = bash_array(self.text, "MERGE_FILES")
        self.assertIsNotNone(merge, "MERGE_FILES の定義が無い")
        self.assertNotIn("docs/PROGRESS.md", merge)

    def test_retired_keep_files_removed(self):
        """削除候補から除外する仕組み（RETIRED_KEEP_FILES）は廃止した."""
        self.assertIsNone(bash_array(self.text, "RETIRED_KEEP_FILES"), "RETIRED_KEEP_FILES の定義が残っている")
        self.assertNotIn("RETIRED_KEEP_FILES", self.text)
        self.assertNotIn("RETIRED_KEEP_FILES", self.skill)

    def test_deletion_loop_has_no_keep_exclusion(self):
        self.assertNotRegex(self.deletions, r"for k in ")
        self.assertRegex(self.deletions, r'\[ -f "\$f" \] && echo "\$f"')  # 実在フィルタは残る

    def test_migration_asks_then_git_rm(self):
        item = self._progress_md_item()
        self.assertIn("AskUserQuestion", item)
        self.assertRegex(item, r"Issue|/task-create")  # 未完了事項の移し先
        self.assertRegex(item, r"教訓")
        self.assertRegex(item, r"削除してよいか")
        self.assertRegex(item, r"削除する \(Recommended\)")  # 推奨は「削除する」
        self.assertIn("残す", item)
        self.assertIn("git rm docs/PROGRESS.md", item)

    def test_migration_triggers_when_progress_md_remains(self):
        """以前の手順で注記付きで残したプロジェクトでも，残っていれば移行の対象になる."""
        trigger = next((l for l in self.migration.splitlines() if "ステップ 5.4" in l), "")
        self.assertIn("D docs/PROGRESS.md", trigger)
        self.assertRegex(trigger, r"`docs/PROGRESS\.md` が残っている")
        step54 = section(self.skill, "5.4")
        self.assertRegex(step54, r"注記付きで残した.*確認")

    def test_old_freeze_note_template_removed(self):
        for t in (self.text, self.skill):
            self.assertNotIn("本ファイルは {今日の日付} に更新を止めた", t)
            self.assertNotRegex(t, r"消さずに.*残す")
        self.assertNotIn("更新を止めたことを冒頭に書いて残し", self.skill)

    def test_not_asked_twice_in_step_57(self):
        """移行で残すを選んだ場合は 5.7 で重ねて聞かない旨が書かれている."""
        self.assertRegex(self.deletions, r"docs/PROGRESS\.md")
        self.assertRegex(self.deletions, r"重ねて聞かない")

    def test_merge_commit_setting_only_on_first_sync(self):
        m = re.search(r"^4\. \*\*マージコミットのメッセージ設定\*\*.*$", self.migration, re.MULTILINE)
        self.assertIsNotNone(m, "移行手順にマージコミットのメッセージ設定が無い")
        self.assertRegex(m.group(0), r"初めて取り込む同期でだけ")

    def test_progress_log_rule_still_deletion_candidate(self):
        """progress-log.md は 5.7 の削除候補に出る."""
        m = re.search(r"^3\. \*\*`\.claude/rules/progress-log\.md`\*\*.*$", self.migration, re.MULTILINE)
        self.assertIsNotNone(m)
        self.assertIn("5.7", m.group(0))

    def test_skill_list_matches_reference(self):
        """SKILL.md 5.2 の一覧が reference.md の配列定義と一致する."""
        listed = re.search(r"^- 一覧: (.*)$", self.skill, re.MULTILINE)
        self.assertIsNotNone(listed)
        for name in ("MERGE_FILES", "SKIP_FILES", "TEAM_LAYER_FILES"):
            self.assertIn(f"`{name}`", listed.group(1))
            self.assertIsNotNone(re.search(rf"^{name}=\(", self.text, re.MULTILINE))


if __name__ == "__main__":
    unittest.main()
