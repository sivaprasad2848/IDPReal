
import argparse
import json
import re
from pathlib import Path
from detector.dependency_analyzer import (
    analyze_dependencies,
    generate_service_mapping
)

from repository.repository_manager import clone_repository
from detector.scanner import scan_repository
from generators.dockerfile_generator import generate_dockerfile
from generators.compose_generator import generate_compose
from builder.docker_manager import build_and_run


def safe_name(value):

    value = re.sub(
        r"[^a-zA-Z0-9_-]",
        "-",
        value.lower()
    )

    return value[:50].strip("-") or "preview-app"


def main():

    parser = argparse.ArgumentParser(
        description="Self-Service Docker Automation Platform"
    )

    parser.add_argument(
        "repo_url",
        help="Git repository URL"
    )

    parser.add_argument(
        "--branch",
        default=None,
        help="Git branch"
    )

    parser.add_argument(
        "--run",
        action="store_true",
        help="Build image and start container"
    )

    parser.add_argument(
        "--port",
        type=int,
        default=None,
        help="Host port"
    )

    parser.add_argument(
        "--pr",
        type=int,
        default=None,
        help="Pull Request number"
    )

    parser.add_argument(
        "--service-path",
        default=".",
        help="Application directory inside the repository"
    )

    args = parser.parse_args()

    if args.port is not None and not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")

    if args.pr is not None and args.pr < 1:
        parser.error("--pr must be a positive number")

    root = Path(__file__).resolve().parent

    workspace = root / "workspace"
    output = root / "output"

    workspace.mkdir(exist_ok=True)
    output.mkdir(exist_ok=True)

    # STEP 1: IDENTIFY ENVIRONMENT

    if args.pr is not None:

        environment_id = f"pr-{args.pr}"

        # Separate workspace for every PR.
        clone_workspace = workspace / environment_id

        # Deterministic host port for this local prototype.
        host_port = args.port or (8100 + args.pr)

        if not 1 <= host_port <= 65535:
            parser.error("Calculated host port is outside valid range.")

    else:

        environment_id = None
        clone_workspace = workspace
        host_port = args.port

    clone_workspace.mkdir(parents=True, exist_ok=True)

    print("\n================================")
    print("SELF-SERVICE DOCKER AUTOMATION")
    print("================================")

    # STEP 2: CLONE REPOSITORY

    print("\n[1] CLONING GIT REPOSITORY")

    repo_path, repo_name = clone_repository(
        args.repo_url,
        clone_workspace,
        args.branch
    )

    # STEP 3: SELECT APPLICATION DIRECTORY

    repo_path = Path(repo_path).resolve()

    service_path = (repo_path / args.service_path).resolve()

    if not service_path.is_relative_to(repo_path):
        raise ValueError(
            "Service path must remain inside the cloned repository."
        )

    if not service_path.is_dir():
        raise NotADirectoryError(service_path)

    # STEP 4: SCAN APPLICATION

    print("\n[2] SCANNING APPLICATION")

    project = scan_repository(service_path)
    # STEP 3A: ANALYZE DEPENDENCIES AND EXTERNAL SERVICES

    print("\n[2A] ANALYZING DEPENDENCIES")

    project = analyze_dependencies(
        service_path,
        project
    )

    print("Application image:", project.get("application_image"))
    print("External services:", project.get("external_services"))
    print("Required build tools:", project.get("required_build_tools"))

    project["project_name"] = safe_name(repo_name)
    project["repository_url"] = args.repo_url
    project["branch"] = args.branch or "default"

    if environment_id is None:
        environment_id = project["project_name"]

    project["environment_id"] = safe_name(environment_id)
    project["pull_request"] = args.pr

    if host_port is not None:
        project["host_port"] = host_port

    # STEP 5: GENERATE DOCKERFILE

    print("\n[3] GENERATING DOCKERFILE")

    dockerfile_path = generate_dockerfile(
        project,
        service_path
    )

    print("Dockerfile:", dockerfile_path)

    # Application port is assigned by Dockerfile generator.
    if "application_port" not in project:
        raise ValueError(
            "Dockerfile generator did not assign application_port."
        )
    # GENERATE SERVICE MAPPING DOCUMENT

    print("\n[3A] GENERATING SERVICE MAPPING")

    mapping_path = generate_service_mapping(
        project,
        service_path
    )

    print("Service mapping:", mapping_path)

    # Use application port as the default host port
    # for ordinary deployments.
    if "host_port" not in project:
        project["host_port"] = project["application_port"]

    # STEP 6: GENERATE COMPOSE

    print("\n[4] GENERATING DOCKER COMPOSE")

    compose_path = generate_compose(
        project,
        service_path
    )

    print("Compose:", compose_path)

    # STEP 7: SAVE ENVIRONMENT METADATA

    metadata_path = output / f"{project['environment_id']}.json"

    metadata_path.write_text(
        json.dumps(project, indent=4),
        encoding="utf-8"
    )

    print("\n[5] PROJECT METADATA")

    print("Environment:", project["environment_id"])
    print("Project:", project["project_name"])
    print("Pull Request:", project["pull_request"])
    print("Application port:", project["application_port"])
    print("Host port:", project["host_port"])

    print("Metadata saved:", metadata_path)

    # STEP 8: BUILD AND RUN

    if args.run:

        print("\n[6] BUILDING AND RUNNING APPLICATION")

        success = build_and_run(
            project,
            service_path
        )

        if not success:
            raise RuntimeError(
                "Application deployment or health check failed."
            )

    else:

        print("\nConfiguration generation completed.")

        print("Use --run to build the image and start the container.")


if __name__ == "__main__":
    main()
