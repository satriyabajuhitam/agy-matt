#!/usr/bin/env python3
"""
scripts/internal/adaptive_gate.py
Zero-dependency Adaptive Quality Gate Engine for Antigravity Stop hooks.

Evaluates an unyielding 4-tier cascade priority:
- Tier 1: Explicit project verification script (./scripts/verify-build.sh or ./scripts/verify-plugin-integrity.sh)
- Tier 2: Declarative project configuration (.agents/matt-gate.json, CONSTRAINTS.md)
- Tier 3: Toolchain heuristics (tsconfig.json, package.json, Cargo.toml, go.mod, pytest.ini/pyproject.toml)
- Tier 4: Graceful fallback ({}) guaranteeing zero false-positive blocks.

Filters terminationReason so quality gates only execute on natural turn completions (NO_TOOL_CALL, model_stop),
and bypasses immediately on USER_CANCELED, ERROR, or active background work (fullyIdle=False).
"""

import argparse
import datetime
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

# Ensure repository root is on sys.path
REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

try:
    from scripts.agy_matt.spawner import _load_owned_execution_state
    from scripts.agy_matt.state import StateError, load_state
except ImportError:
    try:
        from agy_matt.spawner import _load_owned_execution_state  # type: ignore[import-not-found,no-redef]
        from agy_matt.state import StateError, load_state  # type: ignore[import-not-found,no-redef]
    except ImportError:
        StateError = Exception  # type: ignore[assignment,misc]
        load_state = None  # type: ignore[assignment]
        _load_owned_execution_state = None  # type: ignore[assignment]

STAGE_5_COMMIT_AND_RESOLVE: str = "STAGE_5_COMMIT_AND_RESOLVE"

DEFAULT_TIMEOUT = 180
_IN_PROGRESS_STATUS_RE = re.compile(
    r"(?im)^[ \t]*(?:[-*][ \t]+)?(?:\*\*Status:\*\*|Status:)[ \t]*in-progress\b"
)



def is_monorepo(repo_dir: Path) -> bool:
    """Detect whether repo uses monorepo workspace tooling."""
    if (repo_dir / "pnpm-workspace.yaml").is_file():
        return True
    if (repo_dir / "turbo.json").is_file():
        return True
    if (repo_dir / "lerna.json").is_file():
        return True
    pkg_file = repo_dir / "package.json"
    if pkg_file.is_file():
        try:
            pkg_data = json.loads(pkg_file.read_text(encoding="utf-8"))
            if isinstance(pkg_data, dict) and "workspaces" in pkg_data:
                return True
        except Exception:
            pass
    return False


def _lock_free_git_env() -> Dict[str, str]:
    return {**os.environ, "GIT_OPTIONAL_LOCKS": "0"}


def is_schema_modified(repo_dir: Path) -> bool:
    """Check if database schema files (e.g. Prisma) exist and are modified/uncommitted."""
    schema_prisma = repo_dir / "prisma" / "schema.prisma"
    root_prisma = repo_dir / "schema.prisma"
    if not schema_prisma.is_file() and not root_prisma.is_file():
        return False

    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "status", "--porcelain", "--", "prisma/schema.prisma", "schema.prisma"],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=5,
            env=_lock_free_git_env(),
        )
        if proc.returncode == 0:
            return bool(proc.stdout.strip())
    except Exception:
        pass

    # If git check is unavailable or fails (e.g. non-git directory), default to True when schema exists
    return True


def get_package_test_runner(repo_dir: Path, require_test_script: bool = False) -> Optional[str]:
    """Resolve test runner command for package.json projects."""
    pkg_file = repo_dir / "package.json"
    if not pkg_file.is_file():
        return None

    if require_test_script:
        try:
            pkg_data = json.loads(pkg_file.read_text(encoding="utf-8"))
            if not isinstance(pkg_data, dict):
                return None
            scripts = pkg_data.get("scripts", {})
            if not isinstance(scripts, dict):
                return None
            test_val = str(scripts.get("test", "")).strip()
            if not test_val or "no test specified" in test_val:
                return None
        except Exception:
            return None

    if (repo_dir / "pnpm-workspace.yaml").is_file() or (repo_dir / "pnpm-lock.yaml").is_file():
        return "pnpm test"
    if (repo_dir / "bun.lockb").is_file() or (repo_dir / "bun.lock").is_file():
        return "bun test"
    return "npm test"


def parse_hook_input(raw_input: str) -> Dict[str, Any]:
    """Parse JSON payload received on stdin from Antigravity lifecycle hooks."""
    if not raw_input or not raw_input.strip():
        return {}
    try:
        data = json.loads(raw_input)
        if isinstance(data, dict):
            return data
        return {}
    except Exception:
        return {}


def should_bypass(payload: Mapping[str, object]) -> bool:
    """
    Check if the hook check should be bypassed.
    Enforces quality checks on natural turn completions (NO_TOOL_CALL and model_stop)
    unless fullyIdle is explicitly False.
    Bypasses when terminationReason is USER_CANCELED, ERROR, or any non-natural reason.
    Also honors emergency bypass via AGY_MATT_SKIP_GATE=1/true (ADR 0011).
    """
    if os.environ.get("AGY_MATT_SKIP_GATE", "").strip().lower() in ("1", "true", "yes"):
        return True
    if not isinstance(payload, Mapping):
        return True
    if payload.get("fullyIdle") is False:
        return True
    reason = payload.get("terminationReason")
    return reason not in ("NO_TOOL_CALL", "model_stop")


def is_installed_plugin_dir(path: Path) -> bool:
    """
    Check if path points to an installed plugin directory:
    - Contiguous path segments ('.gemini', 'config', 'plugins') with at least one subsequent segment, or
    - Contiguous path segments ('.agents', 'plugins') with at least one subsequent segment.
    """
    parts = path.parts
    n = len(parts)
    for i in range(n - 3):
        if parts[i] == ".gemini" and parts[i + 1] == "config" and parts[i + 2] == "plugins":
            return True
    for i in range(n - 2):
        if parts[i] == ".agents" and parts[i + 1] == "plugins":
            return True
    return False


def _normalize_path(target: Optional[Union[Path, str]]) -> Optional[Path]:
    """
    Safely expand user and resolve a Path or string candidate into a canonical Path.
    Returns None if target is None, empty/whitespace, invalid type, or fails resolution.
    """
    if target is None:
        return None
    try:
        if isinstance(target, str):
            cleaned = target.strip()
            if not cleaned:
                return None
            return Path(os.path.expanduser(cleaned)).resolve()
        elif isinstance(target, Path):
            cleaned_str = str(target).strip()
            if not cleaned_str:
                return None
            return Path(os.path.expanduser(cleaned_str)).resolve()
        return None
    except (OSError, RuntimeError, ValueError, TypeError, AttributeError):
        return None


def is_qualified_workspace(candidate: Optional[Union[Path, str]]) -> bool:
    """
    Validate whether a candidate directory is a qualified agy-matt workspace
    using the 3 Canonical Workspace Markers:
    1. Source Repository Marker: contains scripts/adaptive-gate.sh and plugin.json declaring "name": "agy-matt".
    2. Workspace-Scoped Plugin Marker: contains .agents/plugins/agy-matt/ directory.
    3. Declarative Quality Configuration Marker: contains CONSTRAINTS.md or .agents/matt-gate.json.

    All filesystem operations and JSON parsing are caught safely so corrupt markers or unreadable
    directories fail safe (return False) without raising uncaught exceptions ([ERR-GATE-UNQUAL-BOUNDARY-01]).
    Candidate paths with trailing slashes or pointing through symbolic links are canonicalized
    via .resolve() prior to marker evaluation ([EDGE-GATE-SYMLINK-TRAILING-01]).
    """
    root = _normalize_path(candidate)
    if root is None:
        return False

    try:
        if not root.is_dir():
            return False
        if not os.access(root, os.R_OK | os.X_OK):
            return False
    except (OSError, RuntimeError, ValueError, TypeError, AttributeError):
        return False

    # Marker 1: Source Repository Marker
    # Must contain scripts/adaptive-gate.sh and plugin.json declaring "name": "agy-matt"
    try:
        gate_script = root / "scripts" / "adaptive-gate.sh"
        plugin_file = root / "plugin.json"
        if gate_script.is_file() and plugin_file.is_file() and os.access(plugin_file, os.R_OK):
            with open(plugin_file, "r", encoding="utf-8") as f:
                plugin_data = json.load(f)
            if isinstance(plugin_data, dict) and plugin_data.get("name") == "agy-matt":
                return True
    except (OSError, json.JSONDecodeError, UnicodeDecodeError, ValueError, AttributeError):
        pass

    # Marker 2: Workspace-Scoped Plugin Marker
    # Must contain .agents/plugins/agy-matt/ directory
    try:
        ws_plugin_dir = root / ".agents" / "plugins" / "agy-matt"
        if ws_plugin_dir.is_dir() and os.access(ws_plugin_dir, os.R_OK | os.X_OK):
            return True
    except (OSError, ValueError, AttributeError):
        pass

    # Marker 3: Declarative Quality Configuration Marker
    # 3a: CONSTRAINTS.md
    try:
        constraints_file = root / "CONSTRAINTS.md"
        if constraints_file.is_file() and os.access(constraints_file, os.R_OK):
            with open(constraints_file, "r", encoding="utf-8") as f:
                f.read(1)
            return True
    except (OSError, UnicodeDecodeError, ValueError, AttributeError):
        pass

    # 3b: .agents/matt-gate.json
    try:
        matt_gate_file = root / ".agents" / "matt-gate.json"
        if matt_gate_file.is_file() and os.access(matt_gate_file, os.R_OK):
            with open(matt_gate_file, "r", encoding="utf-8") as f:
                gate_data = json.load(f)
            if isinstance(gate_data, dict):
                return True
    except (OSError, json.JSONDecodeError, UnicodeDecodeError, ValueError, AttributeError):
        pass

    return False


def resolve_target_repo(repo_dir: Optional[Union[Path, str]], payload: Dict[str, Any]) -> Optional[Path]:
    """
    Resolve the authoritative target repository directory.
    Priority order (ADR 0052):
    1. Explicitly provided repo_dir (e.g. from CLI --root argument).
    2. workspacePaths[0] from Antigravity hook stdin payload (must be non-empty string pointing to valid accessible dir).
    When repo_dir is None, missing/empty/invalid/inaccessible workspacePaths returns None immediately
    without falling back to git rev-parse or Path.cwd() (No-Project Gate Bypass [GATE-NOPROJ-01]).

    Defense-in-depth Plugin Self-Target Guard (Ticket 03 / [GATE-SELF-01]):
    When repo_dir is None, if either the lexically normalized path or its .resolve()d target
    points to an installed plugin directory (under */.gemini/config/plugins/* or */.agents/plugins/*
    matched by contiguous path segments, or matching REPO_ROOT when REPO_ROOT resides in a plugin install root),
    return None immediately to disarm without running verification against the plugin bundle.

    Workspace Qualification Guard (Ticket 04 / [GATE-QUAL-01], [GATE-UNQUAL-01]):
    When repo_dir is None, candidate workspace resolved from workspacePaths[0] must satisfy
    at least one of the 3 Canonical Workspace Markers via is_qualified_workspace(). If unqualified,
    return None immediately to disarm without running verification checks against foreign projects.

    Explicit Root Override & Symlink Normalization Guard (Ticket 06 / [EDGE-GATE-QUAL-OVERRIDE-01], [EDGE-GATE-SYMLINK-TRAILING-01]):
    When repo_dir is explicitly provided (and non-empty), resolve_target_repo() respects the explicit
    repo_dir parameter and bypasses the 3-marker qualification check and plugin self-target guard,
    canonicalizing and normalizing the target via .resolve(). When evaluating candidate paths from
    workspacePaths[0], trailing slashes and symbolic links are normalized and canonicalized via .resolve()
    prior to marker inspection, qualifying or disarming deterministically.

    Dual-Scope GitHub Global Installation Gating Contract (Ticket 07 / [DUAL-02]):
    When agy-matt is installed globally at ~/.gemini/config/plugins/agy-matt, workspace-scoped
    at <project>/.agents/plugins/agy-matt, or concurrently in both locations, resolve_target_repo()
    resolves and gates <project> if and only if <project> satisfies at least one of the 3 Canonical
    Workspace Markers. Unqualified foreign projects resolve to None, causing run_adaptive_gate()
    to disarm immediately to {} with exit code 0 without evaluating project verification commands.
    """
    if repo_dir is not None:
        return _normalize_path(repo_dir)

    if not isinstance(payload, Mapping):
        return None

    workspace_paths = payload.get("workspacePaths")
    if not isinstance(workspace_paths, list) or not workspace_paths:
        return None

    first_entry = workspace_paths[0]
    if not isinstance(first_entry, str):
        return None

    cleaned_path = first_entry.strip()
    if not cleaned_path:
        return None

    try:
        expanded = os.path.expanduser(cleaned_path)
        abs_path = os.path.abspath(expanded)
        candidate = Path(abs_path)
        if not candidate.is_dir():
            return None
        if not os.access(candidate, os.R_OK | os.X_OK):
            return None
        resolved = candidate.resolve()
        if not resolved.is_dir():
            return None
        if not os.access(resolved, os.R_OK | os.X_OK):
            return None

        # Plugin Self-Target Guard [GATE-SELF-01]
        if is_installed_plugin_dir(candidate) or is_installed_plugin_dir(resolved):
            return None
        if is_installed_plugin_dir(REPO_ROOT) and (candidate == REPO_ROOT or resolved == REPO_ROOT):
            return None

        # Workspace Qualification Guard [GATE-QUAL-01] / [GATE-UNQUAL-01]
        if not is_qualified_workspace(resolved):
            return None

        return resolved
    except (OSError, RuntimeError, ValueError, TypeError, AttributeError):
        return None


def parse_markdown_table_rows(lines: List[str]) -> List[Dict[str, str]]:
    """Helper to parse a single markdown table into a list of row dicts."""
    rows: List[Dict[str, str]] = []
    headers: List[str] = []

    for line in lines:
        stripped = line.strip()
        if not (stripped.startswith("|") and stripped.endswith("|")):
            continue
        cells = [c.strip() for c in stripped.split("|")]
        cols = cells[1:-1]
        if not cols:
            continue
        # Check if separator row
        if all(re.match(r"^:?-+:?$", c) for c in cols):
            continue
        if not headers:
            headers = [c.strip().lower() for c in cols]
        else:
            row_dict: Dict[str, str] = {}
            for idx, h in enumerate(headers):
                val = cols[idx] if idx < len(cols) else ""
                row_dict[h] = val
            rows.append(row_dict)
    return rows


def parse_constraints(content: str, current_date: Optional[datetime.date] = None) -> Dict[str, Any]:
    """
    Parse a CONSTRAINTS.md document into structured dictionary:
    - floor_rules: list of string rules
    - thresholds: list of numerical threshold definitions
    - commands: list of non-empty verification commands to run
    - exceptions: list of all exceptions with expiry metadata
    - expired_exceptions: list of exceptions whose expiration_date < current_date
    """
    if current_date is None:
        current_date = datetime.date.today()

    floor_rules: List[str] = []
    thresholds: List[Dict[str, str]] = []
    commands: List[str] = []
    exceptions: List[Dict[str, Any]] = []
    expired_exceptions: List[Dict[str, Any]] = []

    lines = content.splitlines()
    current_section = ""
    section_lines: Dict[str, List[str]] = {}

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("## "):
            heading = stripped[3:].strip().lower()
            if "floor" in heading:
                current_section = "floor"
            elif "threshold" in heading or "numerical" in heading:
                current_section = "thresholds"
            elif "exception" in heading:
                current_section = "exceptions"
            else:
                current_section = heading
            section_lines.setdefault(current_section, [])
            continue

        if current_section:
            section_lines.setdefault(current_section, []).append(line)

    # 1. Parse Floor Rules
    for line in section_lines.get("floor", []):
        s = line.strip()
        m = re.match(r"^(?:[-*]|\d+\.)\s+(.+)$", s)
        if m:
            floor_rules.append(m.group(1).strip())

    # 2. Parse Numerical Thresholds
    thresh_rows = parse_markdown_table_rows(section_lines.get("thresholds", []))
    for row in thresh_rows:
        dim = ""
        target = ""
        cmd = ""
        notes = ""
        for k, v in row.items():
            if "dim" in k or "metric" in k:
                dim = v
            elif "target" in k or "value" in k or "goal" in k:
                target = v
            elif "command" in k or "verification" in k or "check" in k or "test" in k:
                cmd = v
            elif "note" in k or "desc" in k:
                notes = v

        clean_cmd = cmd.strip().strip("`").strip()
        thresholds.append({
            "dimension": dim,
            "target": target,
            "command": clean_cmd,
            "notes": notes,
        })
        if clean_cmd and clean_cmd not in ("-", "n/a", "none", "N/A"):
            commands.append(clean_cmd)

    # 3. Parse Expiring Exceptions
    exc_rows = parse_markdown_table_rows(section_lines.get("exceptions", []))
    for row in exc_rows:
        exc_id = ""
        dim = ""
        rat = ""
        date_str = ""
        owner = ""
        for k, v in row.items():
            if k == "id" or "id" in k:
                exc_id = v
            elif "dim" in k or "rule" in k or "target" in k:
                dim = v
            elif "rationale" in k or "reason" in k or "desc" in k:
                rat = v
            elif "date" in k or "expir" in k or "due" in k:
                date_str = v
            elif "owner" in k:
                owner = v

        is_expired = False
        parsed_date_str = ""
        date_match = re.search(r"(\d{4}-\d{2}-\d{2})", date_str)
        if date_match:
            parsed_date_str = date_match.group(1)
            try:
                exp_date = datetime.date.fromisoformat(parsed_date_str)
                is_expired = exp_date < current_date
            except Exception:
                is_expired = False

        exc_record = {
            "id": exc_id,
            "dimension": dim,
            "rationale": rat,
            "expiration_date": parsed_date_str or date_str,
            "is_expired": is_expired,
            "owner": owner,
        }
        exceptions.append(exc_record)
        if is_expired:
            expired_exceptions.append(exc_record)

    return {
        "floor_rules": floor_rules,
        "thresholds": thresholds,
        "commands": commands,
        "exceptions": exceptions,
        "expired_exceptions": expired_exceptions,
    }


def load_constraints(repo_dir: Path, current_date: Optional[datetime.date] = None) -> Optional[Dict[str, Any]]:
    """Load and parse CONSTRAINTS.md from repo root or .agents directory."""
    constraints_path = repo_dir / "CONSTRAINTS.md"
    if not constraints_path.is_file():
        alt_path = repo_dir / ".agents" / "CONSTRAINTS.md"
        if alt_path.is_file():
            constraints_path = alt_path
        else:
            return None
    try:
        content = constraints_path.read_text(encoding="utf-8")
        return parse_constraints(content, current_date=current_date)
    except Exception:
        return None


_EMPTY_VERIFICATION_SENTINELS = frozenset({
    "",
    "-",
    "none",
    "null",
    "n/a",
    "na",
    "test_cmd",
    "<verification-command>",
})


def extract_ticket_verification_command(ticket_path: Union[Path, str]) -> Optional[str]:
    """Extract explicit Verification: command contract from a ticket markdown file."""
    path_obj = Path(ticket_path)
    if not path_obj.is_file():
        return None
    try:
        content = path_obj.read_text(encoding="utf-8")
    except OSError:
        return None

    for raw_line in content.splitlines():
        match = re.match(
            r"^\s*(?:[-*]\s*)?(?:\*\*Verification:\*\*|Verification:|\*\*Verification\*\*:)\s*(.+?)\s*$",
            raw_line,
            re.IGNORECASE,
        )
        if not match:
            continue
        candidate = match.group(1).strip().strip("`").strip()
        if candidate.lower() in _EMPTY_VERIFICATION_SENTINELS:
            return None
        # Normalize pytest-style --maxfail for standard library python unittest
        if re.search(r"\bpython3?\s+-m\s+unittest\b", candidate) and "--maxfail" in candidate:
            candidate = re.sub(r"--maxfail(?:=\d+|\s+\d+)", "-f", candidate)
        return candidate
    return None


def _referenced_local_paths_exist(repo_dir: Path, command: str) -> bool:
    """
    Verify workspace-relative test or script file paths cited in an auto-discovered
    ticket command exist on disk so synthetic fixtures without local test trees fall
    through cleanly instead of failing on missing files.
    """
    tokens = re.findall(r"""[^\s"'`;&|()]+""", command)
    if not tokens:
        return False

    workspace_files_found = 0
    for tok in tokens:
        if tok.startswith("-"):
            continue
        cleaned = tok.split("::", 1)[0]
        looks_like_workspace_file = (
            cleaned.startswith(("./", "tests/", "scripts/", "hooks/", "src/"))
            or cleaned.endswith((".py", ".sh", ".ts", ".tsx", ".js", ".jsx", ".rs", ".go"))
        )
        if looks_like_workspace_file and ("/" in cleaned or (repo_dir / cleaned).exists()):
            workspace_files_found += 1
            if not (repo_dir / cleaned).exists():
                return False

    if workspace_files_found == 0:
        first_token = tokens[0]
        if "/" in first_token:
            if not (repo_dir / first_token).exists():
                return False
        elif not shutil.which(first_token):
            return False

    return True


def _has_dirty_source_files(repo_dir: Path) -> bool:
    """Check if repository has uncommitted modifications to source files outside .scratch/."""
    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "status", "--porcelain"],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=5,
            env=_lock_free_git_env(),
        )
        if proc.returncode != 0:
            return True
        for line in proc.stdout.splitlines():
            line = line.strip()
            if not line:
                continue
            parts = line.split(maxsplit=1)
            if len(parts) < 2:
                continue
            path_str = parts[1].split("->")[-1].strip().strip('"')
            if not path_str.startswith(".scratch/") and path_str != ".scratch":
                return True
        return False
    except Exception:
        return True


def _discover_active_ticket_verification(repo_dir: Path) -> Optional[str]:
    """Locate an active in-progress ticket under .scratch/ and return its Verification: command."""
    scratch_dir = repo_dir / ".scratch"
    try:
        if not scratch_dir.is_dir() or not os.access(scratch_dir, os.R_OK | os.X_OK):
            return None
        feature_dirs = [d for d in sorted(scratch_dir.iterdir()) if d.is_dir()]
    except OSError:
        return None

    if not _has_dirty_source_files(repo_dir):
        return None

    # Priority 1: Check execution-state.json and spawn disarm tokens in active feature directories
    for feature_dir in feature_dirs:
        try:
            if not os.access(feature_dir, os.R_OK | os.X_OK):
                continue
            if (feature_dir / ".spawn_disarm").is_file():
                return None

            state_file = feature_dir / "execution-state.json"
            if state_file.is_file():
                sdata = json.loads(state_file.read_text(encoding="utf-8"))
                if isinstance(sdata, dict):
                    if sdata.get("commandCenterStandby") is True or sdata.get("activeStage") in [
                        "SPAWNED_STANDBY",
                        "COMMAND_CENTER_STANDBY",
                    ]:
                        return None
                    tpath_val = sdata.get("ticketPath")
                    if tpath_val:
                        candidate_p = repo_dir / tpath_val if not Path(tpath_val).is_absolute() else Path(tpath_val)
                        if candidate_p.is_file():
                            cmd = extract_ticket_verification_command(candidate_p)
                            if cmd and _referenced_local_paths_exist(repo_dir, cmd):
                                return cmd
        except (OSError, json.JSONDecodeError, KeyError, ValueError):
            pass

    candidate_files: List[Path] = []
    for feature_dir in feature_dirs:
        try:
            if not os.access(feature_dir, os.R_OK | os.X_OK):
                continue
            issues_dir = feature_dir / "issues"
            if issues_dir.is_dir() and os.access(issues_dir, os.R_OK | os.X_OK):
                candidate_files.extend(sorted(issues_dir.glob("*.md")))
        except OSError:
            continue

    for ticket_file in candidate_files:
        try:
            text = ticket_file.read_text(encoding="utf-8")
        except OSError:
            continue
        if not _IN_PROGRESS_STATUS_RE.search(text):
            continue
        cmd = extract_ticket_verification_command(ticket_file)
        if cmd and _referenced_local_paths_exist(repo_dir, cmd):
            return cmd
    return None


def _chain_typescript_typecheck(repo_dir: Path, command: str) -> str:
    """Enforce [TYPE-01] static typechecking ahead of verification commands in TypeScript workspaces."""
    if not (repo_dir / "tsconfig.json").is_file():
        return command
    prefix_steps: List[str] = []
    if is_schema_modified(repo_dir) and "prisma generate" not in command:
        prefix_steps.append("npx prisma generate")
    if not re.search(r"\btsc\b", command):
        prefix_steps.append("tsc -b" if is_monorepo(repo_dir) else "tsc --noEmit")
    if not prefix_steps:
        return command
    return " && ".join([*prefix_steps, command])


def resolve_verification_runner(
    repo_dir: Union[Path, str],
    ticket_path: Optional[Union[Path, str]] = None,
) -> Tuple[Optional[str], int]:
    """
    Resolve the verification command and timeout using Ticket-First + 4-tier cascade:
    Ticket-First (when explicit ticket_path is provided): ticket Verification: command
      (strictly chained with tsc --noEmit when tsconfig.json is present per [TYPE-01])
    Tier 1: Explicit scripts (./scripts/verify-build.sh, ./scripts/verify-plugin-integrity.sh)
    Tier 2: Declarative config (.agents/matt-gate.json, CONSTRAINTS.md)
    Active Ticket Discovery: in-progress ticket under .scratch/<feature>/issues/
    Tier 3: Toolchain manifests (tsconfig, package.json, Cargo.toml, go.mod, pytest, stdlib unittest)
    Tier 4: None (Graceful fallback)
    """
    root = Path(repo_dir)

    if ticket_path is not None:
        explicit_ticket_cmd = extract_ticket_verification_command(ticket_path)
        if explicit_ticket_cmd:
            return _chain_typescript_typecheck(root, explicit_ticket_cmd), DEFAULT_TIMEOUT

    scripts_dir = root / "scripts"
    verify_build = scripts_dir / "verify-build.sh"
    if verify_build.is_file():
        return "./scripts/verify-build.sh", DEFAULT_TIMEOUT

    verify_plugin = scripts_dir / "verify-plugin-integrity.sh"
    if verify_plugin.is_file():
        return "./scripts/verify-plugin-integrity.sh", DEFAULT_TIMEOUT

    config_file = root / ".agents" / "matt-gate.json"
    if config_file.is_file():
        try:
            config_data = json.loads(config_file.read_text(encoding="utf-8"))
            if isinstance(config_data, dict):
                if config_data.get("enabled") is False:
                    return None, DEFAULT_TIMEOUT
                command = config_data.get("command")
                if isinstance(command, str) and command.strip():
                    raw_timeout = config_data.get("timeout", DEFAULT_TIMEOUT)
                    try:
                        parsed_timeout = int(raw_timeout)
                        if parsed_timeout <= 0:
                            parsed_timeout = DEFAULT_TIMEOUT
                    except (ValueError, TypeError):
                        parsed_timeout = DEFAULT_TIMEOUT
                    return command.strip(), parsed_timeout
        except Exception:
            pass

    constraints = load_constraints(root)
    if constraints and constraints.get("commands"):
        return " && ".join(constraints["commands"]), DEFAULT_TIMEOUT

    active_ticket_cmd = _discover_active_ticket_verification(root)
    if active_ticket_cmd:
        return _chain_typescript_typecheck(root, active_ticket_cmd), DEFAULT_TIMEOUT

    monorepo = is_monorepo(root)
    schema_modified = is_schema_modified(root)
    has_tsconfig = (root / "tsconfig.json").is_file()
    has_package = (root / "package.json").is_file()

    if has_tsconfig or monorepo or has_package:
        steps: List[str] = []
        if schema_modified:
            steps.append("npx prisma generate")

        if has_tsconfig:
            steps.append("tsc -b" if monorepo else "tsc --noEmit")
            test_cmd = get_package_test_runner(root, require_test_script=True)
            if test_cmd:
                steps.append(test_cmd)
        elif monorepo:
            test_cmd = get_package_test_runner(root, require_test_script=False)
            if not test_cmd:
                test_cmd = "pnpm test" if (root / "pnpm-workspace.yaml").is_file() else "npm test"
            steps.append(test_cmd)
        elif has_package:
            test_cmd = get_package_test_runner(root, require_test_script=False)
            if test_cmd:
                steps.append(test_cmd)

        if steps:
            return " && ".join(steps), DEFAULT_TIMEOUT

    if (root / "Cargo.toml").is_file():
        return "cargo test --quiet", DEFAULT_TIMEOUT

    if (root / "go.mod").is_file():
        return "go test ./...", DEFAULT_TIMEOUT

    if (root / "pytest.ini").is_file() or (root / "pyproject.toml").is_file():
        return "pytest", DEFAULT_TIMEOUT

    tests_dir = root / "tests"
    if tests_dir.is_dir() and any(tests_dir.glob("test*.py")):
        return "python3 -m unittest discover -s tests", DEFAULT_TIMEOUT

    return None, DEFAULT_TIMEOUT


def _find_active_ticket(
    candidate_dirs: List[Path],
    commit_msg: str,
    branch_name: str,
) -> Tuple[Optional[Path], Optional[str]]:
    """
    Identifies target feature directory and ticket identifier for a slice commit.
    Matches against verified tickets on disk to prevent false positives from external
    issue references or conventional commit scopes containing digits (e.g. http2, oauth2).
    """
    def _ticket_exists_in_feature(feature_dir: Path, cand_id: str) -> bool:
        issues_dir = feature_dir / "issues" if (feature_dir / "issues").is_dir() else feature_dir
        try:
            num = int(cand_id)
        except (ValueError, TypeError):
            return False
        for tf in issues_dir.glob("*.md"):
            m = re.match(r"^(?:ticket-|issue-|#)?0*([0-9]{1,3})\b", tf.stem)
            if m and int(m.group(1)) == num:
                return True
        return False

    def _is_ticket_in_progress(feature_dir: Path, cand_id: str) -> bool:
        issues_dir = feature_dir / "issues" if (feature_dir / "issues").is_dir() else feature_dir
        try:
            num = int(cand_id)
        except (ValueError, TypeError):
            return False
        for tf in issues_dir.glob("*.md"):
            m = re.match(r"^(?:ticket-|issue-|#)?0*([0-9]{1,3})\b", tf.stem)
            if m and int(m.group(1)) == num:
                try:
                    txt = tf.read_text(encoding="utf-8")
                    return bool(_IN_PROGRESS_STATUS_RE.search(txt))
                except Exception:
                    pass
        return False

    def _sort_candidates_for_ticket(fdirs: List[Path], cand_id: str) -> List[Path]:
        def _score(d: Path) -> int:
            score = 0
            name_lower = d.name.lower()
            if branch_name and name_lower in branch_name.lower():
                score += 30
            if commit_msg and name_lower in commit_msg.lower():
                score += 20
            state_file = d / "execution-state.json"
            if state_file.is_file():
                score += 15
                try:
                    sdata = json.loads(state_file.read_text(encoding="utf-8"))
                    if isinstance(sdata, dict) and str(sdata.get("ticketId", "")).strip() == cand_id:
                        score += 25
                except (json.JSONDecodeError, OSError, ValueError):
                    pass
            if _is_ticket_in_progress(d, cand_id):
                score += 10
            return score
        return sorted(fdirs, key=_score, reverse=True)

    conventional_types = r"feat|fix|refactor|test|perf|docs|chore|style|build|ci"
    commit_patterns = [
        rf"(?i)\b(?:{conventional_types})\((?:[^)]*?)\):\s*.*?\(#([0-9]{{1,3}})\)",
        r"\(#([0-9]{1,3})\)",
        rf"(?i)\b(?:{conventional_types})\((?:(?:ticket|issue|t)[-_ /]?)?#?([0-9]{{1,3}})\):",
        rf"(?i)\b(?:{conventional_types})\((?:[^)]*?)\):\s*(?:(?:ticket|issue|t)[-_ /]?)?#?([0-9]{{1,3}})\b",
        r"(?i)\b(?:ticket|issue)[-:\s#]+([0-9]{1,3})\b",
        r"(?<!\w)#([0-9]{1,3})\b",
    ]

    for pattern in commit_patterns:
        for match in re.finditer(pattern, commit_msg):
            cand_id = f"{int(match.group(1)):02d}"
            sorted_dirs = _sort_candidates_for_ticket(candidate_dirs, cand_id)
            for fdir in sorted_dirs:
                if _ticket_exists_in_feature(fdir, cand_id):
                    return fdir, cand_id

    if branch_name:
        branch_patterns = [
            r"(?i)\b(?:ticket|issue)/([0-9]{1,3})\b",
            r"(?i)\b(?:ticket|issue)-([0-9]{1,3})\b",
            rf"(?i)\b(?:{conventional_types})/(?:ticket|issue)-([0-9]{{1,3}})\b",
            rf"(?i)\b(?:{conventional_types})/#?([0-9]{{1,3}})\b",
        ]
        for bp in branch_patterns:
            bm = re.search(bp, branch_name)
            if bm:
                cand_id = f"{int(bm.group(1)):02d}"
                sorted_dirs = _sort_candidates_for_ticket(candidate_dirs, cand_id)
                for fdir in sorted_dirs:
                    if _ticket_exists_in_feature(fdir, cand_id):
                        return fdir, cand_id

    for fdir in candidate_dirs:
        issues_dir = fdir / "issues" if (fdir / "issues").is_dir() else fdir
        for tf in sorted(issues_dir.glob("*.md")):
            tf_stem_m = re.match(r"^(?:ticket-|issue-|#)?0*([0-9]{1,3})\b", tf.stem)
            if not tf_stem_m:
                continue
            cand_id = f"{int(tf_stem_m.group(1)):02d}"
            first_line = ""
            try:
                first_line = tf.read_text(encoding="utf-8").splitlines()[0]
            except Exception:
                continue
            title_clean = re.sub(r"^#\s*(?:(?:ticket|issue)?[-:\s]*)?(?:[0-9]{1,3}:?\s*)?", "", first_line).strip()
            if len(title_clean) >= 6 and title_clean.lower() in commit_msg.lower():
                return fdir, cand_id

    if any(commit_msg.lower().startswith(p) for p in ("feat", "fix", "refactor", "test", "perf", "docs", "chore")):
        in_progress_candidates: List[Tuple[Path, str]] = []
        for fdir in candidate_dirs:
            issues_dir = fdir / "issues" if (fdir / "issues").is_dir() else fdir
            for tf in sorted(issues_dir.glob("*.md")):
                try:
                    txt = tf.read_text(encoding="utf-8")
                    if _IN_PROGRESS_STATUS_RE.search(txt):
                        stem_m = re.match(r"^(?:ticket-|issue-|#)?0*([0-9]{1,3})\b", tf.stem)
                        if stem_m:
                            first_line = txt.splitlines()[0] if txt else ""
                            title_clean = re.sub(r"^#\s*(?:(?:ticket|issue)?[-:\s]*)?(?:[0-9]{1,3}:?\s*)?", "", first_line).strip()
                            words = [w.lower() for w in re.findall(r"\b[a-zA-Z]{4,}\b", title_clean + " " + tf.stem)]
                            haystack = (commit_msg + " " + branch_name).lower()
                            if any(w in haystack for w in words):
                                in_progress_candidates.append((fdir, f"{int(stem_m.group(1)):02d}"))
                except Exception:
                    continue
        if len(in_progress_candidates) == 1:
            return in_progress_candidates[0]

    return None, None


def check_unsignaled_ticket_commits(
    repo_dir: Optional[Union[Path, str]] = None,
    payload: Optional[Dict[str, object]] = None,
    client_path: Optional[Union[Path, str]] = None,
    timeout_seconds: float = 15.0,
    current_conversation_id: Optional[str] = None,
) -> Dict[str, Any]:
    """
    [HEAL-01] Auto-Healing Stop Gate Signal Fallback.
    When a worker session concludes execution and git HEAD contains a slice commit
    for an active ticket whose signal was skipped or interrupted:
    1. Detects unsignaled commit in git HEAD.
    2. Identifies the active ticket from commit message, branch name, or on-disk issues.
    3. Verifies whether unresolved downstream tickets remain in the DAG.
    4. Dispatches standardized TICKET_RESOLVED_SIGNAL to the Command Center:
       - dag_complete: false if downstream tickets remain
       - dag_complete: true if all tickets are resolved (Last-Ticket Full Wakeup Invariant)
    """
    safe_payload: Dict[str, Any] = dict(payload) if isinstance(payload, Mapping) else {}
    target_dir = resolve_target_repo(repo_dir if repo_dir is not None else None, safe_payload)
    if target_dir is None:
        return {"healed": False, "disarmed": True, "reason": "No target repository resolved"}

    try:
        proc = subprocess.run(
            ["git", "--no-optional-locks", "rev-parse", "HEAD"],
            cwd=str(target_dir),
            capture_output=True,
            text=True,
            timeout=5,
            env=_lock_free_git_env(),
        )
        if proc.returncode != 0:
            return {"healed": False, "reason": "No git repository or HEAD commit found"}
        head_sha = proc.stdout.strip()
    except Exception as exc:
        return {"healed": False, "reason": f"Git rev-parse failed: {exc}"}

    if not head_sha:
        return {"healed": False, "reason": "Empty git HEAD SHA"}

    commit_msg = ""
    try:
        msg_proc = subprocess.run(
            ["git", "--no-optional-locks", "log", "-1", "--format=%B"],
            cwd=str(target_dir),
            capture_output=True,
            text=True,
            timeout=5,
            env=_lock_free_git_env(),
        )
        if msg_proc.returncode == 0:
            commit_msg = msg_proc.stdout.strip()
    except Exception:
        pass

    branch_name = ""
    try:
        branch_proc = subprocess.run(
            ["git", "--no-optional-locks", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=str(target_dir),
            capture_output=True,
            text=True,
            timeout=5,
            env=_lock_free_git_env(),
        )
        if branch_proc.returncode == 0:
            branch_name = branch_proc.stdout.strip()
    except Exception:
        pass

    # Walk up parent hierarchy to locate .scratch directory across nested directories or worktrees
    scratch_dir: Optional[Path] = None
    curr: Path = target_dir
    while True:
        if (curr / ".scratch").is_dir():
            scratch_dir = curr / ".scratch"
            break
        if curr.parent == curr:
            break
        curr = curr.parent

    candidate_dirs: List[Path] = []
    if scratch_dir is not None:
        try:
            if scratch_dir.is_dir():
                candidate_dirs = [d for d in sorted(scratch_dir.iterdir()) if d.is_dir() and (d / "issues").is_dir()]
        except OSError:
            return {"healed": False, "disarmed": True, "reason": "Unreadable .scratch state"}
    elif (target_dir / "issues").is_dir():
        candidate_dirs = [target_dir]

    if not candidate_dirs:
        return {"healed": False, "reason": "No feature issue tracker found"}

    feature_dir, ticket_id = _find_active_ticket(candidate_dirs, commit_msg, branch_name)

    # [DISARM-01] Active execution state disarms Stop gate auto-healing during intermediate worker stages.
    state_dirs_to_check: List[Path] = []
    if feature_dir and (feature_dir / "execution-state.json").is_file():
        state_dirs_to_check.append(feature_dir)
    else:
        matching_dirs: List[Path] = []
        other_dirs: List[Path] = []
        for cd in candidate_dirs:
            sf = cd / "execution-state.json"
            if sf.is_file():
                if ticket_id:
                    try:
                        raw = json.loads(sf.read_text(encoding="utf-8"))
                        if isinstance(raw, dict) and str(raw.get("ticketId", "")).strip() == ticket_id:
                            matching_dirs.append(cd)
                            continue
                    except (json.JSONDecodeError, OSError, ValueError):
                        pass
                other_dirs.append(cd)
        state_dirs_to_check = matching_dirs + other_dirs

    for sdir in state_dirs_to_check:
        sf = sdir / "execution-state.json"
        if sf.is_file():
            exec_state: Optional[Dict[object, object]] = None
            if _load_owned_execution_state is not None:
                exec_state, _ = _load_owned_execution_state(sf)
            if exec_state is None:
                try:
                    raw_data = json.loads(sf.read_text(encoding="utf-8"))
                    if isinstance(raw_data, dict):
                        exec_state = raw_data
                except (json.JSONDecodeError, OSError, UnicodeDecodeError, ValueError):
                    exec_state = None

            if exec_state is None:
                return {
                    "healed": False,
                    "disarmed": True,
                    "reason": "Ticket execution pipeline actively in progress",
                }

            active_stage = str(exec_state.get("activeStage") or "").strip()
            if active_stage != STAGE_5_COMMIT_AND_RESOLVE:
                return {
                    "healed": False,
                    "disarmed": True,
                    "reason": "Ticket execution pipeline actively in progress",
                }

    if not feature_dir or not ticket_id:
        return {"healed": False, "reason": "No matching active ticket detected for commit"}

    # Idempotency check: prevent duplicate signal dispatch if this slice commit was already signaled
    reviewed_commits: List[str] = []
    state_loaded = False
    state_file_path = feature_dir / "state.json"
    if load_state is not None and state_file_path.is_file():
        try:
            feature_state = load_state(feature_dir)
            reviewed_commits = list(feature_state.reviewedCommits)
            state_loaded = True
        except (StateError, FileNotFoundError, OSError, ValueError):
            pass
    if not state_loaded:
        for candidate_name in ("state.json", "session.json"):
            anchor_file = feature_dir / candidate_name
            try:
                if anchor_file.is_file():
                    anchor_data = json.loads(anchor_file.read_text(encoding="utf-8"))
                    if isinstance(anchor_data, dict) and isinstance(anchor_data.get("reviewedCommits"), list):
                        reviewed_commits = [str(c) for c in anchor_data["reviewedCommits"]]
                        break
            except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
                continue

    if reviewed_commits:
        if any(
            str(c) == head_sha
            or (len(str(c)) >= 7 and head_sha.startswith(str(c)))
            or (len(head_sha) >= 7 and str(c).startswith(head_sha))
            for c in reviewed_commits
        ):
            return {
                "healed": False,
                "reason": f"Commit {head_sha} is already recorded in session anchor reviewedCommits",
                "commit_sha": head_sha,
            }

    return {
        "healed": False,
        "disarmed": False,
        "reason": "Synthetic ConnectRPC signal dispatch decommissioned [PRUNE-02]",
        "ticket_id": ticket_id,
        "commit_sha": head_sha,
    }


def handle_stop(
    repo_dir: Optional[Union[Path, str]] = None,
    payload: Optional[Dict[str, object]] = None,
    client_path: Optional[Union[Path, str]] = None,
    timeout_seconds: float = 15.0,
    current_conversation_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Alias for check_unsignaled_ticket_commits maintaining backward compatibility."""
    return check_unsignaled_ticket_commits(
        repo_dir=repo_dir,
        payload=payload,
        client_path=client_path,
        timeout_seconds=timeout_seconds,
        current_conversation_id=current_conversation_id,
    )


def dispatch_pending_signal(
    repo_dir: Optional[Union[Path, str]] = None,
    feature_dir: Optional[Union[Path, str]] = None,
    token_file: Optional[Union[Path, str]] = None,
    *,
    executable: Optional[Union[str, Sequence[str]]] = None,
    timeout: float = 15.0,
) -> List[Dict[str, Any]]:
    """
    [HOOK-RELEASE-01]: When the Adaptive Quality Gate certifies exit code 0,
    detects any .pending_signal_<ticket-id>.json, dispatches:
    'agentapi send-message <commandCenterConvId> 'DONE:<ticketId> commit=<commitSha>''
    and deletes the token file upon successful execution.
    """
    target_dir = Path(repo_dir).resolve() if repo_dir else Path.cwd().resolve()
    target_feat = Path(feature_dir).resolve() if feature_dir else None

    tokens_to_process: List[Path] = []

    if token_file:
        tf = Path(token_file).resolve()
        if tf.is_file():
            tokens_to_process.append(tf)
    else:
        # 1. Search in explicit feature_dir if provided
        if target_feat and target_feat.is_dir():
            for p in sorted(target_feat.glob(".pending_signal_*.json")):
                if p.is_file() and p not in tokens_to_process:
                    tokens_to_process.append(p)

        # 2. Search .scratch directory hierarchy
        scratch_dir: Optional[Path] = None
        curr: Path = target_dir
        while True:
            if (curr / ".scratch").is_dir():
                scratch_dir = curr / ".scratch"
                break
            if curr.parent == curr:
                break
            curr = curr.parent

        if scratch_dir is not None:
            try:
                if scratch_dir.is_dir():
                    for feat_path in sorted(scratch_dir.iterdir()):
                        if feat_path.is_dir():
                            for p in sorted(feat_path.glob(".pending_signal_*.json")):
                                if p.is_file() and p not in tokens_to_process:
                                    tokens_to_process.append(p)
            except OSError:
                pass

        # 3. Check target_dir directly
        try:
            for p in sorted(target_dir.glob(".pending_signal_*.json")):
                if p.is_file() and p not in tokens_to_process:
                    tokens_to_process.append(p)
        except OSError:
            pass

    results: List[Dict[str, Any]] = []
    active_exec = executable or os.environ.get("AGENTAPI_PATH") or os.environ.get("AGENTAPI_BIN") or "agentapi"

    for tok_path in tokens_to_process:
        try:
            content = tok_path.read_text(encoding="utf-8")
            data = json.loads(content)
        except Exception as exc:
            results.append({
                "dispatched": False,
                "error": f"Failed to read token file {tok_path}: {exc}",
                "token_path": str(tok_path),
            })
            continue

        if not isinstance(data, dict):
            continue

        ticket_id = str(data.get("ticketId", "")).strip()
        commit_sha = str(data.get("commitSha", "")).strip()
        conv_id = str(data.get("commandCenterConvId", "")).strip()

        if not conv_id:
            conv_id = (
                os.environ.get("COMMAND_CENTER_CONV_ID")
                or os.environ.get("COMMAND_CENTER_CONVERSATION_ID")
                or os.environ.get("ANTIGRAVITY_COMMAND_CENTER_CONV_ID")
                or ""
            ).strip()

        if not conv_id:
            results.append({
                "dispatched": False,
                "ticket_id": ticket_id,
                "commit_sha": commit_sha,
                "token_path": str(tok_path),
                "diagnostic": "No commandCenterConvId found in token or environment.",
            })
            continue

        msg = f"DONE:{ticket_id} commit={commit_sha}"

        if isinstance(active_exec, (list, tuple)):
            cmd = list(active_exec) + ["send-message", conv_id, msg]
        elif isinstance(active_exec, str) and " " in active_exec:
            cmd = shlex.split(active_exec) + ["send-message", conv_id, msg]
        else:
            cmd = [str(active_exec), "send-message", conv_id, msg]

        try:
            proc = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=timeout,
                cwd=str(target_dir),
            )
            if proc.returncode == 0:
                try:
                    tok_path.unlink(missing_ok=True)
                except OSError:
                    pass
                results.append({
                    "dispatched": True,
                    "ticket_id": ticket_id,
                    "commit_sha": commit_sha,
                    "command_center_conv_id": conv_id,
                    "token_path": str(tok_path),
                    "diagnostic": f"Dispatched signal to conversation {conv_id} and deleted token file.",
                })
            else:
                results.append({
                    "dispatched": False,
                    "ticket_id": ticket_id,
                    "commit_sha": commit_sha,
                    "command_center_conv_id": conv_id,
                    "token_path": str(tok_path),
                    "diagnostic": f"agentapi send-message exited with code {proc.returncode}: {proc.stderr or proc.stdout}",
                })
        except Exception as exc:
            results.append({
                "dispatched": False,
                "ticket_id": ticket_id,
                "commit_sha": commit_sha,
                "command_center_conv_id": conv_id,
                "token_path": str(tok_path),
                "diagnostic": f"agentapi execution failed: {exc}",
            })

    return results


def format_gate_response(decision: Optional[str] = None, reason: Optional[str] = None) -> str:
    """Format standard protojson response for Antigravity Stop hooks."""
    if decision == "continue" and reason:
        return json.dumps({"decision": "continue", "reason": reason})
    return "{}"


def run_adaptive_gate(
    repo_dir: Optional[Union[Path, str]],
    stdin_text: str,
    ticket_path: Optional[Union[Path, str]] = None,
    *,
    executable: Optional[Union[str, Sequence[str]]] = None,
) -> Dict[str, Any]:
    """
    Execute the adaptive gate against the specified repository directory.
    Returns dictionary payload conforming to Stop hook schema:
    - {} on pass or bypass
    - {"decision": "continue", "reason": "..."} on failure or timeout

    Dual-Scope GitHub & Qualification Gating Contract (Ticket 07 / [DUAL-02], [GATE-QUAL-01], [GATE-UNQUAL-01]):
    When agy-matt is installed globally at ~/.gemini/config/plugins/agy-matt, workspace-scoped
    at <project>/.agents/plugins/agy-matt, or concurrently in both locations, run_adaptive_gate()
    gates <project> if and only if <project> is qualified via the 3 canonical markers (source checkout,
    .agents/plugins/agy-matt/, or declarative CONSTRAINTS.md / .agents/matt-gate.json). Unqualified
    foreign projects disarm immediately to {} with exit code 0 without evaluating project verification commands.
    """
    payload = parse_hook_input(stdin_text)
    if should_bypass(payload):
        return {}

    target_dir = resolve_target_repo(repo_dir, payload)
    if target_dir is None:
        return {}

    # [DISARM-01] Active execution state disarms Stop quality gate during intermediate worker stages & Command Center standby
    scratch_dir = target_dir / ".scratch"
    try:
        scratch_exists = scratch_dir.is_dir()
    except OSError:
        return {}
    if scratch_exists:
        try:
            feat_dirs = list(scratch_dir.iterdir())
        except OSError:
            return {}
        for feat_dir in feat_dirs:
            try:
                if not feat_dir.is_dir():
                    continue
                if not os.access(feat_dir, os.R_OK | os.X_OK):
                    return {}
            except OSError:
                return {}

            # [DISARM-02]: Explicit spawn disarm token disarms quality gate for Command Center tab
            disarm_token = feat_dir / ".spawn_disarm"
            try:
                if disarm_token.is_file():
                    return {}
            except OSError:
                return {}

            # [DISARM-03]: Command Center conversation anchor disarms quality gate for Command Center tab
            session_file = feat_dir / "session.json"
            if session_file.is_file():
                try:
                    s_data = json.loads(session_file.read_text(encoding="utf-8"))
                    if isinstance(s_data, dict):
                        cc_conv_id = str(s_data.get("commandCenterConvId", "")).strip()
                        hook_conv_id = str(payload.get("conversationId", "")).strip()
                        if cc_conv_id and hook_conv_id and cc_conv_id == hook_conv_id:
                            return {}
                except (OSError, json.JSONDecodeError):
                    pass

            sf = feat_dir / "execution-state.json"
            if sf.is_file():
                try:
                    sdata = json.loads(sf.read_text(encoding="utf-8"))
                    if isinstance(sdata, dict):
                        stage = str(sdata.get("activeStage", "")).strip()
                        if stage in [
                            "STAGE_1_PREFLIGHT",
                            "STAGE_2_BUILDER",
                            "STAGE_3_ADAPTIVE_REVIEW",
                            "SPAWNED_STANDBY",
                            "COMMAND_CENTER_STANDBY",
                        ] or sdata.get("commandCenterStandby") is True:
                            return {}
                except OSError:
                    return {}
                except (json.JSONDecodeError, KeyError, ValueError):
                    pass

    constraints = load_constraints(target_dir)
    if constraints and constraints.get("expired_exceptions"):
        expired = constraints["expired_exceptions"]
        lines = [f"Adaptive Quality Gate: {len(expired)} expired exception(s) found in CONSTRAINTS.md:"]
        for exp in expired:
            exp_id = exp.get("id", "UNKNOWN")
            exp_dim = exp.get("dimension", "")
            exp_date = exp.get("expiration_date", "")
            exp_rat = exp.get("rationale", "")
            lines.append(f"- {exp_id} ({exp_dim}, expired on {exp_date}): {exp_rat}")
        lines.append("Please renew exception with an updated expiration date or resolve the underlying constraint.")
        return {
            "decision": "continue",
            "reason": "\n".join(lines),
        }

    cmd, timeout = resolve_verification_runner(target_dir, ticket_path=ticket_path)
    if not cmd:
        dispatch_pending_signal(target_dir, executable=executable)
        return {}

    try:
        proc = subprocess.run(
            cmd,
            shell=True,
            cwd=str(target_dir),
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        if proc.returncode == 0:
            dispatch_pending_signal(target_dir, executable=executable)
            return {}

        output = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
        output = output.strip()
        if len(output) > 4000:
            output = output[:2000] + "\n...[truncated]...\n" + output[-2000:]

        reason = f"Adaptive Quality Gate: Command '{cmd}' failed with exit code {proc.returncode}."
        if output:
            reason += f"\n{output}"
        return {"decision": "continue", "reason": reason}

    except subprocess.TimeoutExpired:
        return {
            "decision": "continue",
            "reason": f"Adaptive Quality Gate: Command '{cmd}' timed out after {timeout}s.",
        }
    except Exception as e:
        return {
            "decision": "continue",
            "reason": f"Adaptive Quality Gate: Command '{cmd}' failed to execute: {e}",
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Antigravity Adaptive Quality Gate")
    parser.add_argument("--root", type=str, default=None, help="Repository root path")
    parser.add_argument("--ticket", type=str, default=None, help="Optional active ticket path for ticket-first verification")
    parser.add_argument("--handle-stop", "--check-unsignaled-ticket-commits", action="store_true", dest="handle_stop", help="Execute auto-healing Stop gate signal check directly")
    parser.add_argument("--dispatch-pending-signal", action="store_true", help="Execute pending signal dispatch directly")
    parser.add_argument("--current-conversation-id", type=str, default=None, help="Current active conversation ID for self-guard evaluation")
    args, _ = parser.parse_known_args()

    explicit_root = Path(args.root).resolve() if args.root else None
    explicit_ticket = Path(args.ticket).resolve() if getattr(args, "ticket", None) else None

    if getattr(args, "dispatch_pending_signal", False):
        sig_res = dispatch_pending_signal(explicit_root)
        print(json.dumps(sig_res, indent=2))
        sys.exit(0)

    if getattr(args, "handle_stop", False):
        payload_data: Dict[str, Any] = {}
        try:
            if not sys.stdin.isatty():
                raw_in = sys.stdin.read()
                if raw_in:
                    payload_data = parse_hook_input(raw_in)
        except Exception:
            payload_data = {}
        heal_res = handle_stop(
            explicit_root,
            payload=payload_data,
            current_conversation_id=getattr(args, "current_conversation_id", None),
        )
        print(json.dumps(heal_res, indent=2))
        sys.exit(0)

    stdin_text = ""
    try:
        is_tty = sys.stdin.isatty()
    except Exception:
        is_tty = False

    if is_tty:
        if explicit_root is None:
            print("{}")
            sys.exit(0)
        stdin_text = json.dumps({"terminationReason": "NO_TOOL_CALL"})
    else:
        try:
            stdin_text = sys.stdin.read()
        except Exception:
            stdin_text = ""

    result = run_adaptive_gate(explicit_root, stdin_text, ticket_path=explicit_ticket)
    print(format_gate_response(result.get("decision"), result.get("reason")))
    sys.exit(0)


if __name__ == "__main__":
    main()
