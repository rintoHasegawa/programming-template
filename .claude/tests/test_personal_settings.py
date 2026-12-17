"""個人設定の確認スクリプト（.claude/skills/personal-settings/personal_settings.py）のテスト.

仕様:
    1. 項目ごとに設定済みかを表示し，秘密の値は表示しない
    2. プロジェクトの settings.local.json がユーザー設定より優先される
    3. 未設定の項目の書き先は，ホスト OS ではユーザー設定，dev container ではプロジェクトの
       settings.local.json．scope が project の項目は常にプロジェクト側
    4. 設定ファイルを書き換えない（読めないファイルはエラーにする）
    5. 手順書は Claude が設定ファイルを書き換えないことを定める
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SKILL_DIR = os.path.join(REPO_ROOT, ".claude", "skills", "personal-settings")
SCRIPT = os.path.join(SKILL_DIR, "personal_settings.py")
SKILL = os.path.join(SKILL_DIR, "SKILL.md")


class PersonalSettingsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.cfg = os.path.join(self.tmp, "cfg")
        self.proj = os.path.join(self.tmp, "proj")
        os.makedirs(self.cfg)
        os.makedirs(os.path.join(self.proj, ".claude"))
        self.user_file = os.path.join(self.cfg, "settings.json")
        self.local_file = os.path.join(self.proj, ".claude", "settings.local.json")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_script(self, *args, container=False):
        env = dict(os.environ)
        env["CLAUDE_CONFIG_DIR"] = self.cfg
        for var in ("REMOTE_CONTAINERS", "CODESPACES", "DEVCONTAINER"):
            env.pop(var, None)
        if container:
            env["DEVCONTAINER"] = "true"
        return subprocess.run(
            [sys.executable, "-B", SCRIPT, "--project-dir", self.proj] + list(args),
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8",
        )

    def write_json(self, path, data):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)

    def section(self, out, label):
        """「<label> <パス> に書く場合の例」の後の JSON を返す（無ければ None）."""
        marker = "{} ".format(label)
        lines = out.splitlines()
        for i, line in enumerate(lines):
            if line.startswith(marker) and "に書く場合の例" in line:
                body = []
                for rest in lines[i + 1:]:
                    if rest == "":
                        break
                    body.append(rest)
                return json.loads("\n".join(body))
        return None

    def test_hides_secret_and_reports_status(self):
        self.write_json(self.user_file, {"env": {"NTFY_TOPIC": "very-secret-topic"}})
        r = self.run_script("--scope", "user")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("very-secret-topic", r.stdout)
        self.assertIn("[OK] NTFY_TOPIC", r.stdout)
        self.assertIn("[未設定] language", r.stdout)
        self.assertEqual(self.section(r.stdout, "ユーザー設定"),
                         {"language": "japanese", "env": {"NTFY_SERVER": "https://ntfy.example.com"}})

    def test_project_local_takes_precedence(self):
        self.write_json(self.user_file, {"language": "english"})
        self.write_json(self.local_file, {"language": "japanese"})
        r = self.run_script()
        self.assertIn("[OK] language（推奨）: japanese（プロジェクトの個人設定）", r.stdout)

    def test_container_targets_project_local(self):
        r = self.run_script(container=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("環境: dev container", r.stdout)
        self.assertIsNone(self.section(r.stdout, "ユーザー設定"))
        local = self.section(r.stdout, "プロジェクトの個人設定")
        self.assertEqual(local["language"], "japanese")
        self.assertEqual(local["permissions"]["additionalDirectories"], ["<隣のリポジトリの絶対パス>"])

    def test_project_scope_item_stays_project_on_host(self):
        r = self.run_script()
        self.assertNotIn("permissions", self.section(r.stdout, "ユーザー設定"))
        self.assertEqual(self.section(r.stdout, "プロジェクトの個人設定"),
                         {"permissions": {"additionalDirectories": ["<隣のリポジトリの絶対パス>"]}})

    def test_does_not_modify_files_and_rejects_broken_json(self):
        self.write_json(self.user_file, {"model": "opus"})
        self.run_script()
        with open(self.user_file, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"model": "opus"})
        self.assertFalse(os.path.exists(self.local_file))
        with open(self.user_file, "w", encoding="utf-8") as f:
            f.write("{broken")
        r = self.run_script()
        self.assertEqual(r.returncode, 1)
        self.assertIn("JSON として読めません", r.stderr)

    def test_skill_forbids_claude_editing_settings(self):
        with open(SKILL, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("Claude は個人設定のファイル（`~/.claude/settings.json`・`.claude/settings.local.json`）を書き換えない", text)


if __name__ == "__main__":
    unittest.main()
