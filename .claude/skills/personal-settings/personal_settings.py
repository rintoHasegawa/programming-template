"""個人設定（items.json の一覧）が設定済みかを確認し，未設定の項目の書き先と書き方を示す.

使い方（Claude が実行してよい．設定ファイルは読むだけで書き換えない）:
  python .claude/skills/personal-settings/personal_settings.py [--scope user|project]

書き先は環境で決まる（items.json の scope が auto の項目）:
  - ホスト OS: ユーザー設定 ~/.claude/settings.json（全プロジェクトで効く．CLAUDE_CONFIG_DIR があればその中）
  - dev container: プロジェクトの .claude/settings.local.json（ホストの ~/.claude はコンテナから見えないため）
--scope で書き先を指定できる．設定ファイルの編集はユーザーが行う．
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ITEMS_FILE = HERE / "items.json"


def default_project_dir() -> Path:
    # .claude/skills/personal-settings/personal_settings.py → リポジトリのルート
    return HERE.parents[2]


def user_settings_path() -> Path:
    config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    base = Path(config_dir).expanduser() if config_dir else Path.home() / ".claude"
    return base / "settings.json"


def local_settings_path(project_dir: Path) -> Path:
    return project_dir / ".claude" / "settings.local.json"


def in_container() -> bool:
    """dev container（Docker 等のコンテナ）の中かを判定する."""
    for var in ("REMOTE_CONTAINERS", "CODESPACES", "DEVCONTAINER"):
        if os.environ.get(var, "").lower() in ("1", "true"):
            return True
    return Path("/.dockerenv").exists() or Path("/run/.containerenv").exists()


def load_items() -> list:
    with ITEMS_FILE.open(encoding="utf-8") as f:
        return json.load(f)["items"]


class SettingsError(Exception):
    pass


def load_settings(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        raise SettingsError("{} を JSON として読めません: {}".format(path, e))
    if not isinstance(data, dict):
        raise SettingsError("{} の中身が JSON のオブジェクトではありません".format(path))
    return data


def get_value(data: dict, keys: list):
    cur = data
    for k in keys:
        if not isinstance(cur, dict) or k not in cur:
            return None
        cur = cur[k]
    return cur


def is_set(item: dict, value) -> bool:
    if item["type"] == "list":
        return isinstance(value, list) and len(value) > 0
    return isinstance(value, str) and value != ""


def describe(item: dict, value) -> str:
    if item.get("secret"):
        return "設定済み（値は表示しない）"
    if item["type"] == "list":
        return ", ".join(str(v) for v in value)
    return str(value)


def target_scope(item: dict, requested: str | None, container: bool) -> str:
    if item["scope"] == "project":
        return "project"
    if requested:
        return requested
    return "project" if container else "user"


def snippet(items: list) -> str:
    """未設定の項目を書き足すときの JSON の例（既存のキーには追記する）."""
    data = {}
    for item in items:
        cur = data
        for k in item["path"][:-1]:
            cur = cur.setdefault(k, {})
        value = item["example"]
        cur[item["path"][-1]] = [value] if item["type"] == "list" else value
    return json.dumps(data, ensure_ascii=False, indent=2)


def check(scope: str | None, project_dir: Path) -> int:
    items = load_items()
    container = in_container()
    paths = {"user": user_settings_path(), "project": local_settings_path(project_dir)}
    labels = {"user": "ユーザー設定", "project": "プロジェクトの個人設定"}
    try:
        data = {k: load_settings(p) for k, p in paths.items()}
    except SettingsError as e:
        print("エラー: {}".format(e), file=sys.stderr)
        return 1

    print("環境: {}".format("dev container" if container else "ホスト OS"))
    for k in ("user", "project"):
        print("  {}: {}（{}）".format(labels[k], paths[k], "あり" if paths[k].exists() else "なし"))
    print()

    missing = {"user": [], "project": []}
    for item in items:
        level = "推奨" if item["level"] == "recommended" else "任意"
        found = None
        for k in ("project", "user"):  # プロジェクトの settings.local.json が優先される
            value = get_value(data[k], item["path"])
            if is_set(item, value):
                found = (k, value)
                break
        if found:
            status = "OK"
            detail = "{}（{}）".format(describe(item, found[1]), labels[found[0]])
        else:
            to = target_scope(item, scope, container)
            status = "未設定" if item["level"] == "recommended" else "-"
            detail = "未設定（書き先: {}）".format(labels[to])
            missing[to].append(item)
        print("[{}] {}（{}）: {}".format(status, item["name"], level, detail))
        print("    {}".format(item["description"]))

    for k in ("user", "project"):
        if not missing[k]:
            continue
        print()
        print("{} {} に書く場合の例（必要な項目だけ．既にあるキーには追記し，<...> は自分の値に置き換える）:".format(
            labels[k], paths[k]))
        print(snippet(missing[k]))
    return 0


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="個人設定（items.json）が設定済みかを確認する")
    parser.add_argument("--project-dir", help="プロジェクトのルート（既定: このスクリプトのあるリポジトリ）")
    parser.add_argument("--scope", choices=("user", "project"),
                        help="未設定の項目の書き先（既定: ホスト OS は user，dev container は project）")
    args = parser.parse_args(argv)
    project_dir = Path(args.project_dir).resolve() if args.project_dir else default_project_dir()
    return check(args.scope, project_dir)


if __name__ == "__main__":
    sys.exit(main())
