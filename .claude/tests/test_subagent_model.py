"""組み込み general-purpose サブエージェントを Opus で動かす設定のテスト（Issue #74）.

実行（リポジトリルートで）:
    python -B -m unittest discover -s .claude/tests -v

仕様の正本（Issue #74 の要件と確定事項）:
    1. `.claude/settings.json` の `env` で `CLAUDE_CODE_SUBAGENT_MODEL` を `opus` にする．
       `CLAUDE_CODE_SUBAGENT_MODEL_FORCE` は入れない（入れると frontmatter の `model` が無視される）
    2. `/auto-audit`・`/auto-refactor` のステップ M3 は，項目オーケストレータを Agent ツールで
       `subagent_type: general-purpose`，`model: opus` を指定して起動する（env が無い環境でも効くよう明示）
    3. メイン・項目オーケストレータ・専門エージェントの階層は「三層」と呼ぶ（rules.md の不変条件
       「二層の分離」は別の意味なので据え置き）
    4. GUIDE_02 にモデルの解決順・env の既定・FORCE を使わないことを注記する
    5. `/sync-template` は settings.json の `env` をマージする（テンプレート側で増えた変数を追加し，
       プロジェクト独自の変数・値は残す．再起動が必要な旨を伝える）

対象は指示書（Markdown）と設定（JSON）であるため，文書の構造・内容として満たされているかを
機械的に検証する．外部依存なし（標準ライブラリのみ）．

`.claude/tests/` はテンプレート自身のメタテスト置き場であり，`/sync-template` の同期対象外
（`SKIP_FILES`）として派生プロジェクトには配布しない．
"""

from __future__ import annotations

import json
import os
import re
import unittest

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(os.path.dirname(TESTS_DIR))

SETTINGS = os.path.join(REPO_ROOT, ".claude", "settings.json")
AUTO_REFACTOR = os.path.join(REPO_ROOT, ".claude", "skills", "auto-refactor", "SKILL.md")
AUTO_AUDIT = os.path.join(REPO_ROOT, ".claude", "skills", "auto-audit", "SKILL.md")
AUTO_REFACTOR_RULES = os.path.join(REPO_ROOT, ".claude", "skills", "auto-refactor", "rules.md")
AUTO_AUDIT_RULES = os.path.join(REPO_ROOT, ".claude", "skills", "auto-audit", "rules.md")
SYNC_SKILL = os.path.join(REPO_ROOT, ".claude", "skills", "sync-template", "SKILL.md")
SYNC_REFERENCE = os.path.join(REPO_ROOT, ".claude", "skills", "sync-template", "reference.md")
GUIDE_02 = os.path.join(REPO_ROOT, "docs", "01_GUIDE", "GUIDE_02_エージェント運用ルール.md")

AUTO_LOOPS = (AUTO_REFACTOR, AUTO_AUDIT)
AUTO_RULES = (AUTO_REFACTOR_RULES, AUTO_AUDIT_RULES)

HEADING_RE = re.compile(r"^(#{1,6})\s+(.*\S)\s*$")
SUBAGENT_MODEL_VAR = "CLAUDE_CODE_SUBAGENT_MODEL"
FORCE_VAR = "CLAUDE_CODE_SUBAGENT_MODEL_FORCE"


def read(path: str) -> str:
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def rel(path: str) -> str:
    return os.path.relpath(path, REPO_ROOT)


def headings(text: str) -> list[str]:
    return [m.group(2) for m in map(HEADING_RE.match, text.splitlines()) if m]


def section(text: str, title_part: str) -> str:
    """見出しに `title_part` を含む節の本文（下位の見出しを含む）を返す."""
    lines = text.splitlines()
    start = None
    level = 0
    for i, line in enumerate(lines):
        m = HEADING_RE.match(line)
        if not m:
            continue
        if start is None:
            if title_part in m.group(2):
                start, level = i + 1, len(m.group(1))
            continue
        if len(m.group(1)) <= level:
            return "\n".join(lines[start:i])
    if start is None:
        raise AssertionError(f"節が見つからない: {title_part}")
    return "\n".join(lines[start:])


class TestSettingsEnv(unittest.TestCase):
    """仕様 1: settings.json の env で既定のサブエージェントモデルを opus にし，FORCE は使わない."""

    @classmethod
    def setUpClass(cls):
        cls.raw = read(SETTINGS)
        cls.settings = json.loads(cls.raw)

    def test_env_sets_subagent_model_to_opus(self):
        env = self.settings.get("env")
        self.assertIsInstance(env, dict, "settings.json に env オブジェクトが無い")
        self.assertEqual(env.get(SUBAGENT_MODEL_VAR), "opus")

    def test_force_variable_is_not_set(self):
        self.assertNotIn(FORCE_VAR, self.settings.get("env", {}))
        # env 以外の場所（文字列としても）に書かれていないこと
        self.assertNotIn(FORCE_VAR, self.raw)

    def test_existing_keys_are_kept(self):
        # env の追加で既存の permissions・hooks を壊していないこと
        self.assertIn("Bash(gh pr merge:*)", self.settings.get("permissions", {}).get("allow", []))
        self.assertIn("hooks", self.settings)


class TestAutoLoopsLaunchItemOrchestratorWithOpus(unittest.TestCase):
    """仕様 2: M3 は Agent ツールで general-purpose を model: opus 指定で起動する."""

    def test_m3_specifies_subagent_type_and_model(self):
        for path in AUTO_LOOPS:
            with self.subTest(file=rel(path)):
                m3 = section(read(path), "ステップ M3")
                self.assertIn("`subagent_type: general-purpose`", m3)
                self.assertIn("`model: opus`", m3)
                self.assertIn("Agent ツール", m3)

    def test_m3_launch_spec_is_in_same_sentence(self):
        # subagent_type と model の指定が同じ 1 文にまとまっていること（片方だけ別の文脈に書かれていない）
        for path in AUTO_LOOPS:
            with self.subTest(file=rel(path)):
                m3 = section(read(path), "ステップ M3")
                sentences = re.split(r"[．。]", m3)
                hits = [s for s in sentences if "`subagent_type: general-purpose`" in s and "`model: opus`" in s]
                self.assertEqual(len(hits), 1, f"起動指定の文が無い／重複: {hits}")

    def test_m3_launch_spec_identical_in_both_loops(self):
        # 2 つのループで起動指定の文が食い違っていないこと
        lines = []
        for path in AUTO_LOOPS:
            m3 = section(read(path), "ステップ M3")
            sentence = [s for s in re.split(r"[．。]", m3) if "`model: opus`" in s]
            lines.append(sentence[0][sentence[0].index("起動は"):] if sentence and "起動は" in sentence[0] else None)
        self.assertIsNotNone(lines[0])
        self.assertEqual(lines[0], lines[1])

    def test_m3_does_not_force_model(self):
        for path in AUTO_LOOPS:
            with self.subTest(file=rel(path)):
                self.assertNotIn(FORCE_VAR, read(path))


class TestThreeLayerWording(unittest.TestCase):
    """仕様 3: 階層構造は「三層」と呼び，rules.md の「二層の分離」は据え置く."""

    def test_skill_headings_use_three_layers(self):
        for path in AUTO_LOOPS:
            with self.subTest(file=rel(path)):
                titles = headings(read(path))
                self.assertTrue([t for t in titles if t.startswith("三層構造")], f"三層構造の見出しが無い: {titles}")
                self.assertTrue([t for t in titles if t.startswith("三層で回すときの鉄則")])
                self.assertFalse([t for t in titles if "二層" in t], "SKILL.md の見出しに二層が残っている")

    def test_skill_file_table_uses_three_layers(self):
        for path in AUTO_LOOPS:
            with self.subTest(file=rel(path)):
                rows = [l for l in read(path).splitlines() if l.startswith("| `SKILL.md`")]
                self.assertEqual(len(rows), 1)
                self.assertIn("三層構造", rows[0])
                self.assertNotIn("二層", rows[0])

    def test_rules_invariant_names_control_and_item_separation(self):
        """#76: 不変条件 1 は層の数ではなく，何と何を分けるかで書く."""
        for path in AUTO_RULES:
            with self.subTest(file=rel(path)):
                text = read(path)
                self.assertIn("**メインは手を動かさない（制御層と項目オーケストレータの分離）**", text)
                self.assertNotIn("二層", text)


class TestGuide02ModelResolutionNote(unittest.TestCase):
    """仕様 4: GUIDE_02 にモデル解決順・env 既定・FORCE 不使用を注記する."""

    @classmethod
    def setUpClass(cls):
        notes = [l for l in read(GUIDE_02).splitlines() if SUBAGENT_MODEL_VAR in l and "の順で決まる" in l]
        cls.note = "\n".join(notes)

    def test_note_exists(self):
        self.assertTrue(self.note, "GUIDE_02 にサブエージェントのモデルの注記が無い")

    def test_resolution_order(self):
        # Agent ツールの model 引数 → frontmatter の model → 環境変数 → 親のモデル，の順に並んでいること
        order = ["`model` 引数", "frontmatter", SUBAGENT_MODEL_VAR, "親"]
        positions = [self.note.find(k) for k in order]
        self.assertNotIn(-1, positions, f"解決順の要素が欠けている: {dict(zip(order, positions))}")
        self.assertEqual(positions, sorted(positions), "解決順の並びが仕様と異なる")

    def test_mentions_env_default_and_general_purpose(self):
        self.assertIn(".claude/settings.json", self.note)
        self.assertIn("general-purpose", self.note)
        self.assertRegex(self.note, rf"{SUBAGENT_MODEL_VAR}=opus")

    def test_force_is_not_used(self):
        self.assertRegex(self.note, rf"`{FORCE_VAR}`[^．]*使わない")


class TestSyncTemplateMergesEnv(unittest.TestCase):
    """仕様 5: /sync-template は settings.json の env をマージし，プロジェクト独自の値を残す."""

    def test_reference_merge_rule_covers_env(self):
        text = read(SYNC_REFERENCE)
        lines = [l for l in text.splitlines() if "`env`" in l and "テンプレート側で増えた変数" in l]
        self.assertEqual(len(lines), 1, f"env のマージ方針が無い／重複: {lines}")
        self.assertIn(SUBAGENT_MODEL_VAR, lines[0])
        self.assertRegex(lines[0], r"プロジェクトが独自に足した変数")
        self.assertRegex(lines[0], r"残す")

    def test_reference_mentions_restart_for_env(self):
        lines = [l for l in read(SYNC_REFERENCE).splitlines() if "再起動" in l and "`env`" in l]
        self.assertTrue(lines, "env 変更時の再起動の案内が無い")

    def test_skill_settings_rows_cover_env(self):
        lines = [l for l in read(SYNC_SKILL).splitlines() if ".claude/settings.json" in l and "`env`" in l]
        self.assertGreaterEqual(len(lines), 2, f"SKILL.md の settings.json の扱いに env が無い: {lines}")
        self.assertTrue([l for l in lines if "再起動" in l], "SKILL.md に env 更新時の再起動の案内が無い")


if __name__ == "__main__":
    unittest.main()
