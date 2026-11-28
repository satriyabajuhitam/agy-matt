"""
scripts/agy_matt/updater.py

Zero-dependency Python 3 stdlib Atomic Per-Project Self-Update Engine for agy-matt.
Implements workspace-scoped target resolution with Authoring-Root Self-Overwrite Guard
and Global Install Prohibition, 4-tier GitHub download cascade with bounded timeouts,
safe tar archive extraction, strict 11-asset runtime validation, cache sanitization,
executable permission enforcement, legacy symlink migration, Git submodule rejection,
and atomic sibling swap with automatic rollback on mid-flight IO failures.
"""

from __future__ import annotations

from dataclasses import dataclass
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import socket
import subprocess
import tarfile
import tempfile
import time
from typing import IO
import urllib.error
import urllib.parse
import urllib.request

from . import PLUGIN_ROOT

CANONICAL_RUNTIME_ASSETS: tuple[str, ...] = (
    "plugin.json",
    "hooks.json",
    "icon.png",
    "README.md",
    "skills",
    "agents",
    "rules",
    "scripts",
    "hooks",
    "templates",
    "schemas",
)
DEFAULT_REPO: str = "satriyabajuhitam/agy-matt"
DEFAULT_BRANCH: str = "main"
DEFAULT_BASE_URL: str = "https://github.com"

_AUTHORING_ARTIFACTS: frozenset[str] = frozenset(
    {
        ".git",
        "evals",
        "tests",
        "docs",
        ".scratch",
        ".agents",
        "PROJECT_STATE.md",
        "ARCHITECTURE.md",
        "CODING_STANDARDS.md",
        "GLOSSARY.md",
    }
)
_CACHE_DIR_NAMES: frozenset[str] = frozenset({"__pycache__"})
_CACHE_FILE_NAMES: frozenset[str] = frozenset({".DS_Store", "Thumbs.db"})
_CACHE_FILE_SUFFIXES: tuple[str, ...] = (".pyc", ".swp")

_REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]+\Z")
_GITMODULES_PATH_RE = re.compile(
    r"(?im)^\s*path\s*=\s*(?:\./)?\.agents/plugins/agy-matt/?\s*$"
)


class UpdateError(Exception):
    """Base runtime error for agy-matt self-update failures (CLI exit code 1)."""


class UpdateValidationError(UpdateError, ValueError):
    """Raised when update configuration or plugin manifest fails validation (CLI exit code 2)."""


@dataclass(frozen=True, slots=True)
class UpdateConfig:
    """Configuration options controlling atomic per-project self-update execution."""

    root: Path | str | None = None
    repo: str = DEFAULT_REPO
    branch: str = DEFAULT_BRANCH
    base_url: str = DEFAULT_BASE_URL
    release_url: str | None = None
    branch_url: str | None = None
    dry_run: bool = False
    json_output: bool = False
    connect_timeout: int = 10
    max_time: int = 120


@dataclass(frozen=True, slots=True)
class UpdateResult:
    """Structured outcome returned by run_self_update()."""

    workspace_root: Path
    plugin_target: Path
    strategy: str
    dry_run: bool
    migrated_symlink: bool = False
    asset_count: int = len(CANONICAL_RUNTIME_ASSETS)
    assets: tuple[str, ...] = CANONICAL_RUNTIME_ASSETS
    version: str = ""
    skills_count: int = 0
    agents_count: int = 0
    rules_count: int = 0
    purged_artifacts: int = 0

    def to_dict(self) -> dict[str, object]:
        """Serialize update outcome into a JSON-compatible dictionary."""
        return {
            "status": "DRY_RUN_SUCCESS" if self.dry_run else "SUCCESS",
            "workspaceRoot": str(self.workspace_root),
            "pluginTarget": str(self.plugin_target),
            "strategy": self.strategy,
            "dryRun": self.dry_run,
            "migratedSymlink": self.migrated_symlink,
            "assetCount": self.asset_count,
            "assets": list(self.assets),
            "version": self.version,
            "skillsCount": self.skills_count,
            "agentsCount": self.agents_count,
            "rulesCount": self.rules_count,
            "purgedArtifacts": self.purged_artifacts,
        }


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Ensure HTTP redirects cannot downgrade to non-http(s) URL schemes."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib.request.Request | None:
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise UpdateError(
                f"Blocked unsafe redirect to non-http(s) URL scheme: {newurl!r}"
            )
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _validate_repo(repo: str) -> str:
    if not isinstance(repo, str) or not repo or "\x00" in repo:
        raise UpdateValidationError(f"Invalid GitHub repository {repo!r}; expected 'owner/repo'.")
    if not _REPO_RE.fullmatch(repo):
        raise UpdateValidationError(
            f"Malformed --repo {repo!r}; expected 'owner/repo' using [A-Za-z0-9_.-]."
        )
    owner, name = repo.split("/", 1)
    if owner in (".", "..") or name in (".", "..") or ".." in owner or ".." in name:
        raise UpdateValidationError(f"Path traversal segment rejected in --repo {repo!r}.")
    return repo


def _validate_branch(branch: str) -> str:
    if not isinstance(branch, str) or not branch or "\x00" in branch:
        raise UpdateValidationError(f"Invalid branch name {branch!r}.")
    if (
        not _BRANCH_RE.fullmatch(branch)
        or ".." in branch
        or "//" in branch
        or branch.startswith(("/", ".", "-"))
        or branch.endswith(("/", ".", ".lock"))
    ):
        raise UpdateValidationError(
            f"Malformed --branch {branch!r}; traversal and shell metacharacters are forbidden."
        )
    return branch


def _validate_http_url(url: str, *, label: str) -> str:
    if not isinstance(url, str) or not url or "\x00" in url:
        raise UpdateValidationError(f"Invalid {label} URL {url!r}.")
    if any(ch.isspace() for ch in url):
        raise UpdateValidationError(f"Invalid {label} URL {url!r}: whitespace is not allowed.")
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise UpdateValidationError(
            f"Disallowed URL scheme in {label} {url!r}; only 'http://' and 'https://' are permitted."
        )
    return url


def _validate_config(config: UpdateConfig) -> tuple[str, str, str, str | None, str | None]:
    repo = _validate_repo(config.repo)
    branch = _validate_branch(config.branch)
    base_url = _validate_http_url(config.base_url, label="--base-url").rstrip("/")

    raw_release = (
        config.release_url
        if config.release_url is not None
        else (os.environ.get("AGY_MATT_RELEASE_URL") or None)
    )
    raw_branch = (
        config.branch_url
        if config.branch_url is not None
        else (os.environ.get("AGY_MATT_BRANCH_URL") or None)
    )

    release_url = (
        _validate_http_url(raw_release, label="--release-url")
        if raw_release is not None and raw_release != ""
        else None
    )
    branch_url = (
        _validate_http_url(raw_branch, label="--branch-url")
        if raw_branch is not None and raw_branch != ""
        else None
    )

    if config.connect_timeout <= 0 or config.max_time <= 0:
        raise UpdateValidationError(
            "Timeout values connect_timeout and max_time must be positive integers."
        )

    return repo, branch, base_url, release_url, branch_url


def _global_plugins_roots() -> tuple[Path, Path]:
    home_raw = Path(os.path.expanduser("~"))
    lexical = Path(os.path.normpath(str(home_raw / ".gemini" / "config" / "plugins")))
    try:
        resolved = lexical.resolve(strict=False)
    except (OSError, RuntimeError):
        resolved = lexical
    return lexical, resolved


def _is_global_plugin_path(candidate: Path) -> bool:
    global_lex, global_res = _global_plugins_roots()
    cand_lex = Path(os.path.normpath(os.path.abspath(str(candidate))))
    if cand_lex == global_lex or cand_lex.is_relative_to(global_lex):
        return True
    try:
        cand_res = candidate.resolve(strict=False)
    except (OSError, RuntimeError):
        return False
    return (
        cand_res == global_res
        or cand_res.is_relative_to(global_res)
        or cand_res == global_lex
        or cand_res.is_relative_to(global_lex)
    )


def _looks_like_authoring_root(path: Path) -> bool:
    if not path.exists() or path.is_symlink() or not path.is_dir():
        return False
    return (
        (path / "tests").is_dir()
        and (path / "evals").is_dir()
        and (path / "docs").is_dir()
        and (path / "plugin.json").is_file()
    )


def _assert_safe_plugin_target(plugin_target: Path) -> None:
    if _is_global_plugin_path(plugin_target):
        raise UpdateError(
            "Global Install Prohibition: updating or installing inside "
            "'~/.gemini/config/plugins' is retired. Target a workspace-scoped "
            "'<workspace>/.agents/plugins/agy-matt' directory instead."
        )
    if len(plugin_target.parts) < 3 or plugin_target.parts[-3:] != (".agents", "plugins", "agy-matt"):
        raise UpdateError(
            f"Authoring-Root Self-Overwrite Guard: plugin target '{plugin_target}' "
            "must end with '.agents/plugins/agy-matt'."
        )
    if _looks_like_authoring_root(plugin_target):
        raise UpdateError(
            f"Authoring-Root Self-Overwrite Guard: refusing to overwrite authoring root '{plugin_target}'."
        )
    if _looks_like_authoring_root(PLUGIN_ROOT):
        try:
            if plugin_target.resolve(strict=False) == PLUGIN_ROOT.resolve(strict=False):
                raise UpdateError(
                    "Authoring-Root Self-Overwrite Guard: target resolves to the agy-matt authoring root."
                )
        except (OSError, RuntimeError):
            pass


def resolve_plugin_target(
    root: Path | str | None = None,
    *,
    cwd: Path | str | None = None,
) -> Path:
    """
    Resolve the strict workspace-scoped plugin destination '<workspace_root>/.agents/plugins/agy-matt'.
    Enforces Global Install Prohibition, normalizes explicit '.agents/plugins/agy-matt' targets
    without double-nesting, and prevents overwriting the agy-matt authoring repository root.
    """
    base_cwd = Path(cwd) if cwd is not None else Path.cwd()

    if root is not None:
        raw_str = str(root).strip()
        if not raw_str or "\x00" in raw_str:
            raise UpdateValidationError("Target --root path must not be empty.")
        expanded = Path(os.path.expanduser(raw_str))
        abs_cand = expanded if expanded.is_absolute() else (base_cwd / expanded)
        norm_cand = Path(os.path.normpath(str(abs_cand)))

        if _is_global_plugin_path(norm_cand):
            raise UpdateError(
                "Global Install Prohibition: '--root' inside '~/.gemini/config/plugins' is prohibited. "
                "Specify a project workspace root instead."
            )

        if len(norm_cand.parts) >= 3 and norm_cand.parts[-3:] == (".agents", "plugins", "agy-matt"):
            ws_cand = Path(*norm_cand.parts[:-3]) if len(norm_cand.parts) > 3 else Path("/")
        else:
            ws_cand = norm_cand

        if _is_global_plugin_path(ws_cand):
            raise UpdateError(
                "Global Install Prohibition: '--root' inside '~/.gemini/config/plugins' is prohibited."
            )
        if not ws_cand.exists() or not ws_cand.is_dir():
            raise UpdateError(
                f"Target workspace root does not exist or is not a directory: {ws_cand}"
            )
        try:
            workspace_root = ws_cand.resolve()
        except (OSError, RuntimeError) as exc:
            raise UpdateError(f"Failed to resolve workspace root '{ws_cand}': {exc}") from exc
    else:
        if not base_cwd.exists():
            raise UpdateError(f"Working directory does not exist: {base_cwd}")
        start = base_cwd.resolve()
        workspace_root = start

        ancestors = (start, *start.parents)
        found = False
        for parent in ancestors:
            candidate_plugin = parent / ".agents" / "plugins" / "agy-matt"
            if candidate_plugin.is_dir() or candidate_plugin.is_symlink():
                workspace_root = parent
                found = True
                break
        if not found:
            for parent in ancestors:
                scratch = parent / ".scratch"
                if scratch.is_dir() or scratch.is_symlink():
                    workspace_root = parent
                    found = True
                    break
        if not found:
            for parent in ancestors:
                if (parent / ".git").exists():
                    workspace_root = parent
                    break

    plugin_target = workspace_root / ".agents" / "plugins" / "agy-matt"
    _assert_safe_plugin_target(plugin_target)
    return plugin_target


def _check_not_git_submodule(plugin_target: Path) -> None:
    workspace_root = plugin_target.parent.parent.parent
    is_submodule = False
    if not plugin_target.is_symlink():
        git_marker = plugin_target / ".git"
        if git_marker.exists() or git_marker.is_symlink():
            is_submodule = True

    gitmodules = workspace_root / ".gitmodules"
    if not is_submodule and gitmodules.is_file():
        try:
            content = gitmodules.read_text(encoding="utf-8", errors="replace")
        except OSError:
            content = ""
        if _GITMODULES_PATH_RE.search(content):
            is_submodule = True

    if is_submodule:
        raise UpdateError(
            "Detected Git submodule installation at '.agents/plugins/agy-matt'. "
            "Self-update is aborted to preserve submodule state. Run:\n"
            "  git submodule update --remote --merge .agents/plugins/agy-matt"
        )


def _download_url(
    url: str,
    dest_file: Path,
    *,
    connect_timeout: int,
    max_time: int,
) -> bool:
    opener = urllib.request.build_opener(_SafeRedirectHandler())
    req = urllib.request.Request(url, headers={"User-Agent": "agy-matt-updater/1.0"})
    deadline = time.monotonic() + float(max_time)
    try:
        with opener.open(req, timeout=float(min(connect_timeout, max_time))) as resp:
            final_url = resp.geturl()
            final_parsed = urllib.parse.urlparse(final_url)
            if final_parsed.scheme not in ("http", "https") or not final_parsed.netloc:
                raise UpdateError(f"Unsafe final URL scheme after redirect: {final_url!r}")
            with dest_file.open("wb") as out:
                while True:
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError(f"Download exceeded max_time={max_time}s for {url}")
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    out.write(chunk)
        return dest_file.is_file() and dest_file.stat().st_size > 0
    except UpdateError:
        raise
    except urllib.error.HTTPError as exc:
        exc.close()
        return False
    except (
        urllib.error.URLError,
        http.client.HTTPException,
        TimeoutError,
        socket.timeout,
        OSError,
    ):
        return False


def _safe_extract_tar_gz(archive_path: Path, extract_dir: Path) -> None:
    extract_root = extract_dir.resolve()
    try:
        with tarfile.open(archive_path, mode="r:gz") as tf:
            members = tf.getmembers()
            for member in members:
                if "\x00" in member.name or "\x00" in member.linkname:
                    raise UpdateError(
                        f"Unsafe archive member containing NUL byte: {member.name!r}"
                    )
                if member.name.startswith("/") or os.path.isabs(member.name):
                    raise UpdateError(
                        f"Unsafe archive member with absolute path: {member.name!r}"
                    )
                posix_parts = PurePosixPath(member.name).parts
                if ".." in posix_parts or ".." in Path(member.name).parts:
                    raise UpdateError(
                        f"Unsafe archive member with path traversal: {member.name!r}"
                    )

                dest_norm = Path(os.path.normpath(str(extract_root / member.name)))
                if dest_norm != extract_root and not dest_norm.is_relative_to(extract_root):
                    raise UpdateError(
                        f"Archive member escapes staging directory: {member.name!r}"
                    )

                if member.issym():
                    if member.linkname.startswith("/") or os.path.isabs(member.linkname):
                        raise UpdateError(
                            f"Unsafe archive symlink with absolute target: {member.name!r} -> {member.linkname!r}"
                        )
                    link_target = Path(
                        os.path.normpath(str(dest_norm.parent / member.linkname))
                    )
                    if link_target != extract_root and not link_target.is_relative_to(extract_root):
                        raise UpdateError(
                            f"Unsafe archive symlink escaping staging root: {member.name!r} -> {member.linkname!r}"
                        )

                if member.islnk():
                    if (
                        member.linkname.startswith("/")
                        or os.path.isabs(member.linkname)
                        or ".." in PurePosixPath(member.linkname).parts
                    ):
                        raise UpdateError(
                            f"Unsafe archive hardlink escaping staging root: {member.name!r} -> {member.linkname!r}"
                        )
                    hard_target = Path(
                        os.path.normpath(str(extract_root / member.linkname))
                    )
                    if hard_target != extract_root and not hard_target.is_relative_to(extract_root):
                        raise UpdateError(
                            f"Unsafe archive hardlink escaping staging root: {member.name!r} -> {member.linkname!r}"
                        )

                if member.isdev() or member.isfifo():
                    raise UpdateError(
                        f"Unsafe special file member in archive: {member.name!r}"
                    )

            tf.extractall(path=extract_root, members=members, filter="data")
    except UpdateError:
        raise
    except (tarfile.TarError, EOFError, OSError) as exc:
        raise UpdateError(f"Failed to extract plugin archive '{archive_path}': {exc}") from exc


def _locate_unpacked_root(extract_dir: Path) -> Path:
    if (extract_dir / "plugin.json").exists() or (extract_dir / "plugin.json").is_symlink():
        return extract_dir
    top_dirs = [p for p in extract_dir.iterdir() if p.is_dir() and not p.is_symlink()]
    if len(top_dirs) == 1:
        return top_dirs[0]
    return extract_dir


def _copy_unpacked_to_staging(unpacked_root: Path, staging_dir: Path) -> None:
    if staging_dir.exists():
        for existing in list(staging_dir.iterdir()):
            if existing.is_dir() and not existing.is_symlink():
                shutil.rmtree(existing)
            else:
                existing.unlink()
    staging_dir.mkdir(parents=True, exist_ok=True)

    for entry in unpacked_root.iterdir():
        if entry.name in _AUTHORING_ARTIFACTS:
            continue
        dest = staging_dir / entry.name
        if entry.is_symlink():
            dest.symlink_to(os.readlink(entry))
        elif entry.is_dir():
            shutil.copytree(entry, dest, symlinks=True)
        else:
            shutil.copy2(entry, dest)

    staging_root = staging_dir.resolve()
    for entry in staging_dir.iterdir():
        if entry.is_symlink():
            err_cls = UpdateValidationError if entry.name == "plugin.json" else UpdateError
            _assert_confined_symlink(entry, staging_root, entry.name, error_cls=err_cls)
        elif entry.is_dir():
            _ensure_no_broken_symlinks(entry, entry.name, staging_root=staging_root)


def _extract_and_stage_archive(
    archive_path: Path, extract_dir: Path, staging_dir: Path
) -> None:
    """Safely extract a downloaded tarball and copy the plugin root into staging_dir."""
    extract_dir.mkdir()
    _safe_extract_tar_gz(archive_path, extract_dir)
    _copy_unpacked_to_staging(_locate_unpacked_root(extract_dir), staging_dir)


def fetch_bundle_to_staging(config: UpdateConfig, staging_dir: Path) -> str:
    """
    Download and extract the agy-matt plugin bundle into staging_dir using the
    4-tier GitHub cascade: (1) release tarball, (2) branch source archive,
    (3) authenticated gh api tarball, (4) shallow git clone.
    Returns the winning strategy name ('release', 'branch', 'gh-api', 'git-clone').
    """
    repo, branch, base_url, release_override, branch_override = _validate_config(config)
    release_url = release_override or f"{base_url}/{repo}/releases/latest/download/agy-matt.tar.gz"
    branch_url = branch_override or f"{base_url}/{repo}/archive/refs/heads/{branch}.tar.gz"

    with tempfile.TemporaryDirectory(prefix="agy-matt-fetch-") as tmp_str:
        tmp_dir = Path(tmp_str)

        release_archive = tmp_dir / "release.tar.gz"
        if _download_url(
            release_url,
            release_archive,
            connect_timeout=config.connect_timeout,
            max_time=config.max_time,
        ):
            _extract_and_stage_archive(release_archive, tmp_dir / "release_extract", staging_dir)
            return "release"

        branch_archive = tmp_dir / "branch.tar.gz"
        if _download_url(
            branch_url,
            branch_archive,
            connect_timeout=config.connect_timeout,
            max_time=config.max_time,
        ):
            _extract_and_stage_archive(branch_archive, tmp_dir / "branch_extract", staging_dir)
            return "branch"

        # Strategies 3 & 4 run only when no explicit URL override was provided
        if release_override is None and branch_override is None:
            gh_bin = shutil.which("gh")
            if gh_bin:
                gh_archive = tmp_dir / "gh.tar.gz"
                try:
                    proc_gh = subprocess.run(
                        [gh_bin, "api", f"repos/{repo}/tarball/{branch}"],
                        capture_output=True,
                        timeout=float(config.max_time),
                    )
                except (subprocess.TimeoutExpired, OSError):
                    proc_gh = None
                if proc_gh is not None and proc_gh.returncode == 0 and proc_gh.stdout:
                    gh_archive.write_bytes(proc_gh.stdout)
                    _extract_and_stage_archive(gh_archive, tmp_dir / "gh_extract", staging_dir)
                    return "gh-api"

            git_bin = shutil.which("git")
            if git_bin:
                clone_dir = tmp_dir / "git_clone"
                try:
                    proc_git = subprocess.run(
                        [
                            git_bin,
                            "clone",
                            "--depth",
                            "1",
                            "--branch",
                            branch,
                            "--",
                            f"{base_url}/{repo}.git",
                            str(clone_dir),
                        ],
                        capture_output=True,
                        text=True,
                        timeout=float(config.max_time),
                    )
                except (subprocess.TimeoutExpired, OSError):
                    proc_git = None
                if proc_git is not None and proc_git.returncode == 0 and clone_dir.is_dir():
                    _copy_unpacked_to_staging(clone_dir, staging_dir)
                    return "git-clone"

    raise UpdateError(
        "Failed to download agy-matt bundle from GitHub across all configured strategies."
    )


def _assert_confined_symlink(
    entry: Path,
    staging_root: Path,
    asset_name: str,
    *,
    error_cls: type[UpdateError] = UpdateError,
) -> None:
    raw_target = os.readlink(entry)
    if "\x00" in raw_target or raw_target.startswith("/") or os.path.isabs(raw_target):
        raise error_cls(
            f"Staged runtime asset '{asset_name}' contains an unsafe absolute symlink: {entry} -> {raw_target!r}"
        )
    try:
        resolved_target = entry.resolve(strict=True)
    except OSError as exc:
        raise error_cls(
            f"Staged runtime asset '{asset_name}' contains a broken or cyclic symlink: {entry}"
        ) from exc
    if resolved_target == staging_root or not resolved_target.is_relative_to(staging_root):
        raise error_cls(
            f"Staged runtime asset '{asset_name}' contains an escaping symlink: {entry} -> {raw_target!r}"
        )


def _ensure_no_broken_symlinks(
    directory: Path,
    asset_name: str,
    staging_root: Path | None = None,
) -> None:
    root = staging_root if staging_root is not None else directory.parent.resolve()
    for root_str, dirnames, filenames in os.walk(directory, followlinks=False):
        root_path = Path(root_str)
        for name in (*dirnames, *filenames):
            entry = root_path / name
            if entry.is_symlink():
                _assert_confined_symlink(entry, root, asset_name)


def _purge_caches(staging_dir: Path) -> int:
    purged = 0
    for root_str, dirnames, filenames in os.walk(staging_dir, topdown=False, followlinks=False):
        root_path = Path(root_str)
        for fname in filenames:
            if fname in _CACHE_FILE_NAMES or fname.endswith(_CACHE_FILE_SUFFIXES):
                fpath = root_path / fname
                if fpath.is_file() or fpath.is_symlink():
                    fpath.unlink()
                    purged += 1
        for dname in dirnames:
            if dname in _CACHE_DIR_NAMES:
                dpath = root_path / dname
                if dpath.is_dir() and not dpath.is_symlink():
                    shutil.rmtree(dpath)
                    purged += 1
    return purged


def _enforce_executable_permissions(staging_dir: Path) -> None:
    for folder in ("scripts", "hooks"):
        target = staging_dir / folder
        if not target.is_dir():
            continue
        try:
            os.chmod(target, (target.stat().st_mode & 0o777) | 0o111)
            for root_str, dirnames, filenames in os.walk(target, followlinks=False):
                root_path = Path(root_str)
                for dname in dirnames:
                    dp = root_path / dname
                    if not dp.is_symlink():
                        os.chmod(dp, (dp.stat().st_mode & 0o777) | 0o111)
                for fname in filenames:
                    fp = root_path / fname
                    if not fp.is_symlink():
                        os.chmod(fp, (fp.stat().st_mode & 0o777) | 0o111)
        except OSError as exc:
            raise UpdateError(
                f"Failed to enforce executable permissions under '{target}': {exc}"
            ) from exc


def validate_staged_bundle(staging_dir: Path) -> dict[str, object]:
    """
    Validate plugin.json ('name': 'agy-matt'), enforce strictly the 11 canonical runtime assets
    (stripping authoring artifacts and extraneous 12th assets), purge bytecode/OS caches, and
    enforce recursive +x permissions on scripts/ and hooks/.
    """
    if not staging_dir.is_dir():
        raise UpdateError(f"Staging directory does not exist: {staging_dir}")
    staging_root = staging_dir.resolve()

    manifest_path = staging_dir / "plugin.json"
    if manifest_path.is_symlink():
        _assert_confined_symlink(
            manifest_path,
            staging_root,
            "plugin.json",
            error_cls=UpdateValidationError,
        )
    if not manifest_path.is_file():
        raise UpdateValidationError(
            "Invalid agy-matt bundle: required plugin.json manifest is missing."
        )
    try:
        manifest_raw = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UpdateValidationError(f"Invalid plugin.json JSON schema: {exc}") from exc

    if not isinstance(manifest_raw, dict) or manifest_raw.get("name") != "agy-matt":
        raise UpdateValidationError(
            "Invalid plugin.json manifest: expected JSON object with '\"name\": \"agy-matt\"'."
        )
    version = str(manifest_raw.get("version", ""))

    # Strip authoring clutter and any non-canonical 12th metadata asset
    allowed = frozenset(CANONICAL_RUNTIME_ASSETS)
    for entry in list(staging_dir.iterdir()):
        if entry.name not in allowed:
            if entry.is_dir() and not entry.is_symlink():
                shutil.rmtree(entry)
            else:
                entry.unlink()

    for asset in CANONICAL_RUNTIME_ASSETS:
        asset_path = staging_dir / asset
        if asset_path.is_symlink():
            _assert_confined_symlink(asset_path, staging_root, asset)
        if not asset_path.exists():
            raise UpdateError(
                f"Required runtime asset '{asset}' is missing from staged bundle."
            )
        if asset_path.is_dir():
            if not os.access(asset_path, os.R_OK | os.X_OK):
                raise UpdateError(f"Runtime asset directory '{asset}' is not readable.")
            _ensure_no_broken_symlinks(asset_path, asset, staging_root=staging_root)
        elif not os.access(asset_path, os.R_OK):
            raise UpdateError(f"Runtime asset file '{asset}' is not readable.")

    purged_artifacts = _purge_caches(staging_dir)
    _enforce_executable_permissions(staging_dir)

    skills_dir = staging_dir / "skills"
    agents_dir = staging_dir / "agents"
    rules_dir = staging_dir / "rules"
    skills_count = sum(1 for p in skills_dir.iterdir() if p.is_dir()) if skills_dir.is_dir() else 0
    agents_count = sum(1 for p in agents_dir.iterdir() if p.suffix == ".md") if agents_dir.is_dir() else 0
    rules_count = sum(1 for p in rules_dir.iterdir() if p.suffix == ".md") if rules_dir.is_dir() else 0

    return {
        "version": version,
        "skills_count": skills_count,
        "agents_count": agents_count,
        "rules_count": rules_count,
        "purged_artifacts": purged_artifacts,
    }


def _unique_sibling_path(parent_dir: Path, base_name: str) -> Path:
    candidate = parent_dir / base_name
    if not candidate.exists() and not candidate.is_symlink():
        return candidate
    suffix = 1
    while True:
        numbered = parent_dir / f"{base_name}.{suffix}"
        if not numbered.exists() and not numbered.is_symlink():
            return numbered
        suffix += 1


def atomic_swap_bundle(staged_dir: Path, plugin_target: Path) -> bool:
    """
    Atomically install staged_dir into plugin_target via sibling staging inside .agents/plugins/.
    Migrates legacy symbolic links automatically without mutating symlink targets, uses
    collision-safe PID-scoped backups, and rolls back automatically on mid-flight OSError.
    Returns True if a legacy symbolic link was migrated.
    """
    _assert_safe_plugin_target(plugin_target)
    _check_not_git_submodule(plugin_target)

    plugins_dir = plugin_target.parent
    try:
        plugins_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise UpdateError(
            f"Target plugins directory '{plugins_dir}' could not be created: {exc}"
        ) from exc

    if not os.access(plugins_dir, os.W_OK | os.X_OK):
        raise UpdateError(f"Target plugins directory '{plugins_dir}' is not writable.")

    sibling_stage = _unique_sibling_path(plugins_dir, f".agy-matt.stage.{os.getpid()}")
    try:
        shutil.copytree(staged_dir, sibling_stage, symlinks=True)
    except OSError as exc:
        shutil.rmtree(sibling_stage, ignore_errors=True)
        raise UpdateError(
            f"Failed to stage sibling bundle inside '{plugins_dir}': {exc}"
        ) from exc

    if plugin_target.is_symlink():
        old_link_target = os.readlink(plugin_target)
        try:
            plugin_target.unlink()
            os.replace(sibling_stage, plugin_target)
        except OSError as exc:
            shutil.rmtree(sibling_stage, ignore_errors=True)
            if not plugin_target.exists() and not plugin_target.is_symlink():
                try:
                    os.symlink(old_link_target, plugin_target)
                except OSError:
                    pass
            raise UpdateError(
                f"Failed to migrate legacy symlink at '{plugin_target}': {exc}"
            ) from exc
        return True

    if plugin_target.exists():
        if not plugin_target.is_dir():
            shutil.rmtree(sibling_stage, ignore_errors=True)
            raise UpdateError(
                f"Target path '{plugin_target}' exists and is not a directory."
            )
        backup_path = _unique_sibling_path(plugins_dir, f".agy-matt.bak.{os.getpid()}")
        try:
            os.replace(plugin_target, backup_path)
        except OSError as exc:
            shutil.rmtree(sibling_stage, ignore_errors=True)
            raise UpdateError(
                f"Failed to move prior plugin bundle to backup '{backup_path}': {exc}"
            ) from exc

        try:
            os.replace(sibling_stage, plugin_target)
        except OSError as exc:
            rollback_err: OSError | None = None
            try:
                os.replace(backup_path, plugin_target)
            except OSError as rb_exc:
                rollback_err = rb_exc
            shutil.rmtree(sibling_stage, ignore_errors=True)
            if rollback_err is not None:
                raise UpdateError(
                    f"Atomic swap failed ({exc}) and rollback from '{backup_path}' failed ({rollback_err})."
                ) from exc
            raise UpdateError(
                f"Atomic swap failed mid-flight and rolled back cleanly to prior bundle: {exc}"
            ) from exc

        shutil.rmtree(backup_path, ignore_errors=True)
        return False

    try:
        os.replace(sibling_stage, plugin_target)
    except OSError as exc:
        shutil.rmtree(sibling_stage, ignore_errors=True)
        raise UpdateError(
            f"Failed to move staged bundle into '{plugin_target}': {exc}"
        ) from exc
    return False


def run_self_update(
    config: UpdateConfig | None = None,
    *,
    cwd: Path | str | None = None,
) -> UpdateResult:
    """
    Execute the complete atomic self-update workflow: validate configuration, resolve
    workspace-scoped target, reject Git submodules prior to network IO, stage and validate
    the 11-asset bundle in an isolated temporary directory, and swap atomically (unless dry_run).
    """
    cfg = config or UpdateConfig()
    _validate_config(cfg)
    plugin_target = resolve_plugin_target(cfg.root, cwd=cwd)
    workspace_root = plugin_target.parent.parent.parent
    _check_not_git_submodule(plugin_target)

    with tempfile.TemporaryDirectory(prefix="agy-matt-update-") as tmp_str:
        staging_dir = Path(tmp_str) / "staging"
        strategy = fetch_bundle_to_staging(cfg, staging_dir)
        meta = validate_staged_bundle(staging_dir)
        migrated_symlink = False
        if not cfg.dry_run:
            migrated_symlink = atomic_swap_bundle(staging_dir, plugin_target)

    version_val = meta.get("version")
    skills_val = meta.get("skills_count")
    agents_val = meta.get("agents_count")
    rules_val = meta.get("rules_count")
    purged_val = meta.get("purged_artifacts")

    return UpdateResult(
        workspace_root=workspace_root,
        plugin_target=plugin_target,
        strategy=strategy,
        dry_run=cfg.dry_run,
        migrated_symlink=migrated_symlink,
        asset_count=len(CANONICAL_RUNTIME_ASSETS),
        assets=CANONICAL_RUNTIME_ASSETS,
        version=version_val if isinstance(version_val, str) else "",
        skills_count=skills_val if isinstance(skills_val, int) else 0,
        agents_count=agents_val if isinstance(agents_val, int) else 0,
        rules_count=rules_val if isinstance(rules_val, int) else 0,
        purged_artifacts=purged_val if isinstance(purged_val, int) else 0,
    )
