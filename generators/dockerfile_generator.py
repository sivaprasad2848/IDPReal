
import json
from pathlib import Path


def get_runtime_version(project, language, default):
    """
    Get the detected runtime version.
    Fall back to a safe default when no version is detected.
    """
    runtime_versions = project.get("runtime_versions", {})
    language_info = runtime_versions.get(language, {})

    if isinstance(language_info, dict):
        version = language_info.get("version")
    else:
        version = language_info

    if not version:
        return default

    # Remove common version constraint characters.
    version = str(version).strip()

    for prefix in ("==", ">=", "<=", "~=", "^", "v"):
        if version.startswith(prefix):
            version = version[len(prefix):]

    # Docker image tags should not contain Python package constraints.
    version = version.split(",")[0].strip()

    return version or default


def generate_dockerfile(project, repo_path):
    """
    Generate a Dockerfile based on repository analysis.

    Supported:
        Python
        Node.js
        Java
        Go
        Static HTML

    Returns:
        Path to the generated Dockerfile.
    """

    repo = Path(repo_path).resolve()

    if not repo.exists() or not repo.is_dir():
        raise ValueError(f"Repository directory not found: {repo}")

    language = project.get("primary_language")

    if not language:
        raise ValueError(
            "Primary language was not detected. "
            "Cannot generate Dockerfile."
        )

    content = ""

    # --------------------------------------------------
    # PYTHON
    # --------------------------------------------------

    # --------------------------------------------------
    # PYTHON
    # --------------------------------------------------

    if language == "Python":

        version = get_runtime_version(
            project, "Python", "3.12"
        )

        requirements = repo / "requirements.txt"

        if not requirements.exists():
            raise ValueError(
                "Python application requires requirements.txt."
            )

        framework = project.get("frameworks", {}).get("Python")

        if framework == "Django":
            port = 8000
            command = (
                'CMD ["python", "manage.py", "runserver", '
                '"0.0.0.0:8000"]'
            )

        elif framework == "Flask":
            port = 5000
            command = 'CMD ["python", "app.py"]'

        elif framework == "FastAPI":
            port = 8000
            command = (
                'CMD ["uvicorn", "main:app", '
                '"--host", "0.0.0.0", '
                '"--port", "8000"]'
            )

        else:
            raise ValueError(
                f"Unsupported Python framework: {framework}"
            )

        # Read required system packages from dependency analysis.
        detected_tools = set(
            project.get("required_build_tools", [])
        )

        # Allow only known package names.
        allowed_build_tools = {
            "build-essential",
            "libpq-dev",
            "default-libmysqlclient-dev"
        }



        build_tools = sorted(
            detected_tools.intersection(allowed_build_tools)
        )

        runtime_tools = []

        if "libpq-dev" in build_tools:
            runtime_tools.append("libpq5")

        if "default-libmysqlclient-dev" in build_tools:
            runtime_tools.append("libmariadb3")

        builder_install = ""

        if build_tools:
            packages = " ".join(build_tools)

            builder_install = f"""
RUN apt-get update && apt-get install -y --no-install-recommends \
    {packages} \
    && rm -rf /var/lib/apt/lists/*
"""

        runtime_install = ""

        if runtime_tools:
            packages = " ".join(runtime_tools)

            runtime_install = f"""
RUN apt-get update && apt-get install -y --no-install-recommends \
    {packages} \
    && rm -rf /var/lib/apt/lists/*
"""

        content = f"""
FROM python:{version}-slim AS builder

WORKDIR /app

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"

{builder_install}

RUN python -m venv /opt/venv

COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt


FROM python:{version}-slim

WORKDIR /app

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

{runtime_install}

COPY --from=builder /opt/venv /opt/venv

COPY . .

EXPOSE {port}

{command}

"""


    # --------------------------------------------------
    # NODE.JS
    # --------------------------------------------------

    elif language == "Node.js":

        package_path = repo / "package.json"

        if not package_path.exists():
            raise ValueError(
                "Node.js application requires package.json."
            )

        package = json.loads(
            package_path.read_text(encoding="utf-8")
        )

        if not package.get("scripts", {}).get("start"):
            raise ValueError(
                "package.json must define a start script."
            )

        version = get_runtime_version(
            project, "Node.js", "22"
        )

        port = 3000

        if package.get("scripts", {}).get("start"):
            content = f"""
FROM node:{version}-alpine

WORKDIR /app

COPY package*.json ./

RUN if [ -f package-lock.json ]; then npm ci; else npm install; fi

COPY . .

ENV NODE_ENV=production

EXPOSE {port}

CMD ["npm", "start"]
"""

    # --------------------------------------------------
    # JAVA
    # --------------------------------------------------

    elif language == "Java":

        version = get_runtime_version(
            project, "Java", "21"
        )

        port = 8080

        if (repo / "pom.xml").exists():

            content = f"""
FROM maven:3.9-eclipse-temurin-{version} AS builder

WORKDIR /app

COPY pom.xml .

COPY src ./src

RUN mvn -B -DskipTests package

FROM eclipse-temurin:{version}-jre

WORKDIR /app

COPY --from=builder /app/target/*.jar app.jar

EXPOSE {port}

CMD ["java", "-jar", "app.jar"]
"""

        elif (repo / "gradlew").exists():

            content = f"""
FROM eclipse-temurin:{version}-jdk AS builder

WORKDIR /app

COPY . .

RUN chmod +x gradlew && ./gradlew build -x test

FROM eclipse-temurin:{version}-jre

WORKDIR /app

COPY --from=builder /app/build/libs/*.jar app.jar

EXPOSE {port}

CMD ["java", "-jar", "app.jar"]
"""

        else:
            raise ValueError(
                "Java application requires pom.xml or gradlew."
            )

    # --------------------------------------------------
    # GO
    # --------------------------------------------------

    elif language == "Go":

        if not (repo / "go.mod").exists():
            raise ValueError(
                "Go application requires go.mod."
            )

        version = get_runtime_version(
            project, "Go", "1.24"
        )

        port = 8080

        content = f"""
FROM golang:{version}-alpine AS builder

WORKDIR /app

COPY go.mod go.sum* ./

RUN go mod download

COPY . .

RUN CGO_ENABLED=0 GOOS=linux go build -o server .

FROM alpine:3.21

WORKDIR /app

COPY --from=builder /app/server .

EXPOSE {port}

CMD ["./server"]
"""

    # --------------------------------------------------
    # STATIC HTML
    # --------------------------------------------------

    elif language == "Static HTML":

        if not (repo / "index.html").exists():
            raise ValueError(
                "Static HTML application requires index.html."
            )

        port = 80

        content = """
FROM nginx:alpine

COPY index.html /usr/share/nginx/html/index.html

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
"""

    # --------------------------------------------------
    # UNSUPPORTED LANGUAGE
    # --------------------------------------------------

    else:

        raise ValueError(
            f"Unsupported language: {language}"
        )

    # --------------------------------------------------
    # WRITE DOCKERFILE
    # --------------------------------------------------

    dockerfile_path = repo / "Dockerfile"

    dockerfile_path.write_text(
        content.strip() + "\n",
        encoding="utf-8"
    )

    # Store the internal application port for Docker Compose.
    project["application_port"] = port

    print(f"Dockerfile generated successfully: {dockerfile_path}")
    print(f"Application port: {port}")

    return dockerfile_path
