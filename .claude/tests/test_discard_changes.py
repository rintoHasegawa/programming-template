"""変更の取り消しを誰が行うかのテスト（Issue #88）.

対象は手順書（skill・エージェント定義）の文章であり，実行されるコードではない．
ここでは「後から編集されても落としてはいけない要点」だけを固定する．

    1. 取り消しは項目オーケストレータ自身が行い，サブエージェント（tester・refactorer・coder）にはさせない
    2. サブエージェントには「緑にできなければ取り消そうとせずに止まって報告する」よう委譲する
    3. refactorer の権限は広げない（git checkout は禁止のまま．手順と禁止事項が矛盾しない）
    4. 一括の破棄（`git checkout -- .`・`git stash`・revert/stash）を使わず，ファイル単位で戻す
    5. auto-refactor と auto-audit で取り消し方が揃っている
    6. /implement の Phase 3 で refactorer が緑にできなかったときは Phase 4 に進まない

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


REFACTOR_ITEM = path(".claude", "skills", "auto-refactor", "item.md")
REFACTOR_RULES = path(".claude", "skills", "auto-refactor", "rules.md")
AUDIT_ITEM = path(".claude", "skills", "auto-audit", "item.md")
AUDIT_RULES = path(".claude", "skills", "auto-audit", "rules.md")
REFACTORER = path(".claude", "agents", "refactorer.md")
TESTER = path(".claude", "agents", "tester.md")
IMPLEMENT_SKILL = path(".claude", "skills", "implement", "SKILL.md")

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
FENCE_RE = re.compile(r"^(`{3,})")

# 作業ツリー全体を一括で戻す書き方（どれも残っていてはいけない）
BULK_DISCARD_RE = re.compile(r"git checkout -- \.(?![\w/])|git checkout \.(?![\w/])|revert/stash|git reset --hard")
# 「git stash を使う」指示（「使わない」と書くのは可）
STASH_USE_RE = re.compile(r"`git stash`\s*(?:で|を使って|する)")
# 委譲の依頼文（「…」）
QUOTE_RE = re.compile(r"「([^」]*)」", flags=re.DOTALL)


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


def frontmatter_tools(text: str) -> list[str]:
    """エージェント定義の frontmatter の tools 一覧を返す."""
    m = re.match(r"^---\n(.*?)\n---", text, flags=re.DOTALL)
    if not m:
        return []
    tools = []
    in_tools = False
    for line in m.group(1).splitlines():
        if line.startswith("tools:"):
            in_tools = True
            continue
        if in_tools:
            item = re.match(r"^\s+-\s+(.*\S)\s*$", line)
            if item:
                tools.append(item.group(1))
            elif line.strip() and not line.startswith(" "):
                break
    return tools


def delegation_requests(text: str) -> list[str]:
    """委譲の依頼文（「次の…」で始まる長い引用）を返す."""
    return [q for q in QUOTE_RE.findall(text) if len(q) > 80]


class TestNoBulkDiscard(unittest.TestCase):
    """一括の破棄を使わず，ファイル単位で戻す."""

    def test_no_bulk_discard_left(self):
        for file_path in (REFACTOR_ITEM, REFACTOR_RULES, AUDIT_ITEM, AUDIT_RULES):
            with self.subTest(file=os.path.relpath(file_path, REPO_ROOT)):
                text = read(file_path)
                self.assertIsNone(BULK_DISCARD_RE.search(text), "作業ツリー全体を一括で戻す書き方が残っている")
                self.assertIsNone(STASH_USE_RE.search(text), "git stash で破棄する指示が残っている")

    def test_item_files_revert_per_file_and_forbid_stash(self):
        for file_path in (REFACTOR_ITEM, AUDIT_ITEM):
            with self.subTest(file=os.path.relpath(file_path, REPO_ROOT)):
                text = read(file_path)
                self.assertIn("git checkout -- <そのファイル>", text)
                self.assertRegex(text, r"`git stash` は使わない")
                # 新しく作ったファイルは checkout では戻らないので削除する
                self.assertRegex(text, r"(新しく作った|新しい)ファイル[^。．\n]*削除")


class TestOrchestratorDiscardsItself(unittest.TestCase):
    """取り消しは項目オーケストレータ自身が行い，サブエージェントにはさせない."""

    def test_rules_put_discard_on_orchestrator(self):
        cases = (
            (REFACTOR_RULES, ("tester", "refactorer")),
            (AUDIT_RULES, ("tester", "coder")),
        )
        for file_path, agents in cases:
            with self.subTest(file=os.path.relpath(file_path, REPO_ROOT)):
                text = read(file_path)
                m = re.search(r"破棄は項目オーケストレータ自身が行い，([^。．]*?)にはさせない", text)
                self.assertIsNotNone(m, "破棄の担い手が項目オーケストレータと書かれていない")
                for agent in agents:
                    self.assertIn(f"`{agent}`", m.group(1))

    def test_refactor_item_has_discard_section_owned_by_orchestrator(self):
        body = section(read(REFACTOR_ITEM), "変更の取り消し")
        self.assertTrue(body, "auto-refactor/item.md に「変更の取り消し」の節が無い")
        self.assertIn("項目オーケストレータ自身が", body)
        self.assertRegex(body, r"`tester`・`refactorer` には取り消させない")
        # 確認 → 戻す → 空を確認，空でなければ止まる
        self.assertGreaterEqual(body.count("git status --short"), 2)
        self.assertRegex(body, r"空にならない場合は `stopped`")

    def test_refactor_failure_branches_reference_discard_section(self):
        text = read(REFACTOR_ITEM)
        for title in ("ステップ R2", "ステップ R5", "ステップ T2"):
            with self.subTest(step=title):
                body = section(text, title)
                self.assertTrue(body, f"{title} の節が見つからない")
                self.assertIn("「変更の取り消し」のとおり", body)

    def test_audit_gate4_discard_is_by_orchestrator_not_coder(self):
        body = section(read(AUDIT_ITEM), "検証（安全網の確認）")
        self.assertTrue(body, "auto-audit/item.md にゲート④「検証」の節が無い")
        self.assertIn("項目オーケストレータ自身が取り消し", body)
        self.assertRegex(body, r"`coder` には取り消させず")

    def test_audit_repro_test_removal_checks_clean_tree(self):
        body = section(read(AUDIT_ITEM), "再現テストの取り除き")
        self.assertTrue(body)
        self.assertIn("git status --short", body)
        self.assertIn("空", body)


class TestDelegationDoesNotAskToDiscard(unittest.TestCase):
    """サブエージェントへの依頼文に破棄を求める記述が無く，止まって報告させる."""

    def test_refactor_item_requests_say_stop_and_report(self):
        text = read(REFACTOR_ITEM)
        for title, agent in (("ステップ R2", "tester"), ("ステップ R4", "refactorer")):
            with self.subTest(step=title):
                requests = delegation_requests(section(text, title))
                self.assertEqual(len(requests), 1, f"{title} の {agent} への依頼文が見つからない")
                req = requests[0]
                self.assertNotRegex(req, r"変更を破棄し|破棄してください|元に戻してください")
                self.assertIn("取り消そうとせず", req)
                self.assertIn("報告", req)
                self.assertIn("取り消しはこちらで行います", req)

    def test_refactor_r4_request_asks_for_failed_checks(self):
        req = delegation_requests(section(read(REFACTOR_ITEM), "ステップ R4"))[0]
        self.assertIn("失敗した検証", req)


class TestRefactorerPermissionAndProcedureAgree(unittest.TestCase):
    """refactorer の権限は広げず，手順は禁止事項と矛盾しない."""

    @classmethod
    def setUpClass(cls):
        cls.text = read(REFACTORER)

    def test_tools_have_no_discard_commands(self):
        tools = frontmatter_tools(self.text)
        self.assertTrue(tools, "refactorer の tools が読み取れない")
        for tool in tools:
            with self.subTest(tool=tool):
                self.assertNotRegex(tool, r"git (checkout|stash|restore|reset|revert|clean)|Bash\(rm |Bash\(\*")

    def test_git_checkout_still_prohibited(self):
        body = section(self.text, "禁止事項")
        self.assertIn("`git checkout` の実行", body)

    def test_no_instruction_to_undo_on_failure(self):
        # 禁止事項以外の本文に「元に戻す」系の指示が無い（取り消す手段を持たないため）
        before_prohibited = self.text.split("## 禁止事項")[0]
        self.assertNotIn("リファクタリングを元に戻す", before_prohibited)
        self.assertNotRegex(before_prohibited, r"変更を(破棄|元に戻)す(?!手段)")

    def test_failure_means_stop_and_report_caller_discards(self):
        self.assertIn("取り消そうとせず", self.text)
        self.assertRegex(self.text, r"止ま")
        self.assertIn("取り消しは呼び出し元が行う", self.text)

    def test_output_format_has_failure_field(self):
        body = section(self.text, "出力フォーマット")
        if not body:
            body = self.text
        self.assertIn("### 緑にできなかった場合", body)

    def test_tester_also_cannot_checkout(self):
        # auto-refactor R2 で tester にも取り消させない根拠（tester も git checkout 禁止）
        text = read(TESTER)
        self.assertIn("`git checkout` の実行", section(text, "禁止事項"))
        for tool in frontmatter_tools(text):
            self.assertNotRegex(tool, r"git (checkout|stash|restore|reset)")


class TestImplementPhase3FailureBranch(unittest.TestCase):
    """/implement Phase 3 で refactorer が緑にできなかったときの分岐."""

    @classmethod
    def setUpClass(cls):
        cls.body = section(read(IMPLEMENT_SKILL), "Phase 3: リファクタリング")

    def test_branch_exists_and_stops_before_phase4(self):
        self.assertTrue(self.body, "Phase 3 の節が見つからない")
        self.assertIn("緑にできなかった場合", self.body)
        self.assertRegex(self.body, r"Phase 4 に進まず")
        self.assertIn("ユーザー", self.body)

    def test_does_not_bulk_revert(self):
        self.assertIsNone(BULK_DISCARD_RE.search(self.body))
        self.assertRegex(self.body, r"`git checkout` で一括して戻さない")

    def test_field_name_matches_refactorer_output(self):
        # implement が見る欄の名前と refactorer の出力フォーマットの欄が一致する
        m = re.search(r"「([^」]+)」の欄", self.body)
        self.assertIsNotNone(m)
        self.assertIn(f"### {m.group(1)}", read(REFACTORER))


if __name__ == "__main__":
    unittest.main()
