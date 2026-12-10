
import json
import re
from pathlib import Path


def safe_name(value):
    """Convert a value into a Docker Compose-safe name."""
    name = re.sub(r"[^a-z0-9_-]", "-", str(value).lower())
    name = re.sub(r"-+", "-", name).strip("-_")

    if not name:
        raise ValueError("Environment or service name cannot be empty.")

    return name


def yaml_value(value):
    """Quote a value safely using JSON string syntax (valid YAML)."""
    return json.dumps(str(value))


def generate_env_example(external_services, repo):
    """Generate an environment-variable template from the service catalog."""
    variables = {}

    for service in external_services:
        container_env = service.get("container_environment", {})

        for variable in container_env:
            if variable not in variables:
                variables[variable] = "change-me"

    if not variables:
        return

    env_lines = [
        "# Copy this file to .env and update the values.",
        "# Never commit your real .env file.",
        ""
    ]

    for variable, default in variables.items():
        env_lines.append(f"{variable}={default}")

    env_path = repo / ".env.example"

    # Preserve an existing template rather than overwriting user changes.
    if not env_path.exists():
        env_path.write_text(
            "\n".join(env_lines) + "\n",
            encoding="utf-8"
        )


def generate_compose(project, repo_path):

    repo = Path(repo_path)

    # 1. Generate a unique environment name.
    environment_id = project.get(
        "environment_id",
        project["project_name"]
    )

    name = safe_name(environment_id)

    port = project["application_port"]
    host_port = project.get("host_port", port)

    external_services = project.get("external_services", [])

    # 2. Collect application environment variables and dependencies.
    app_environment = {}
    dependencies = []
    generated_services = []
    volumes = []

    used_service_names = set()

    for service in external_services:

        service_key = service.get(
            "key",
            service.get("name", "service")
        )

        service_name = safe_name(
            service.get("service_name", service_key)
        )

        if service_name in used_service_names:
            raise ValueError(
                f"Duplicate Compose service name: {service_name}"
            )

        used_service_names.add(service_name)

        image = service.get("image")

        if not image:
            raise ValueError(
                f"Missing image for service: {service_name}"
            )

        # Application connection settings.
        for variable, value in service.get(
            "app_environment", {}
        ).items():

            if (
                variable in app_environment
                and app_environment[variable] != value
            ):
                raise ValueError(
                    f"Conflicting application environment variable: "
                    f"{variable}. Multiple services define different values."
                )

            app_environment[variable] = value

        dependencies.append(service_name)

        # Build the external service definition.
        service_lines = [
            "",
            f"  {service_name}:",
            f"    image: {yaml_value(image)}",
            "    restart: unless-stopped"
        ]

        # Container environment variables.
        container_environment = service.get(
            "container_environment", {}
        )

        if container_environment:
            service_lines.append("    environment:")

            for variable, value in container_environment.items():
                service_lines.append(
                    f"      {variable}: {yaml_value(value)}"
                )

        # Persistent storage, if required.
        volume_path = service.get("volume")

        if volume_path:
            volume_name = safe_name(
                f"{name}_{service_key}_data"
            )

            service_lines.extend([
                "    volumes:",
                f"      - {volume_name}:{volume_path}"
            ])

            volumes.append(volume_name)

        # Health check, if provided by the catalog.
        healthcheck = service.get("healthcheck")

        if healthcheck:
            service_lines.extend([
                "    healthcheck:",
                f"      test: {json.dumps(healthcheck)}",
                "      interval: 5s",
                "      timeout: 3s",
                "      retries: 10"
            ])

        generated_services.extend(service_lines)

    # 3. Generate the environment template.
    generate_env_example(external_services, repo)

    # 4. Generate the application service.
    lines = [
        "services:",
        "  app:",
        "    build:",
        "      context: .",
        "      dockerfile: Dockerfile",
        f"    image: {yaml_value(name + ':local')}",
        "    ports:",
        f"      - {yaml_value(str(host_port) + ':' + str(port))}",
        "    restart: unless-stopped"
    ]

    if app_environment:
        lines.append("    environment:")

        for variable, value in app_environment.items():
            lines.append(
                f"      {variable}: {yaml_value(value)}"
            )

    # 5. Start the app only after dependencies are healthy.
    if dependencies:
        lines.append("    depends_on:")

        for dependency in dependencies:
            lines.extend([
                f"      {dependency}:",
                "        condition: service_healthy"
            ])

    # 6. Add all detected external services.
    lines.extend(generated_services)

    # 7. Declare named volumes.
    if volumes:
        lines.extend([
            "",
            "volumes:"
        ])

        for volume in volumes:
            lines.append(f"  {volume}:")

    content = "\n".join(lines) + "\n"

    compose_path = repo / "docker-compose.yml"

    compose_path.write_text(
        content,
        encoding="utf-8"
    )

    # 8. Generate Docker build exclusions.
    dockerignore = """
.git
.gitignore
__pycache__
*.pyc
.venv
venv
node_modules
.env
.env.*
!.env.example
workspace
output
"""

    dockerignore_path = repo / ".dockerignore"

    if not dockerignore_path.exists():
        dockerignore_path.write_text(
            dockerignore.strip() + "\n",
            encoding="utf-8"
        )


    # 9. Update project metadata.
    project["environment_id"] = name
    project["host_port"] = host_port
    project["compose_generated"] = True

    project["enabled_services"] = [
        service.get("name")
        for service in external_services
    ]

    project["external_service_count"] = len(external_services)

    # Backward compatibility for existing tests and modules.
    detected_keys = {
        str(service.get("key", service.get("name", ""))).lower()
        for service in external_services
    }

    detected_names = {
        str(service.get("name", "")).lower()
        for service in external_services
    }

    project["postgres_enabled"] = (
        "postgresql" in detected_keys
        or "postgresql" in detected_names
    )

    project["redis_enabled"] = (
        "redis" in detected_keys
        or "redis" in detected_names
    )

    return compose_path
