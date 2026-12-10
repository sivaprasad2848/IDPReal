
import json
import re
from pathlib import Path

IGNORED_DIRS = {
    ".git", "node_modules", ".venv", "venv",
    "__pycache__", "dist", "build", "target"
}

MANIFESTS = {
    "Python": [
        "requirements.txt", "pyproject.toml",
        "Pipfile", "setup.py"
    ],
    "Node.js": ["package.json"],
    "Java": ["pom.xml", "build.gradle", "build.gradle.kts"],
    "Go": ["go.mod"],
    "Static HTML": ["index.html"]
}

SOURCE_EXTENSIONS = {
    ".py": "Python",
    ".js": "Node.js",
    ".mjs": "Node.js",
    ".cjs": "Node.js",
    ".ts": "Node.js",
    ".jsx": "Node.js",
    ".tsx": "Node.js",
    ".java": "Java",
    ".go": "Go",
    ".html": "Static HTML"
}


def read_file(path):
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def scan_repository(repo_path):

    repo = Path(repo_path).resolve()

    if not repo.is_dir():
        raise NotADirectoryError(repo)

    manifests = {language: [] for language in MANIFESTS}
    source_counts = {}

    for path in repo.rglob("*"):

        if not path.is_file():
            continue

        relative = path.relative_to(repo)

        if any(part in IGNORED_DIRS for part in relative.parts):
            continue

        for language, names in MANIFESTS.items():
            if path.name in names:
                manifests[language].append(str(relative))

        language = SOURCE_EXTENSIONS.get(path.suffix.lower())

        if language:
            source_counts[language] = source_counts.get(language, 0) + 1

    languages = []

    for language in MANIFESTS:
        if manifests[language] or source_counts.get(language, 0):
            languages.append(language)

    versions = {}
    frameworks = {}

    # Python
    if "Python" in languages:

        version = None
        evidence = None

        for filename in [".python-version", "runtime.txt"]:

            path = repo / filename

            if path.exists():
                match = re.search(
                    r"\d+\.\d+(?:\.\d+)?",
                    read_file(path)
                )

                if match:
                    version = match.group()
                    evidence = filename
                    break

        if not version and (repo / "pyproject.toml").exists():

            match = re.search(
                r"requires-python\s*=\s*['\"]([^'\"]+)",
                read_file(repo / "pyproject.toml")
            )

            if match:
                version = match.group(1)
                evidence = "pyproject.toml"

        versions["Python"] = {
            "version": version,
            "evidence": evidence,
            "status": "detected" if version else "not_declared"
        }

        requirements = read_file(repo / "requirements.txt").lower()

        if (repo / "manage.py").exists() or "django" in requirements:
            frameworks["Python"] = "Django"
        elif "fastapi" in requirements:
            frameworks["Python"] = "FastAPI"
        elif "flask" in requirements:
            frameworks["Python"] = "Flask"
        else:
            frameworks["Python"] = "Unknown"

    # Node.js
    if "Node.js" in languages:

        version = None
        evidence = None

        for filename in [".nvmrc", ".node-version"]:

            path = repo / filename

            if path.exists():
                version = read_file(path).strip().lstrip("v")
                evidence = filename
                break

        package = {}

        if (repo / "package.json").exists():
            package = json.loads(read_file(repo / "package.json"))

        if not version:
            version = package.get("engines", {}).get("node")
            if version:
                evidence = "package.json"

        versions["Node.js"] = {
            "version": version,
            "evidence": evidence,
            "status": "detected" if version else "not_declared"
        }

        dependencies = {
            **package.get("dependencies", {}),
            **package.get("devDependencies", {})
        }

        if "next" in dependencies:
            frameworks["Node.js"] = "Next.js"
        elif "express" in dependencies:
            frameworks["Node.js"] = "Express"
        elif "react" in dependencies:
            frameworks["Node.js"] = "React"
        else:
            frameworks["Node.js"] = "Node.js"

    # Go
    if "Go" in languages:

        content = read_file(repo / "go.mod")

        match = re.search(
            r"(?m)^go\s+(\d+\.\d+(?:\.\d+)?)",
            content
        )

        version = match.group(1) if match else None

        versions["Go"] = {
            "version": version,
            "evidence": "go.mod" if version else None,
            "status": "detected" if version else "not_declared"
        }

        frameworks["Go"] = "Go"

    # Java
    if "Java" in languages:

        version = None
        evidence = None

        for filename in ["pom.xml", "build.gradle", "build.gradle.kts"]:

            content = read_file(repo / filename)

            patterns = [
                r"<java.version>\s*([^<]+)",
                r"<maven.compiler.release>\s*([^<]+)",
                r"<maven.compiler.source>\s*([^<]+)",
                r"sourceCompatibility\s*=\s*['\"]?(\d+)"
            ]

            for pattern in patterns:

                match = re.search(pattern, content)

                if match:
                    version = match.group(1).strip()
                    evidence = filename
                    break

            if version:
                break

        versions["Java"] = {
            "version": version,
            "evidence": evidence,
            "status": "detected" if version else "not_declared"
        }

        frameworks["Java"] = "Java"

    # Static HTML
    if "Static HTML" in languages:

        frameworks["Static HTML"] = "Nginx"

        versions["Static HTML"] = {
            "version": None,
            "evidence": "index.html",
            "status": "not_required"
        }

    # Dependencies
    dependencies = {}

    for language, files in manifests.items():

        for filename in files:

            path = repo / filename
            content = read_file(path)

            if path.name == "requirements.txt":

                dependencies[filename] = [
                    line.strip()
                    for line in content.splitlines()
                    if line.strip()
                    and not line.strip().startswith(("#", "-"))
                ]

            elif path.name == "package.json":

                package = json.loads(content)

                dependencies[filename] = {
                    "dependencies": package.get("dependencies", {}),
                    "devDependencies": package.get("devDependencies", {}),
                    "scripts": package.get("scripts", {})
                }

            else:
                dependencies[filename] = {
                    "manifest_present": True
                }

    return {
        "repository_path": str(repo),
        "languages": languages,
        "primary_language": (
            languages[0] if len(languages) == 1 else None
        ),
        "runtime_versions": versions,
        "frameworks": frameworks,
        "manifest_files": manifests,
        "source_file_counts": source_counts,
        "dependencies": dependencies,
        "status": "analysis_complete"
    }
