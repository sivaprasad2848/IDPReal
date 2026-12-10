
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse


def clone_repository(repo_url, workspace, branch=None):

    parsed = urlparse(repo_url)

    if parsed.scheme not in ("https", "http", "ssh") or not parsed.netloc:
        raise ValueError("Invalid Git repository URL")

    workspace = Path(workspace)
    workspace.mkdir(parents=True, exist_ok=True)

    repo_name = parsed.path.rstrip("/").split("/")[-1]

    if repo_name.endswith(".git"):
        repo_name = repo_name[:-4]

    repo_name = re.sub(r"[^a-zA-Z0-9_.-]", "-", repo_name)

    destination = workspace / repo_name

    if destination.exists():
        if not (destination / ".git").exists():
            raise RuntimeError(
                f"Destination already exists and is not a Git repository: {destination}"
            )

        subprocess.run(
            ["git", "-C", str(destination), "fetch", "--all", "--prune"],
            check=True
        )

        if branch:
            subprocess.run(
                ["git", "-C", str(destination), "checkout", branch],
                check=True
            )
            subprocess.run(
                ["git", "-C", str(destination), "pull", "--ff-only", "origin", branch],
                check=True
            )

    else:
        command = ["git", "clone", "--depth", "1"]

        if branch:
            command.extend(["--branch", branch])

        command.extend([repo_url, str(destination)])

        subprocess.run(command, check=True)

    print(f"\nRepository cloned successfully: {destination}")

    return destination, repo_name
