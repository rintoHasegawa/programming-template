"""実装パイプラインの効率化と，並行作業のルールのテスト.

対象は手順書（skill・エージェント定義・ルール・ガイド）の文章であり，実行されるコードではない．
ここでは「後から編集されても落としてはいけない要点」だけを固定する．

    1. tester の並列化（/implement Phase 2）: 既定は 1 体，条件つきで 2〜3 体，最後に全体を 1 回実行する
    2. リファクタリング（Phase 3）の既定スキップ: 明示指示・追加行数・coder の申告で決める
    3. 軽い経路（Phase 1）: 小さく明確な変更はメインが直接実装し，以降のフェーズは省略しない
    4. 調べた結果の引き継ぎと，テスト出力の絞り込み
    5. オーケストレーターが読む知識を絞る（GUIDE_02 を事前に読ませない）
    6. ワークツリー: 別の作業が進行中の作業ディレクトリでは変更しない
    7. /commit の手順書の分割: コミットだけのときは push・マージの手順を読ませない
    8. 複数ブランチのまとめての取り込み（/commit．Issue #107）: 適用順に依存するブランチは直列，独立なら並行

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


IMPLEMENT_SKILL = path(".claude", "skills", "implement", "SKILL.md")
CODER = path(".claude", "agents", "coder.md")
TESTER = path(".claude", "agents", "tester.md")
REFACTORER = path(".claude", "agents", "refactorer.md")
GIT_CONVENTIONS = path(".claude", "rules", "git-conventions.md")
COMMIT_SKILL = path(".claude", "skills", "commit", "SKILL.md")
COMMIT_REFERENCE = path(".claude", "skills", "commit", "reference.md")
COMMIT_PUSH_MERGE = path(".claude", "skills", "commit", "push-merge.md")
CLAUDE_MD = path("CLAUDE.md")
GITIGNORE = path(".gitignore")
GUIDE_02 = path("docs", "01_GUIDE", "GUIDE_02_エージェント運用ルール.md")

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
FENCE_RE = re.compile(r"^(`{3,})")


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
            elif line.startswith(fence):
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


def bullets(text: str) -> list[str]:
    """トップレベルの箇条書き項目を返す."""
    return [m.group(1) for m in re.finditer(r"^-\s+(.*\S)\s*$", text, flags=re.MULTILINE)]


def code_blocks(text: str) -> list[str]:
    return re.findall(r"^```[^\n]*\n(.*?)^```", text, flags=re.MULTILINE | re.DOTALL)


class TestParallelTester(unittest.TestCase):
    """1. tester の並列化."""

    @classmethod
    def setUpClass(cls):
        cls.phase2 = section(read(IMPLEMENT_SKILL), "Phase 2:")

    def test_single_tester_is_default(self):
        self.assertRegex(self.phase2, r"1 体が既定")

    def test_parallel_requires_all_conditions(self):
        body = section(self.phase2, "並列化の判定")
        self.assertNotEqual("", body, "Phase 2 に「並列化の判定」の節が無い")
        self.assertRegex(body, r"すべて")
        self.assertGreaterEqual(len(bullets(body)), 4, "並列化の条件が 4 件未満")
        self.assertRegex(body, r"迷ったら 1 体|判断がつかない場合は 1 体")
        self.assertRegex(body, r"上限 3 体")

    def test_parallel_testers_start_together_with_scopes(self):
        body = section(self.phase2, "テストの委譲")
        self.assertRegex(body, r"1 つのメッセージ")
        self.assertIn("担当範囲", body)
        self.assertIn("作成・編集してよいテストファイル", body)

    def test_whole_suite_runs_once_after_parallel(self):
        body = section(self.phase2, "統合実行")
        self.assertNotEqual("", body, "Phase 2 に「統合実行」の節が無い")
        self.assertRegex(body, r"テスト全体を 1 回実行")
        self.assertRegex(body, r"省略しない")

    def test_tester_agent_knows_scoped_run(self):
        body = section(read(TESTER), "担当範囲つきで起動された場合")
        self.assertNotEqual("", body, "tester.md に担当範囲つきの節が無い")
        self.assertRegex(body, r"担当外のファイルには触れない")
        self.assertRegex(body, r"テスト全体は実行しない")

    def test_guide_keeps_other_agents_single(self):
        text = read(GUIDE_02)
        self.assertRegex(text, r"`coder`・`refactorer` は.*並列にしない")


class TestRefactorDecision(unittest.TestCase):
    """2. リファクタリング（Phase 3）の既定スキップ."""

    @classmethod
    def setUpClass(cls):
        cls.skill = read(IMPLEMENT_SKILL)
        cls.decision = section(cls.skill, "Phase 3 を実行するかの判定")

    def test_decision_section_exists_and_defaults_to_skip(self):
        self.assertNotEqual("", self.decision, "「Phase 3 を実行するかの判定」の節が無い")
        self.assertRegex(self.decision, r"既定では実行しない")
        for value in ("REFACTOR=yes", "REFACTOR=ask", "REFACTOR=no"):
            self.assertIn(value, self.decision)

    def test_ask_signals_are_size_and_coder_report(self):
        self.assertRegex(self.decision, r"800 行を超える")
        self.assertIn("リファクタリング候補", self.decision)

    def test_phase3_runs_only_when_yes(self):
        self.assertRegex(section(self.skill, "Phase 3:"), r"`REFACTOR=yes` の場合のみ実行")
        self.assertRegex(section(self.skill, "Phase 2:"), r"Phase 3 を飛ばして Phase 4")

    def test_coder_reports_refactor_candidates(self):
        coder = read(CODER)
        formats = "\n".join(code_blocks(section(coder, "出力フォーマット")))
        self.assertIn("### リファクタリング候補", formats)
        rule = section(coder, "リファクタリング候補の書き方")
        self.assertRegex(rule, r"今回の変更で生じた")
        self.assertRegex(rule, r"「なし」")

    def test_guide_and_skill_agree_on_threshold(self):
        self.assertRegex(read(GUIDE_02), r"800 行を超える")

    def test_added_line_counter_excludes_only_what_it_should(self):
        """行数を数えるコマンドの除外パターンが，`md` で終わるだけのファイル等を巻き込まないこと."""
        block = next((b for b in code_blocks(self.decision) if "EXCLUDE=" in b), None)
        self.assertIsNotNone(block, "追加行数を数えるコマンドが無い")
        m = re.search(r"^EXCLUDE='(.*)'$", block, flags=re.MULTILINE)
        self.assertIsNotNone(m, "EXCLUDE の定義が見つからない")
        pattern = m.group(1)
        # awk の -v は `\.` を任意の 1 文字として扱う（エスケープが外れる）ので，`[.]` で書く
        self.assertNotIn("\\", pattern, "除外パターンにバックスラッシュを使わない（awk -v で外れる）")
        exclude = re.compile(pattern)
        for excluded in ("README.md", "docs/a/b.md", "tests/test_x.py", "src/__tests__/a.ts", "a_test.go",
                         "src/foo.test.ts", "src/foo.spec.js", "yarn.lock", "package-lock.json",
                         "lib/model.g.dart", "lib/model.freezed.dart", "dist/app.js", "pkg/build/out.o"):
            self.assertTrue(exclude.search(excluded), f"除外されるべき: {excluded}")
        for counted in ("src/cmd", "src/main.py", "lib/model.dart", "src/builder.ts", "app/latest.go",
                        "src/contest/a.py", "src/xmd", "src/lockfile.rs"):
            self.assertFalse(exclude.search(counted), f"数えるべき: {counted}")


class TestDirectPath(unittest.TestCase):
    """3. 軽い経路."""

    @classmethod
    def setUpClass(cls):
        cls.phase1 = section(read(IMPLEMENT_SKILL), "Phase 1:")

    def test_delegation_is_default_and_direct_needs_all_conditions(self):
        body = section(self.phase1, "経路の判定")
        self.assertNotEqual("", body, "Phase 1 に「経路の判定」の節が無い")
        self.assertRegex(body, r"すべて")
        self.assertGreaterEqual(len(bullets(body)), 4, "軽い経路の条件が 4 件未満")
        self.assertRegex(body, r"判断がつかない場合は通常の経路")

    def test_direct_path_keeps_later_phases(self):
        body = section(self.phase1, "軽い経路")
        self.assertNotEqual("", body, "Phase 1 に「軽い経路」の節が無い")
        self.assertRegex(body, r"以降のフェーズは省略しない")
        self.assertRegex(body, r"テストコードは書かない")
        self.assertRegex(body, r"コミットしない")
        self.assertRegex(body, r"coder エージェントに続きを委譲")

    def test_coder_delegation_remains(self):
        self.assertIn("以下のタスクを実装してください: $ARGUMENTS", section(self.phase1, "通常の経路"))


class TestHandoverAndTestOutput(unittest.TestCase):
    """4. 調べた結果の引き継ぎと，テスト出力の絞り込み."""

    def test_coder_lists_what_it_read(self):
        formats = "\n".join(code_blocks(section(read(CODER), "出力フォーマット")))
        self.assertIn("### 参照した仕様・関連ファイル", formats)

    def test_tester_starts_from_it_but_interprets_spec_itself(self):
        tester = read(TESTER)
        self.assertIn("参照した仕様・関連ファイル", tester)
        self.assertRegex(tester, r"仕様の解釈は自分で行い")

    def test_tests_run_with_terse_output(self):
        for agent in (TESTER, REFACTORER):
            with self.subTest(file=os.path.relpath(agent, REPO_ROOT)):
                self.assertRegex(read(agent), r"失敗したテストと集計だけ")


class TestOrchestratorReadsLittle(unittest.TestCase):
    """5. オーケストレーターが読む知識を絞る."""

    def test_implement_does_not_require_reading_guide_first(self):
        head = read(IMPLEMENT_SKILL).split("## 前提確認", 1)[0]
        self.assertNotRegex(head, r"GUIDE_02[^．]*を読み，")
        self.assertRegex(head, r"事前に読む必要はありません")
        self.assertRegex(head, r"各エージェントが自分で読みます")


class TestWorktreeRule(unittest.TestCase):
    """6. ワークツリー."""

    @classmethod
    def setUpClass(cls):
        cls.rule = section(read(GIT_CONVENTIONS), "ワークツリー (Worktrees)")

    def test_rule_has_conditions_and_prohibitions(self):
        self.assertNotEqual("", self.rule, "git-conventions に「ワークツリー」の節が無い")
        conditions = section(self.rule, "使う条件")
        self.assertRegex(conditions, r"このセッションで行ったものではない未コミットの変更")
        self.assertRegex(conditions, r"無関係な作業ブランチ")
        prohibitions = section(self.rule, "元の作業ディレクトリでしないこと")
        for command in ("git checkout", "git switch", "git stash", "git reset"):
            self.assertIn(command, prohibitions)

    def test_creation_command_is_inside_repo_and_untracked(self):
        commands = "\n".join(code_blocks(section(self.rule, "作り方")))
        line = next((l for l in commands.splitlines() if l.startswith("git worktree add")), "")
        self.assertIn("--no-track", line, "--no-track が無いと push 先が origin/main に設定される")
        self.assertIn(".claude/worktrees/", line)
        self.assertRegex(line, r"origin/main$")
        self.assertIn(".claude/worktrees/", read(GITIGNORE).splitlines())

    def test_unmerged_worktree_is_not_removed(self):
        self.assertRegex(section(self.rule, "片付け"), r"マージ前のワークツリーは削除しない")

    def test_always_loaded_pointer_in_claude_md(self):
        git_ops = section(read(CLAUDE_MD), "Git 運用")
        line = next((l for l in git_ops.splitlines() if "ワークツリー" in l), "")
        self.assertRegex(line, r"別の作業が進行中")
        self.assertIn(".claude/rules/git-conventions.md", line)

    def test_implement_checks_before_branching(self):
        precheck = section(read(IMPLEMENT_SKILL), "前提確認")
        self.assertIn("ワークツリー", precheck)
        self.assertIn("git status --short", precheck)

    def test_merge_from_worktree_does_not_switch_or_force(self):
        body = section(read(COMMIT_PUSH_MERGE), "ワークツリーで作業した場合")
        self.assertNotEqual("", body, "push-merge.md に「ワークツリーで作業した場合」の節が無い")
        self.assertRegex(body, r"`git checkout main` はしない")
        self.assertRegex(body, r"`--delete-branch` は付けない")
        self.assertRegex(body, r"`--force` を付けずに停止")
        self.assertIn("git merge-base --is-ancestor", body)


class TestCommitReferenceSplit(unittest.TestCase):
    """7. /commit の手順書の分割."""

    def test_commit_only_reference_has_no_push_or_merge_steps(self):
        text = read(COMMIT_REFERENCE)
        self.assertNotEqual("", section(text, "コミット実行手順"))
        for moved in ("開発フロー", "マージの実行", "トラブルシューティング"):
            self.assertEqual("", section(text, moved), f"{moved} が reference.md に残っている")
        self.assertIn(".claude/skills/commit/push-merge.md", section(text, "ステップ 5"))

    def test_push_merge_file_has_the_moved_sections(self):
        text = read(COMMIT_PUSH_MERGE)
        for title in ("リモートへのプッシュ", "プルリクエスト (PR) の作成", "マージの実行",
                      "ローカル環境のクリーンアップ", "トラブルシューティング"):
            self.assertNotEqual("", section(text, title), f"push-merge.md に「{title}」の節が無い")

    def test_skill_tells_when_to_read_push_merge(self):
        step2 = section(read(COMMIT_SKILL), "ステップ 2")
        self.assertIn(".claude/skills/commit/push-merge.md", step2)
        self.assertRegex(step2, r"コミットのみの場合は読ませない")


class TestMergingMultipleBranches(unittest.TestCase):
    """8. 複数ブランチのまとめての取り込み（Issue #107）."""

    TITLE = "複数ブランチをまとめて取り込む場合"

    @classmethod
    def setUpClass(cls):
        cls.skill = read(COMMIT_SKILL)
        cls.body = section(cls.skill, cls.TITLE)
        cls.lines = cls.body.splitlines()

    def assertLineHas(self, *patterns: str):
        """同じ行（段落・箇条書き項目）に，すべてのパターンがそろっていること."""
        self.assertTrue(any(all(re.search(p, line) for p in patterns) for line in self.lines),
                        f"次をすべて含む行が無い: {patterns}")

    def test_section_comes_before_notes(self):
        titles = [h.group(2) for h in map(HEADING_RE.match, self.skill.splitlines())
                  if h and len(h.group(1)) == 2]
        found = [i for i, t in enumerate(titles) if self.TITLE in t]
        self.assertEqual(1, len(found), f"「{self.TITLE}」の節が 1 つだけあること: {titles}")
        self.assertIn("注意事項", titles[found[0] + 1])

    def test_order_dependent_branches_are_merged_one_by_one(self):
        self.assertLineHas(r"マイグレーション", r"適用順", r"版の順", r"1 本ずつ")
        self.assertIn("直列", self.body)

    def test_independent_branches_run_in_parallel(self):
        self.assertLineHas(r"並行", r"ops-runner", r"起動")
        # 同じファイルを触るブランチどうしは並行にしない
        self.assertRegex(self.body, r"同じファイルを触")

    def test_ops_runner_is_told_to_take_in_main_without_force_push(self):
        # push 済みのブランチを rebase すると force push が要るため，push 済みは merge で取り込む
        self.assertLineHas(r"取り込", r"push 前[^．]*git rebase origin/main",
                           r"push 済み[^．]*git merge origin/main")
        self.assertNotRegex(self.body, r"--force|push -f\b")

    def test_ops_runner_stops_on_conflict(self):
        self.assertLineHas(r"コンフリクト", r"解消(せず|しない)", r"停止", r"報告")

    def test_worktrees_are_cleaned_up_one_by_one_by_coordinator(self):
        self.assertLineHas(r"片付け", r"完了報告", r"司令塔", r"1 本ずつ")

    def test_no_project_specific_paths(self):
        self.assertNotRegex(self.body, r"(?i)supabase|migrations/")


if __name__ == "__main__":
    unittest.main()
