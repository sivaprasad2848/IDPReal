from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path

SKIP_DIRS = {
    ".git", "node_modules", ".venv", "venv", "__pycache__", "target",
    "build", "dist", ".next", ".gradle", ".idea", "vendor",
}

SUFFIX_GROUP = {
    ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js", ".ts": "js", ".tsx": "js",
    ".py": "py",
    ".java": "java", ".kt": "java",
    ".go": "go",
    ".properties": "config", ".yml": "config", ".yaml": "config",
}

MAX_FILE_BYTES = 1_000_000

NAME = r"[A-Za-z_][A-Za-z0-9_]*"
Q = "[\"']"
VALUE = r"\"[^\"]*\"|'[^']*'|(?:-?\d+(?:\.\d+)?|true|false|True|False)\b"
ENV_NAME = re.compile(r"^[A-Z][A-Z0-9_]*$")

PATTERNS = {
    "js": [
        re.compile(rf"process\.env\.({NAME})(?:\s*(?:\|\||\?\?)\s*({VALUE}))?"),
        re.compile(rf"process\.env\[\s*{Q}({NAME}){Q}\s*\](?:\s*(?:\|\||\?\?)\s*({VALUE}))?"),
        re.compile(rf"import\.meta\.env\.({NAME})"),
    ],
    "py": [
        re.compile(rf"(?<!\w)(?:os\.)?(?:getenv|environ\.get)\(\s*{Q}({NAME}){Q}\s*(?:,\s*({VALUE}))?"),
        re.compile(rf"(?<!\w)(?:os\.)?environ\[\s*{Q}({NAME}){Q}\s*\]"),
    ],
    "java": [
        re.compile(r'System\.getenv\(\s*"(' + NAME + r')"\s*\)'),
    ],
    "go": [
        re.compile(r'os\.(?:Getenv|LookupEnv)\(\s*"(' + NAME + r')"\s*\)'),
    ],
    "config": [
        re.compile(r"\$\{(" + NAME + r")(?::-?([^}]*))?\}"),
    ],
}

JS_DESTRUCTURE = re.compile(r"(?:const|let|var)\s*\{([^}]*)\}\s*=\s*process\.env\b")
JS_DESTRUCTURE_ITEM = re.compile(
    r"\s*(" + NAME + r")\s*(?::\s*" + NAME + r")?\s*(?:=\s*(" + VALUE + r"))?"
)

SECRET = re.compile(
    r"SECRET|TOKEN|PASSWORD|PASSWD|API_KEY|PRIVATE_KEY|ACCESS_KEY|CREDENTIAL|(?:^|_)KEY(?:$|_)"
)

KNOWN = {
    "DB_HOST": "db",
    "DB_PORT": "5432",
    "DB_NAME": "app_dev",
    "DB_USER": "app_user",
    "DB_PASSWORD": "change_me_local_only",
    "POSTGRES_HOST": "db",
    "POSTGRES_PORT": "5432",
    "POSTGRES_DB": "app_dev",
    "POSTGRES_USER": "app_user",
    "POSTGRES_PASSWORD": "change_me_local_only",
    "DATABASE_URL": "postgresql://app_user:change_me_local_only@db:5432/app_dev",
    "REDIS_URL": "redis://redis:6379/0",
    "NODE_ENV": "development",
    "APP_ENV": "development",
}

DB_PREFIXES = ("DB_", "DATABASE_", "POSTGRES_", "MYSQL_", "MONGO_", "REDIS_")

SECTIONS = ("Application", "Database and cache", "Secrets (replace with your own values)")


def clean(value):
    if value is None:
        return None
    text = value.strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in "\"'":
        text = text[1:-1]
    return text


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def iter_files(root: Path):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for filename in filenames:
            path = Path(dirpath) / filename
            if path.suffix.lower() not in SUFFIX_GROUP:
                continue
            try:
                if path.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            yield path


def extract(group: str, text: str):
    for regex in PATTERNS.get(group, []):
        for match in regex.finditer(text):
            default = match.group(2) if regex.groups > 1 else None
            yield match.group(1), clean(default)
    if group == "js":
        for match in JS_DESTRUCTURE.finditer(text):
            for item in match.group(1).split(","):
                parsed = JS_DESTRUCTURE_ITEM.match(item)
                if parsed:
                    yield parsed.group(1), clean(parsed.group(2))


def record(found: dict, name: str, default, relative_file: str) -> None:
    if not ENV_NAME.match(name):
        return
    info = found.setdefault(name, {"defaults": [], "files": [], "synthetic": False})
    if relative_file not in info["files"]:
        info["files"].append(relative_file)
    if default is not None and default not in info["defaults"]:
        info["defaults"].append(default)


def scan(root: Path) -> dict:
    found: dict = {}
    for path in iter_files(root):
        group = SUFFIX_GROUP[path.suffix.lower()]
        relative = path.relative_to(root).as_posix()
        for name, default in extract(group, read_text(path)):
            record(found, name, default, relative)
    return found


def add_postgres_vars(found: dict) -> None:
    has_db = any(n.startswith(("DB_", "POSTGRES_")) or n == "DATABASE_URL" for n in found)
    if not has_db:
        return
    for extra in ("POSTGRES_USER", "POSTGRES_PASSWORD", "POSTGRES_DB"):
        found.setdefault(extra, {"defaults": [], "files": [], "synthetic": True})


def resolve(name: str, info: dict) -> str:
    if name in KNOWN:
        return KNOWN[name]
    if SECRET.search(name):
        return "change_me"
    if info["defaults"]:
        return info["defaults"][0]
    return ""


def category(name: str) -> str:
    if name.startswith(DB_PREFIXES):
        return SECTIONS[1]
    if SECRET.search(name):
        return SECTIONS[2]
    return SECTIONS[0]


def build_env_file(found: dict):
    values = {name: resolve(name, info) for name, info in found.items()}
    grouped = {section: [] for section in SECTIONS}
    for name in sorted(values):
        grouped[category(name)].append(name)

    lines = [
        "# Local development defaults. Safe placeholders only - never put real secrets here.",
        "# Usage: copy this file to .env, then edit the values you need.",
    ]
    for section in SECTIONS:
        if grouped[section]:
            lines.append("")
            lines.append(f"# {section}")
            lines.extend(f"{name}={values[name]}" for name in grouped[section])
    return "\n".join(lines) + "\n", values


def build_report(found: dict, values: dict) -> list:
    report = []
    for name in sorted(found):
        info = found[name]
        report.append(
            {
                "name": name,
                "required": not info["defaults"] and not info["synthetic"],
                "added_by_tool": info["synthetic"],
                "defaults_in_code": info["defaults"],
                "files": info["files"],
                "value_written": values[name],
            }
        )
    return report


def print_table(report: list) -> None:
    print(f"{'NAME':<22}{'STATUS':<10}{'FILES':<7}VALUE WRITTEN")
    for row in report:
        if row["added_by_tool"]:
            status = "added"
        elif row["required"]:
            status = "required"
        else:
            status = "optional"
        value = row["value_written"] or "(empty)"
        print(f"{row['name']:<22}{status:<10}{len(row['files']):<7}{value}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Collect environment variables and write .env.example.")
    parser.add_argument("path", nargs="?", default=".", help="codebase folder to scan")
    parser.add_argument("--output", help="where to write .env.example (default: <path>/.env.example)")
    parser.add_argument("--force", action="store_true", help="overwrite an existing file")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    args = parser.parse_args()

    root = Path(args.path).resolve()
    if not root.is_dir():
        print(f"error: {root} is not a directory", file=sys.stderr)
        return 1

    found = scan(root)
    if not found:
        print("error: no environment variables found", file=sys.stderr)
        return 2

    add_postgres_vars(found)
    content, values = build_env_file(found)

    output = Path(args.output) if args.output else root / ".env.example"
    if output.exists() and not args.force:
        print(f"error: {output} already exists, use --force to overwrite", file=sys.stderr)
        return 3
    output.write_text(content, encoding="utf-8", newline="\n")

    report = build_report(found, values)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print_table(report)
        print(f"\nwrote {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())