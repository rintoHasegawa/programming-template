"""判断の場面での聞き方（選択は AskUserQuestion，合図は人間が打つ）と，人間の確認ゲートのテスト.

実行（リポジトリルートで）:
    python -B -m unittest discover -s .claude/tests -v

仕様の正本（ユーザーと合意したタスク内容）:
    1. 原則: ユーザーの判断が要る「選択」は AskUserQuestion で聞く．規約で決まっていること・
       すぐ既定値を決められることは聞かない．「合図」（Phase 1 の動作確認の OK，作業後の /commit）は
       ダイアログにせず，Claude は案内だけして人間が打つ．CLAUDE.md に一般原則として記載する
    2. /implement:
       - Phase 1 後の人間の確認ゲートは分類制．人間の確認が要る変更（見た目・操作感，仕様にない
         振る舞いを決めた・仕様の解釈を選んだ，テストで再現できない影響，verifier が人間の確認すべき
         残り項目を挙げた）だけ止まり，それ以外は Phase 2 へ自動で進む．省いたときは理由を 1 行示す．
         迷ったら止まる側
       - 止まる場合の OK は人間が打つ（AskUserQuestion にしない）．verifier の OK を人間の OK の代わりにしない
       - REFACTOR=ask で確認を省いた場合はリファクタを実行しない
       - Phase 2 のテスト失敗時の方針，Phase 3 で緑に戻せなかったときの判断は AskUserQuestion で聞く
       - Phase 4 は止まらず要約を示す．完了時は /commit を案内するだけで，コミットするかを質問しない
    3. CLAUDE.md「手動確認が必要な作業」と GUIDE_02 は「人間の確認が要る変更のみ」に合わせる
    4. /setup と /sync-template は「選択」は AskUserQuestion，「合図・承認」は人間が打つ形

対象は手順書（Markdown）であるため，文言そのものではなく「仕様の要点が手順書の該当箇所に
残っているか」を機械的に確かめる．外部依存なし（標準ライブラリのみ）．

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
SETUP_SKILL = path(".claude", "skills", "setup", "SKILL.md")
SYNC_SKILL = path(".claude", "skills", "sync-template", "SKILL.md")
SYNC_REFERENCE = path(".claude", "skills", "sync-template", "reference.md")
CLAUDE_MD = path("CLAUDE.md")
GUIDE_02 = path("docs", "01_GUIDE", "GUIDE_02_エージェント運用ルール.md")

ASK = "AskUserQuestion"

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
FENCE_RE = re.compile(r"^(`{3,})")


def read(file_path: str) -> str:
    with open(file_path, "r", encoding="utf-8") as f:
        return f.read()


def section(text: str, title_part: str) -> str:
    """見出しに `title_part` を含む最初の節の本文（下位の見出しを含む）を返す．無ければ AssertionError."""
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
    if start is None:
        raise AssertionError(f"節が見つからない: {title_part}")
    return "\n".join(lines[start:])


def preamble(text: str) -> str:
    """frontmatter を除いた，最初の見出しより前の本文を返す."""
    body = re.sub(r"\A---\n.*?\n---\n", "", text, flags=re.DOTALL)
    m = re.search(r"^#{1,6}\s", body, flags=re.MULTILINE)
    return body if m is None else body[: m.start()]


def paragraphs_with(text: str, needle: str) -> list[str]:
    """`needle` を含む段落（空行区切り）を返す."""
    return [p for p in re.split(r"\n\s*\n", text) if needle in p]


class TestGeneralPrinciple(unittest.TestCase):
    """仕様 1: CLAUDE.md に「選択は AskUserQuestion，合図は人間が打つ」の一般原則がある."""

    def setUp(self):
        self.body = section(read(CLAUDE_MD), "ユーザーへの確認")

    def test_choices_are_asked_with_ask_user_question(self):
        self.assertIn("選択", self.body)
        self.assertIn(ASK, self.body)

    def test_settled_matters_are_not_asked(self):
        # 規約で決まっていること・既定値をすぐ決められることは聞かない
        self.assertRegex(self.body, r"規約")
        self.assertRegex(self.body, r"既定値")
        self.assertRegex(self.body, r"聞かず|聞かない")

    def test_signals_are_typed_by_human_not_dialog(self):
        self.assertIn("合図", self.body)
        self.assertIn("/commit", self.body)
        self.assertRegex(self.body, r"OK")
        self.assertRegex(self.body, r"ダイアログにせず|ダイアログにしない")
        self.assertRegex(self.body, r"人間が打つ")

    def test_principle_sits_under_mandatory_rules(self):
        # 一般原則として「必須ルール」配下に置かれている
        self.assertIn("ユーザーへの確認", section(read(CLAUDE_MD), "必須ルール"))


class TestImplementAskingStyle(unittest.TestCase):
    """仕様 1・2: /implement の冒頭で選択と合図の聞き分けが示されている."""

    def setUp(self):
        self.pre = preamble(read(IMPLEMENT_SKILL))

    def test_preamble_distinguishes_choice_and_signal(self):
        self.assertIn("選択", self.pre)
        self.assertIn(ASK, self.pre)
        self.assertIn("合図", self.pre)
        self.assertIn("/commit", self.pre)

    def test_orchestrator_asks_because_subagents_cannot(self):
        self.assertRegex(self.pre, r"サブエージェント")


class TestHumanCheckGate(unittest.TestCase):
    """仕様 2: Phase 1 後の人間の確認ゲートは分類制で，該当時だけ止まる."""

    def setUp(self):
        self.text = read(IMPLEMENT_SKILL)
        self.gate = section(self.text, "人間の確認ゲート")

    def test_gate_section_exists_after_phase1(self):
        phase1_end = self.text.index("## Phase 2")
        self.assertLess(self.text.index("人間の確認ゲート ("), phase1_end)

    def test_stop_conditions_cover_the_agreed_categories(self):
        g = self.gate
        self.assertRegex(g, r"見た目")
        self.assertRegex(g, r"操作感")
        self.assertRegex(g, r"仕様にない振る舞い")
        self.assertRegex(g, r"仕様の解釈")
        self.assertRegex(g, r"テストで再現できない")
        self.assertRegex(g, r"verifier.*人間が確認すべき残り項目")

    def test_otherwise_proceeds_to_phase2_with_one_line_reason(self):
        self.assertRegex(self.gate, r"確認を省")
        self.assertIn("Phase 2", self.gate)
        skip = section(self.text, "確認を省く場合の提示")
        self.assertRegex(skip, r"理由")
        self.assertIn("Phase 2", skip)
        # 止まらずに進む（返答を待たない）
        self.assertRegex(skip, r"止まらず|待たない")

    def test_when_in_doubt_stop(self):
        self.assertRegex(self.gate, r"迷ったら止まる")

    def test_internal_logic_is_not_a_stop_condition(self):
        # 内部ロジックの変更でテストで検証できるものは省く側として挙がっている
        self.assertRegex(self.gate, r"内部ロジック")

    def test_skip_with_refactor_ask_means_no_refactor(self):
        self.assertRegex(self.gate, r"REFACTOR=ask.*REFACTOR=no")
        decision = section(self.text, "Phase 3 を実行するかの判定")
        self.assertTrue(
            [p for p in paragraphs_with(decision, "確認を省") if "REFACTOR=no" in p],
            "Phase 3 の判定に，確認を省いたときは REFACTOR=no とする旨が無い",
        )

    def test_phase3_still_runs_only_when_yes(self):
        self.assertIn("REFACTOR=yes", section(self.text, "Phase 3: リファクタリング"))


class TestStopPresentation(unittest.TestCase):
    """仕様 2: 止まる場合の OK は人間が打ち，verifier の OK で代えない."""

    def setUp(self):
        self.text = read(IMPLEMENT_SKILL)
        self.present = section(self.text, "人間への提示")

    def test_ok_is_a_signal_not_ask_user_question(self):
        intro = [p for p in paragraphs_with(self.present, ASK)]
        self.assertTrue(intro, "止まる場合の提示で AskUserQuestion にしない旨が無い")
        self.assertTrue(
            any(re.search(r"AskUserQuestion` ?に(せず|しない)", p) for p in intro),
            "止まる場合の OK を AskUserQuestion にしない旨が無い",
        )
        self.assertIn("合図", self.present)

    def test_stop_reason_is_shown(self):
        self.assertRegex(self.present, r"止まった理由|確認が要る変更です（理由")

    def test_waits_for_user_ok_and_verifier_ok_is_not_substitute(self):
        self.assertRegex(self.present, r"OK を得るまで Phase 2 に進まない")
        self.assertRegex(self.present, r"verifier.*OK.*代わりにしてはならない")


class TestChoicesInLaterPhases(unittest.TestCase):
    """仕様 2: Phase 2 のテスト失敗時の方針，Phase 3 で緑に戻せなかったときの判断は AskUserQuestion."""

    def setUp(self):
        self.text = read(IMPLEMENT_SKILL)

    def test_phase2_failure_uses_ask_user_question(self):
        branch = section(self.text, "結果による分岐（テスト）")
        failure = branch[branch.index("テスト失敗あり"):]
        self.assertIn(ASK, failure)
        for cause in ("仕様の問題", "実装の問題", "テストの問題"):
            self.assertIn(cause, failure)

    def test_phase3_red_uses_ask_user_question(self):
        phase3 = section(self.text, "Phase 3: リファクタリング")
        self.assertIn("緑にできなかった", phase3)
        self.assertIn(ASK, phase3)


class TestPhase4AndFinalization(unittest.TestCase):
    """仕様 2: Phase 4 は止まらず要約を示し，完了時は /commit を案内するだけ."""

    def setUp(self):
        self.text = read(IMPLEMENT_SKILL)

    def test_phase4_does_not_stop(self):
        phase4 = section(self.text, "Phase 4")
        self.assertRegex(phase4, r"止まらず|止まらない")
        self.assertRegex(phase4, r"要約")
        self.assertNotRegex(phase4, r"確認をお願いします")

    def test_finalization_only_guides_commit(self):
        fin = section(self.text, "完了処理")
        self.assertIn("/commit", fin)
        self.assertIn("合図", fin)
        self.assertRegex(fin, r"質問せず|質問しない")
        self.assertRegex(fin, r"AskUserQuestion` ?に(せず|しない)")

    def test_implement_itself_never_commits(self):
        # 完了処理の中に Claude がコミットを実行する指示（git commit / Skill 起動）が無い
        fin = section(self.text, "完了処理")
        self.assertNotIn("git commit", fin)


class TestManualCheckAndGuideAlignment(unittest.TestCase):
    """仕様 3: CLAUDE.md の手動確認・GUIDE_02 が「人間の確認が要る変更のみ」に揃っている."""

    def test_claude_md_manual_check_is_limited(self):
        manual = section(read(CLAUDE_MD), "手動確認が必要な作業")
        lines = [l for l in manual.splitlines() if "動作確認" in l]
        self.assertTrue(lines, "手動確認の節に動作確認の項目が無い")
        self.assertTrue(
            any("人間の確認が要る変更" in l and "verifier" in l for l in lines),
            "実機・ブラウザでの動作確認が「人間の確認が要る変更」に限定されていない",
        )

    def test_claude_md_agent_team_mentions_gate(self):
        team = section(read(CLAUDE_MD), "エージェントチーム")
        self.assertIn("人間の確認が要る変更", team)
        self.assertRegex(team, r"迷ったら")
        self.assertRegex(team, r"verifier の OK は人間の動作確認の代わりにならない")

    def test_guide02_policy_limits_human_check(self):
        policy = section(read(GUIDE_02), "基本方針")
        self.assertIn("人間の確認が要る変更", policy)
        self.assertRegex(policy, r"迷ったら止まる")
        self.assertIn(ASK, policy)
        self.assertIn("合図", policy)

    def test_guide02_pipeline_table(self):
        table = section(read(GUIDE_02), "パイプラインの流れと人間の役割")
        rows = {
            name: next((l for l in table.splitlines() if l.startswith(f"| {name}")), "")
            for name in ("Phase 1b", "Phase 2", "Phase 3", "Phase 4", "完了")
        }
        for name, row in rows.items():
            self.assertTrue(row, f"パイプライン表に {name} の行が無い")
        self.assertIn("人間の確認が要る変更", rows["Phase 1b"])
        self.assertIn(ASK, rows["Phase 2"])
        self.assertRegex(rows["Phase 3"], r"省いた場合.*実行しない")
        self.assertRegex(rows["Phase 4"], r"止まらない")
        self.assertRegex(rows["完了"], r"質問しない")


class TestSetupAskingStyle(unittest.TestCase):
    """仕様 4: /setup は選択を AskUserQuestion で聞き，承認は /commit を人間が打つ."""

    def setUp(self):
        self.text = read(SETUP_SKILL)

    def test_basic_rule_refers_to_principle(self):
        rules = section(self.text, "基本ルール")
        self.assertIn("ユーザーへの確認", rules)
        self.assertIn(ASK, rules)
        self.assertIn("合図", rules)

    def test_mode_selection_is_a_choice(self):
        self.assertIn(ASK, section(self.text, "開発モードの選択"))

    def test_phase_steps_ask_choices_and_leave_approval_to_commit(self):
        phases = section(self.text, "フェーズ 1〜6")
        steps = [l for l in phases.splitlines() if re.match(r"^\d+\. ", l)]
        judge = [s for s in steps if "判断してほしい点" in s]
        self.assertTrue(judge, "判断してほしい点を聞く手順が無い")
        self.assertIn(ASK, judge[0])
        # 承認のための質問はしない（承認はコミットで示す）
        self.assertRegex(judge[0], r"承認のための質問はしない|承認.*コミット")
        self.assertTrue(any("/commit" in s and "案内" in s for s in steps))

    def test_dirty_tree_question_is_a_choice(self):
        git = section(self.text, "立ち上げ中の Git 運用")
        para = [p for p in paragraphs_with(git, "未コミット") if ASK in p]
        self.assertTrue(para, "未コミットのまま進むかを AskUserQuestion で聞く旨が無い")

    def test_resume_does_not_ask_whether_to_commit(self):
        pre = section(self.text, "前提確認")
        self.assertRegex(pre, r"コミットするかを質問にはしない|コミットするかを質問しない")

    def test_verify_profile_choice(self):
        self.assertIn(ASK, section(self.text, "検証プロファイルの作成"))


class TestSyncTemplateAskingStyle(unittest.TestCase):
    """仕様 4: /sync-template は選択を AskUserQuestion で聞き，承認は /commit push を人間が打つ."""

    def setUp(self):
        self.text = read(SYNC_SKILL)

    def test_preamble_principle(self):
        pre = preamble(self.text)
        self.assertIn("ユーザーへの確認", pre)
        self.assertIn(ASK, pre)
        self.assertRegex(pre, r"承認の質問はしない")
        self.assertIn("/commit push", pre)

    def test_choices_use_ask_user_question(self):
        for title in ("未登録改変ファイルの確認", "削除候補の確認", "ルール変更に伴うコード修正"):
            self.assertIn(ASK, section(self.text, title), f"{title} で AskUserQuestion を使っていない")

    def test_merge_results_are_shown_without_approval_question(self):
        merge = section(self.text, "5.4")
        self.assertRegex(merge, r"承認の質問はしない")
        self.assertNotRegex(merge, r"表示しユーザーに確認する")

    def test_no_merge_step_asks_for_approval(self):
        # 旧来の「結果を表示しユーザーに確認する」（差分承認の質問）が残っていない
        for p in (SYNC_SKILL, SYNC_REFERENCE):
            self.assertNotRegex(read(p), r"表示しユーザーに確認する", p)

    def test_report_lists_conflicts_and_only_guides_commit_push(self):
        report = section(self.text, "ステップ 8")
        self.assertIn("Claude が競合を解決したファイル", report)
        self.assertIn("/commit push", report)
        self.assertRegex(report, r"質問しない")


if __name__ == "__main__":
    unittest.main()
