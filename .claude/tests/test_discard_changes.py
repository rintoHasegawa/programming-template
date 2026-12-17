"""変更の取り消しを誰が行うかのテスト（Issue #88）.

対象は手順書（skill・エージェント定義）の文章であり，実行されるコードではない．
ここでは「後から編集されても落としてはいけない要点」だけを固定する．

    1. 取り消しは項目オーケストレータ自身が行い，サブエージェント（tester・refactorer・coder）にはさせない
    2. サブエージェントには「緑にできなければ取り消そうとせずに止まって報告する」よう委譲する
    3. refactorer の権限は広げない（git checkout は禁止のまま．手順と禁止事項が矛盾しない）
    4. 一括の破棄（`git checkout -- .`・`git stash`・revert/stash）を使わず，ファイル単位で戻す
    5. auto-refactor と auto-audit で取り消し方が揃っている
    6. /implement の Phase 3 で refactorer が緑にできなかったときは Phase 4 に進まない
    7. auto-audit にも auto-refactor と同じ形の「変更の取り消し」節があり，取り消す箇所はそこを参照する（Issue #95）
    8. auto-audit のゲート②・③・④の依頼文も，取り消さずに止まって報告させる（Issue #95）
    9. エージェントの tools に取り消し系のコマンドが無く，禁止事項と食い違わない（Issue #93）
       取り消しを呼び出し元に任せるサブエージェント（coder・tester・refactorer・verifier）は，いずれも禁止事項に git checkout を挙げる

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


AGENTS_DIR = path(".claude", "agents")
CODER = path(".claude", "agents", "coder.md")
# 作業ツリーの変更を取り消せるコマンド（サブエージェントの tools にあってはいけない）
DISCARD_TOOL_RE = re.compile(r"git (\*|checkout|stash|restore|reset|revert|clean)|Bash\(rm |Bash\(\*")
# 手順書の破壊的操作を担う設計のエージェント（tools が広いのは方針どおり．Issue #93）
BROAD_TOOLS_AGENTS = {"ops-runner.md"}


def discard_section_elements(agents: tuple[str, ...]) -> dict[str, str]:
    """「変更の取り消し」節が持つべき要素（名前 → 正規表現）."""
    return {
        "項目オーケストレータ自身が行う": r"項目オーケストレータ自身が",
        "サブエージェントには取り消させない": "・".join(f"`{a}`" for a in agents) + r" には取り消させない",
        "止まって報告するよう委譲する": r"報告して止まるよう委譲する",
        "最初に git status --short で確認する": r"(?m)^1\.\s.*`git status --short`",
        "既存ファイルはファイル単位で戻す": r"`git checkout -- <そのファイル>`",
        "新しいファイルは削除する": r"新しいファイル[^。．\n]*削除",
        "git stash は使わない": r"`git stash` は使わない",
        "最後に空を確認する": r"(?m)^3\.\s.*`git status --short` が空",
        "空でなければ stopped": r"空にならない場合は `stopped`",
    }


def without_subsections(body: str) -> str:
    """節の本文から下位の見出し以降を除いた部分を返す."""
    return re.split(r"(?m)^#{2,6}\s", body, maxsplit=1)[0]


class TestDiscardSectionsAligned(unittest.TestCase):
    """auto-refactor と auto-audit の「変更の取り消し」節が同じ形で揃っている（Issue #95）."""

    CASES = (
        (REFACTOR_ITEM, ("tester", "refactorer")),
        (AUDIT_ITEM, ("tester", "coder")),
    )

    def test_both_have_discard_section_with_same_elements(self):
        for file_path, agents in self.CASES:
            body = section(read(file_path), "変更の取り消し")
            rel = os.path.relpath(file_path, REPO_ROOT)
            self.assertTrue(body, f"{rel} に「変更の取り消し」の節が無い")
            for name, pattern in discard_section_elements(agents).items():
                with self.subTest(file=rel, element=name):
                    self.assertRegex(body, pattern)

    def test_both_sections_have_same_number_of_steps(self):
        counts = []
        for file_path, _ in self.CASES:
            body = section(read(file_path), "変更の取り消し")
            counts.append(len(re.findall(r"(?m)^\d+\.\s", body)))
        self.assertEqual(counts[0], counts[1], "2 つの skill で取り消しの手順の数が揃っていない")
        self.assertGreaterEqual(counts[0], 3)

    def test_section_is_top_level_and_before_procedures(self):
        # 各処理・各ゲートから参照される共通の手順として，手順の節より前に同じ見出しレベルで置く
        for file_path, first_procedure in ((REFACTOR_ITEM, "コードリファクタ処理"), (AUDIT_ITEM, "ゲート①")):
            with self.subTest(file=os.path.relpath(file_path, REPO_ROOT)):
                text = read(file_path)
                m = re.search(r"(?m)^## 変更の取り消し", text)
                self.assertIsNotNone(m, "「変更の取り消し」が ## の見出しになっていない")
                p = re.search(rf"(?m)^## {first_procedure}", text)
                self.assertIsNotNone(p)
                self.assertLess(m.start(), p.start())

    def test_procedure_is_written_only_in_discard_section(self):
        # 取り消しの具体的な手順は 1 か所（「変更の取り消し」）にまとめ，他の節は参照する
        for file_path, _ in self.CASES:
            with self.subTest(file=os.path.relpath(file_path, REPO_ROOT)):
                text = read(file_path)
                body = section(text, "変更の取り消し")
                for needle in ("git checkout --", "git stash"):
                    self.assertEqual(
                        text.count(needle), body.count(needle),
                        f"「変更の取り消し」以外の節に {needle} の手順が重複している",
                    )


class TestAuditReferencesDiscardSection(unittest.TestCase):
    """auto-audit の取り消しを行う箇所が「変更の取り消し」を参照する（Issue #95）."""

    @classmethod
    def setUpClass(cls):
        cls.text = read(AUDIT_ITEM)

    def test_gate4_and_repro_removal_reference_discard_section(self):
        for title in ("検証（安全網の確認）", "再現テストの取り除き"):
            with self.subTest(section=title):
                body = section(self.text, title)
                self.assertTrue(body, f"{title} の節が見つからない")
                self.assertIn("「変更の取り消し」のとおり", body)

    def test_rules_invariant_points_to_discard_section_like_refactor(self):
        # auto-refactor 不変条件 3 と auto-audit 不変条件 6 が同じ形で item.md「変更の取り消し」を指す
        pattern = r"破棄は項目オーケストレータ自身が行い，[^。．]*?にはさせない．手順は `item\.md`「変更の取り消し」"
        for file_path in (REFACTOR_RULES, AUDIT_RULES):
            with self.subTest(file=os.path.relpath(file_path, REPO_ROOT)):
                self.assertRegex(read(file_path), pattern)


class TestAuditDelegationDoesNotAskToDiscard(unittest.TestCase):
    """auto-audit のゲート②・③・④の依頼文が auto-refactor と同じく止まって報告させる（Issue #95）."""

    @classmethod
    def setUpClass(cls):
        text = read(AUDIT_ITEM)
        cls.requests = {
            # ゲート②の節は下位の「再現テストの取り除き」を含むため，その手前までを見る
            "ゲート②（tester・再現テスト）": delegation_requests(without_subsections(section(text, "ゲート②"))),
            "ゲート③（tester・特性化テスト）": delegation_requests(section(text, "ゲート③")),
            "ゲート④（coder・修正）": delegation_requests(section(text, "修正の実行")),
        }

    def test_each_gate_has_one_request_that_says_stop_and_report(self):
        for name, requests in self.requests.items():
            with self.subTest(gate=name):
                self.assertEqual(len(requests), 1, f"{name} の依頼文が見つからない（または複数ある）")
                req = requests[0]
                self.assertNotRegex(req, r"変更を破棄し|破棄してください|元に戻してください|取り除いてください")
                self.assertIn("取り消そうとせず", req)
                self.assertRegex(req, r"止ま")
                self.assertIn("報告", req)
                self.assertIn("取り消しはこちらで行います", req)

    def test_requests_do_not_ask_to_commit(self):
        # 取り消しを項目オーケストレータが行えるよう，サブエージェントには未コミットのまま返させる
        for name, requests in self.requests.items():
            with self.subTest(gate=name):
                self.assertTrue(requests)
                self.assertRegex(requests[0], r"コミット(は|も)?しない")

    def test_gate4_request_asks_for_failed_checks_like_refactor_r4(self):
        req = self.requests["ゲート④（coder・修正）"][0]
        self.assertIn("失敗した検証", req)
        refactor_req = delegation_requests(section(read(REFACTOR_ITEM), "ステップ R4"))[0]
        self.assertIn("失敗した検証", refactor_req)

    def test_all_item_requests_in_both_skills_leave_discard_to_orchestrator(self):
        # 2 つの skill のどの依頼文も，取り消しは呼び出し側が行う旨で揃っている
        for file_path in (REFACTOR_ITEM, AUDIT_ITEM):
            requests = delegation_requests(read(file_path))
            self.assertTrue(requests)
            for req in requests:
                with self.subTest(file=os.path.relpath(file_path, REPO_ROOT), request=req[:30]):
                    self.assertIn("取り消しはこちらで行います", req)


class TestAgentToolsAgreeWithDiscardPolicy(unittest.TestCase):
    """エージェントの tools が取り消しの方針・禁止事項と食い違わない（Issue #93）."""

    def test_coder_tools_have_no_discard_commands(self):
        tools = frontmatter_tools(read(CODER))
        self.assertTrue(tools, "coder の tools が読み取れない")
        for tool in tools:
            with self.subTest(tool=tool):
                self.assertNotRegex(tool, DISCARD_TOOL_RE)

    def test_subagents_tools_have_no_discard_commands(self):
        # ops-runner（手順書に明記された破壊的操作を行う設計）以外は取り消しの手段を持たない
        for name in sorted(os.listdir(AGENTS_DIR)):
            if not name.endswith(".md") or name in BROAD_TOOLS_AGENTS:
                continue
            tools = frontmatter_tools(read(os.path.join(AGENTS_DIR, name)))
            for tool in tools:
                with self.subTest(agent=name, tool=tool):
                    self.assertNotRegex(tool, DISCARD_TOOL_RE)

    def test_prohibited_git_commands_not_in_tools(self):
        # 禁止事項に挙げた git コマンドを tools で許していない
        for name in sorted(os.listdir(AGENTS_DIR)):
            if not name.endswith(".md"):
                continue
            text = read(os.path.join(AGENTS_DIR, name))
            prohibited = set(re.findall(r"`git (\w+)`", section(text, "禁止事項")))
            for tool in frontmatter_tools(text):
                m = re.match(r"Bash\(git (\S+)", tool)
                if not m:
                    continue
                with self.subTest(agent=name, tool=tool):
                    self.assertNotIn(m.group(1), prohibited)
                    if prohibited:
                        self.assertNotEqual(m.group(1), "*", "禁止事項がある git を Bash(git *) で許している")

    def test_subagents_leaving_discard_to_caller_prohibit_git_checkout(self):
        # 取り消しを呼び出し元に任せるサブエージェントは，いずれも禁止事項に git checkout を挙げる（一部だけ漏れない）
        for name in ("coder.md", "tester.md", "refactorer.md", "verifier.md"):
            with self.subTest(agent=name):
                body = section(read(os.path.join(AGENTS_DIR, name)), "禁止事項")
                self.assertTrue(body, f"{name} に禁止事項の節が無い")
                self.assertIn("checkout", re.findall(r"`git (\w+)`", body))


if __name__ == "__main__":
    unittest.main()
