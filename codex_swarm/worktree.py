"""Git worktree helpers for isolated parallel Codex workers on Windows."""

from __future__ import annotations

import subprocess
from pathlib import Path


def _run_git(repo_root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo_root), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def is_git_repo(path: Path) -> bool:
    if not path.exists():
        return False
    res = _run_git(path, "rev-parse", "--is-inside-work-tree")
    return res.returncode == 0 and res.stdout.strip().lower() == "true"


def get_git_toplevel(path: Path) -> Path:
    res = _run_git(path, "rev-parse", "--show-toplevel")
    if res.returncode != 0:
        raise RuntimeError(
            f"Path '{path}' is not inside a Git repository: {res.stderr.strip()}"
        )
    return Path(res.stdout.strip())


def _ensure_exclude_entry(repo_root: Path, entry: str = ".swarm-worktrees/") -> None:
    res = _run_git(repo_root, "rev-parse", "--git-dir")
    if res.returncode != 0:
        return
    git_dir = Path(res.stdout.strip())
    if not git_dir.is_absolute():
        git_dir = repo_root / git_dir
    exclude_file = git_dir / "info" / "exclude"
    exclude_file.parent.mkdir(parents=True, exist_ok=True)
    existing = exclude_file.read_text(encoding="utf-8") if exclude_file.exists() else ""
    lines = [ln.strip() for ln in existing.splitlines()]
    if entry not in lines:
        prefix = "" if (not existing or existing.endswith("\n")) else "\n"
        with exclude_file.open("a", encoding="utf-8") as fh:
            fh.write(f"{prefix}{entry}\n")


def ensure_worktree(repo_root: Path, swarm_id: str, worker_name: str) -> tuple[Path, str]:
    """Create (or reuse) an isolated git worktree + branch for a swarm worker."""
    top = get_git_toplevel(repo_root)
    _ensure_exclude_entry(top, ".swarm-worktrees/")

    short_id = swarm_id[:8]
    wt_dir = top / ".swarm-worktrees" / short_id / worker_name
    branch = f"swarm/{short_id}/{worker_name}"

    if wt_dir.exists() and is_git_repo(wt_dir):
        return wt_dir, branch

    wt_dir.parent.mkdir(parents=True, exist_ok=True)

    # Check if branch already exists
    br_check = _run_git(top, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}")
    if br_check.returncode == 0:
        res = _run_git(top, "worktree", "add", str(wt_dir), branch)
    else:
        res = _run_git(top, "worktree", "add", "-b", branch, str(wt_dir))

    if res.returncode != 0:
        raise RuntimeError(
            f"Failed to create git worktree at {wt_dir} ({branch}): {res.stderr.strip() or res.stdout.strip()}"
        )
    return wt_dir, branch


def remove_worktree(
    repo_root: Path,
    wt_dir: Path,
    *,
    delete_branch: bool = False,
    branch: str | None = None,
) -> None:
    """Remove a worker git worktree and optionally delete its branch."""
    if not is_git_repo(repo_root):
        return
    top = get_git_toplevel(repo_root)
    if wt_dir.exists():
        res = _run_git(top, "worktree", "remove", "--force", str(wt_dir))
        if res.returncode != 0:
            raise RuntimeError(
                f"git worktree remove failed for {wt_dir}: {res.stderr.strip()}"
            )
    _run_git(top, "worktree", "prune")
    if delete_branch and branch:
        _run_git(top, "branch", "-D", branch)
