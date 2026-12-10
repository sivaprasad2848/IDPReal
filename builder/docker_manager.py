
import subprocess
import time
import urllib.request
import urllib.error


def run_command(command, cwd):
    result = subprocess.run(
        command,
        cwd=cwd,
        capture_output=True,
        text=True
    )

    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        raise RuntimeError("Docker command failed")

    return result.stdout


def build_and_run(project, repo_path):

    environment_id = project["environment_id"]
    host_port = project["host_port"]

    compose_project = environment_id.replace("_", "-")

    print(f"\nBuilding environment: {environment_id}")

    run_command(
        [
            "docker", "compose",
            "-p", compose_project,
            "build"
        ],
        repo_path
    )

    print("Build completed.")

    run_command(
        [
            "docker", "compose",
            "-p", compose_project,
            "up", "-d"
        ],
        repo_path
    )

    print("Container started.")

    url = f"http://localhost:{host_port}"

    print(f"Checking application: {url}")

    for attempt in range(15):
        try:
            with urllib.request.urlopen(url, timeout=3) as response:
                if response.status == 200:
                    print("Application responded successfully.")
                    print(f"\nPreview URL: {url}")
                    return True

        except (urllib.error.URLError, TimeoutError):
            time.sleep(2)

    print("Application health check failed.")

    logs = subprocess.run(
        [
            "docker", "compose",
            "-p", compose_project,
            "logs", "--tail=50"
        ],
        cwd=repo_path,
        capture_output=True,
        text=True
    )

    print(logs.stdout)
    print(logs.stderr)

    return False


def stop_environment(project, repo_path):

    environment_id = project["environment_id"]
    compose_project = environment_id.replace("_", "-")

    print(f"Stopping environment: {environment_id}")

    run_command(
        [
            "docker", "compose",
            "-p", compose_project,
            "down"
        ],
        repo_path
    )

    print(f"Environment {environment_id} removed.")
