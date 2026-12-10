
import json
import re
from pathlib import Path

from detector.service_catalog import detect_services

def normalize_package(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def read_python_dependencies(repo):
    dependencies = {}

    requirements = repo / "requirements.txt"

    if requirements.exists():
        for line in requirements.read_text(
            encoding="utf-8",
            errors="ignore"
        ).splitlines():

            line = line.strip()

            if not line or line.startswith(("#", "-")):
                continue

            match = re.match(
                r"([A-Za-z0-9_.-]+)\s*(.*)",
                line
            )

            if match:
                name = normalize_package(match.group(1))
                dependencies[name] = match.group(2).strip()

    pyproject = repo / "pyproject.toml"

    if pyproject.exists():
        try:
            import tomllib

            data = tomllib.loads(
                pyproject.read_text(encoding="utf-8")
            )

            project_data = data.get("project", {})

            for item in project_data.get("dependencies", []):
                match = re.match(
                    r"([A-Za-z0-9_.-]+)\s*(.*)",
                    item
                )

                if match:
                    name = normalize_package(match.group(1))
                    dependencies[name] = match.group(2).strip()

            poetry = data.get("tool", {}).get("poetry", {})

            for name, version in poetry.get(
                "dependencies", {}
            ).items():

                if name.lower() != "python":
                    dependencies[normalize_package(name)] = str(version)

        except Exception as error:
            print("Warning: Could not parse pyproject.toml:", error)

    return dependencies


def read_node_dependencies(repo):
    package_file = repo / "package.json"

    if not package_file.exists():
        return {}

    try:
        data = json.loads(
            package_file.read_text(encoding="utf-8")
        )

        dependencies = {}

        for section in ("dependencies", "devDependencies"):
            for name, version in data.get(section, {}).items():
                dependencies[normalize_package(name)] = version

        return dependencies

    except (json.JSONDecodeError, OSError) as error:
        print("Warning: Could not parse package.json:", error)
        return {}


def detect_runtime(project, language, default_version):
    versions = project.get("runtime_versions", {})
    details = versions.get(language, {})

    if isinstance(details, dict):
        version = details.get("version")
    else:
        version = details

    if version:
        match = re.search(r"\d+\.\d+", str(version))

        if match:
            return match.group(0), "repository configuration"

    return default_version, "platform default; version not declared"



def analyze_dependencies(repo_path, project):

    repo = Path(repo_path)

    # Step 1: Read application dependencies.
    python_packages = read_python_dependencies(repo)
    node_packages = read_node_dependencies(repo)

    languages = project.get("languages", [])

    build_tools = []

    # Step 2: Detect external services through the Service Catalog.
    services = detect_services(
        python_packages,
        node_packages
    )

    # Step 3: Detect Python runtime and build requirements.
    if "Python" in languages:

        version, evidence = detect_runtime(
            project,
            "Python",
            "3.12"
        )

        project["application_image"] = f"python:{version}-slim"
        project["runtime_evidence"] = evidence

        # Native PostgreSQL driver build requirements.
        if "psycopg2" in python_packages:
            build_tools.extend([
                "build-essential",
                "libpq-dev",
                "libpq5"
            ])

        # Native MySQL driver build requirements.
        if "mysqlclient" in python_packages:
            build_tools.extend([
                "build-essential",
                "default-libmysqlclient-dev"
            ])

    # Step 4: Detect Node.js runtime.
    if "JavaScript" in languages or "Node.js" in languages:

        version, evidence = detect_runtime(
            project,
            "Node.js",
            "22"
        )

        project["application_image"] = (
            f"node:{version}-bookworm-slim"
        )

        project["runtime_evidence"] = evidence

    # Step 5: Detect Java runtime.
    if "Java" in languages:

        version, evidence = detect_runtime(
            project,
            "Java",
            "21"
        )

        project["application_image"] = (
            f"eclipse-temurin:{version}-jre"
        )

        project["runtime_evidence"] = evidence

    # Step 6: Detect Go runtime.
    if "Go" in languages:

        version, evidence = detect_runtime(
            project,
            "Go",
            "1.24"
        )

        project["application_image"] = f"golang:{version}-alpine"
        project["runtime_evidence"] = evidence

    # Step 7: Detect Static HTML.
    if "Static HTML" in languages:

        project["application_image"] = "nginx:alpine"
        project["runtime_evidence"] = "Static HTML application"

    # Step 8: Save analyzed metadata.
    project["python_dependencies"] = python_packages
    project["node_dependencies"] = node_packages
    project["external_services"] = services
    project["required_build_tools"] = sorted(set(build_tools))

    return project



def generate_service_mapping(project, repo_path):

    repo = Path(repo_path)

    docs = repo / "docs"
    docs.mkdir(exist_ok=True)

    lines = [
        "# Service Mapping",
        "",
        "Automatically generated dependency and container mapping.",
        "",
        "## Application",
        "",
        f"- Application: {project.get('project_name', 'application')}",
        f"- Detected languages: {', '.join(project.get('languages', []))}",
        f"- Runtime evidence: {project.get('runtime_evidence', 'Not available')}",
        f"- Official image: `{project.get('application_image', 'Not identified')}`",
        f"- Application port: {project.get('application_port', 'Not identified')}",
        "",
        "## External Services",
        "",
        "| Component | Official image | Default port | Detection evidence |",
        "|---|---|---:|---|"
    ]

    services = project.get("external_services", [])

    if services:
        for service in services:
            lines.append(
                f"| {service['name']} "
                f"| `{service['image']}` "
                f"| {service['port']} "
                f"| {service['reason']} |"
            )
    else:
        lines.append(
            "| None detected | — | — | No supported database/cache dependency detected |"
        )

    lines.extend([
        "",
        "## Required Environment Variables",
        ""
    ])

    if services:
        for service in services:
            if service["environment"]:
                lines.append(f"### {service['name']}")
                lines.append("")

                for variable in service["environment"]:
                    lines.append(f"- `{variable}`")

                lines.append("")
    else:
        lines.append("No external-service variables identified.")
        lines.append("")

    lines.extend([
        "## Operating System Build Tools",
        ""
    ])

    tools = project.get("required_build_tools", [])

    if tools:
        for tool in tools:
            lines.append(f"- `{tool}`")
    else:
        lines.append("No additional OS build tools identified.")

    lines.extend([
        "",
        "## Dependency Inventory",
        "",
        "### Python",
        ""
    ])

    python_packages = project.get("python_dependencies", {})

    if python_packages:
        for name, version in sorted(python_packages.items()):
            lines.append(f"- `{name}` {version}")
    else:
        lines.append("No Python dependencies detected.")

    lines.extend([
        "",
        "### Node.js",
        ""
    ])

    node_packages = project.get("node_dependencies", {})

    if node_packages:
        for name, version in sorted(node_packages.items()):
            lines.append(f"- `{name}` {version}")
    else:
        lines.append("No Node.js dependencies detected.")

    lines.extend([
        "",
        "## Important Notes",
        "",
        "- Image versions shown as defaults must be verified against the application.",
        "- Database versions should be explicitly configured before production use.",
        "- Never commit real passwords, API keys or secrets.",
        "- Build-tool requirements depend on the selected package versions and available wheels.",
        ""
    ])

    mapping_file = docs / "service-mapping.md"

    mapping_file.write_text(
        "\n".join(lines),
        encoding="utf-8"
    )

    return mapping_file
