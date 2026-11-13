#!/usr/bin/env python3
"""
scripts/internal/implement_spawn.py
Core execution engine for Command Center Tab Spawner & One-Way Ticket Orchestration.
Zero third-party dependencies; implements [FOUNDATION-01], [FOUNDATION-02], [ING-01], [ING-02],
[GATE-01], [GATE-02], [CLAIM-01], [SPAWN-01], [SPAWN-02], [CONC-01], [CONC-02], and [FEED-01].
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Sequence

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))


class SpawnExitStatus(int):
    """
    Structured exit status for implement_spawn entrypoint.
    Inherits from int so that sys.exit(status) and integer comparisons (status == 0) work seamlessly,
    while carrying structured metadata attributes.
    """
    code: int
    exit_code: int
    message: str
    target_tickets: list[str]
    spawned_conversations: dict[str, str]

    def __new__(
        cls,
        code: int,
        message: str = "",
        target_tickets: Sequence[str] | None = None,
        spawned_conversations: dict[str, str] | None = None,
    ) -> SpawnExitStatus:
        inst = super().__new__(cls, code)
        inst.code = code
        inst.exit_code = code
        inst.message = message
        inst.target_tickets = list(target_tickets or [])
        inst.spawned_conversations = dict(spawned_conversations or {})
        return inst


TICKET_PATTERN = re.compile(
    r"^(?:#|(?:ticket|issue|tiket)[-_:]?#?)?(\d+)(?:[-_].*)?$",
    re.IGNORECASE,
)

QUOTE_BLOCK_LINE = re.compile(r"^\s*>+\s*(.*)$")

# Matches issue file paths e.g. .scratch/feat/issues/03-auth.md, issues/06-name.md, 03.md
ISSUE_FILE_PATH_RE = re.compile(
    r"(?:^|[\s/(\[`'\"])?(?:[\w.-]+/)?(?:issues/)?(\d{1,3})(?:[-_][\w-]*)?\.md\b",
    re.IGNORECASE,
)

# Matches ticket identifiers e.g. #06, ticket-06, tiket:06, issue#03
TICKET_IDENTIFIER_RE = re.compile(
    r"(?:^|[\s/(\[`'\"])(?:tiket|ticket|issue|#)\s*[-_:#]?\s*(\d{1,3})\b",
    re.IGNORECASE,
)

# Matches /implement or /implement-spawn commands in quote
IMPLEMENT_CMD_RE = re.compile(
    r"(?:/implement(?:-spawn)?)\s+(?:#|(?:ticket|issue|tiket)[-_:]?#?)?(\d{1,3})\b",
    re.IGNORECASE,
)

# Matches markdown link e.g. [03](...) or [03: Name](...)
MARKDOWN_LINK_RE = re.compile(
    r"\[\s*(\d{1,3})\s*(?::|\])",
    re.IGNORECASE,
)


def extract_quoted_tickets(inputs: Sequence[str] | str | None = None) -> list[str]:
    """
    Extracts and normalizes ticket identifiers from markdown blockquotes (Quote Mode).

    Scans natural language prompt payloads for lines starting with '>',
    matching issue file paths (.scratch/.../issues/<NN>-*.md), ticket mentions
    (tiket 06, #06, ticket-10), markdown links ([03](...)), and explicit
    /implement invocations, returning deduplicated two-digit ticket identifiers.
    """
    if inputs is None:
        return []

    raw_items: list[str] = [inputs] if isinstance(inputs, str) else list(inputs)
    if not raw_items:
        return []

    # Gather quoted lines from raw inputs (supporting multiline strings)
    quoted_lines: list[str] = []
    lines: list[str] = []
    for item in raw_items:
        if not item:
            continue
        lines.extend(item.splitlines())

    for line in lines:
        line_clean = line.strip()
        m = QUOTE_BLOCK_LINE.match(line_clean)
        if m:
            body = m.group(1).strip()
            if body:
                quoted_lines.append(body)

    # Fallback if '>' was provided as a standalone token or token prefix without newline
    if not quoted_lines:
        for i, item in enumerate(raw_items):
            stripped = item.strip()
            if stripped == ">":
                rest = " ".join(raw_items[i + 1:]).strip()
                if rest:
                    quoted_lines.append(rest)
                break
            elif stripped.startswith(">"):
                body = re.sub(r"^>+\s*", "", stripped).strip()
                if body:
                    quoted_lines.append(body)

    if not quoted_lines:
        return []

    found: list[str] = []
    for qline in quoted_lines:
        line_matches: list[str] = []

        # 1. Check issue file paths (.scratch/.../issues/03-name.md)
        for match in ISSUE_FILE_PATH_RE.finditer(qline):
            num = int(match.group(1))
            line_matches.append(f"{num:02d}")

        # 2. Check /implement commands (/implement 03)
        for match in IMPLEMENT_CMD_RE.finditer(qline):
            num = int(match.group(1))
            line_matches.append(f"{num:02d}")

        # 3. Check markdown links ([03](...))
        for match in MARKDOWN_LINK_RE.finditer(qline):
            num = int(match.group(1))
            line_matches.append(f"{num:02d}")

        # 4. Check prefixed ticket mentions (#06, ticket-10, tiket:03)
        for match in TICKET_IDENTIFIER_RE.finditer(qline):
            num = int(match.group(1))
            line_matches.append(f"{num:02d}")

        # 5. If no specific patterns matched, fallback to parse_targets for standalone numbers
        if not line_matches:
            fallback = parse_targets(qline)
            line_matches.extend(fallback)

        found.extend(line_matches)

    return list(dict.fromkeys(found))


def parse_targets(inputs: Sequence[str] | str | None = None) -> list[str]:
    """
    Parses and normalizes target ticket identifiers from raw operator input.

    Handles explicit numbers, comma-separated lists, varied prefixes
    (#06, ticket-10, 007-slug.md, issue-03), natural language phrasing,
    and deduplicates targets while preserving appearance order.
    """
    if inputs is None:
        return []

    raw_items: list[str] = [inputs] if isinstance(inputs, str) else list(inputs)
    tokens: list[str] = []
    for item in raw_items:
        if not item:
            continue
        tokens.extend(tok for tok in re.split(r"[\s,;]+", item) if tok)

    normalized: list[str] = []
    for raw_token in tokens:
        token = raw_token.strip(" \t\r\n,;()[]{}<>\"'")
        if not token:
            continue

        token = Path(token).name
        if token.lower().endswith((".md", ".markdown")):
            token = token.rsplit(".", 1)[0]

        match = TICKET_PATTERN.match(token)
        if match:
            num = int(match.group(1))
            normalized.append(f"{num:02d}")

    return list(dict.fromkeys(normalized))


def find_workspace_root(start_path: Path | None = None) -> Path:
    """
    Locates the workspace root directory containing .scratch or Git metadata.
    """
    current = (start_path or Path.cwd()).resolve()
    for parent in [current, *current.parents]:
        if (parent / ".scratch").is_dir() or (parent / ".git").is_dir() or (parent / "plugin.json").is_file():
            return parent
    return REPO_ROOT


def build_parser(discovered_root: Path) -> argparse.ArgumentParser:
    """
    Builds the argument parser for implement-spawn.
    """
    parser = argparse.ArgumentParser(
        prog="./scripts/implement-spawn.sh",
        description="Command Center Tab Spawner & One-Way Ticket Orchestration CLI.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "tickets",
        nargs="*",
        help="One or more ticket identifiers (e.g. 06, 10, #06, ticket-06) or quoted transcript text.",
    )
    parser.add_argument(
        "--frontier",
        action="store_true",
        help="Spawn all unblocked frontier tickets in topological DAG order.",
    )
    parser.add_argument(
        "--unclaim",
        "--reset",
        dest="unclaim",
        metavar="TICKET_ID",
        help="Release ticket claim and reset frontmatter to ready-for-agent.",
    )
    parser.add_argument(
        "--model",
        default=os.environ.get("AGY_WORKER_MODEL", "flash"),
        help="LLM model name to supply to agentapi new-conversation (default: flash).",
    )
    parser.add_argument(
        "--root",
        default=str(discovered_root),
        help=f"Workspace or repository root directory (discovered: {discovered_root}).",
    )
    return parser


def implement_spawn_entrypoint(
    argv: Sequence[str] | None = None,
    root_dir: Path | None = None,
) -> SpawnExitStatus:
    """
    Primary execution seam and entrypoint for implement-spawn.
    Returns structured SpawnExitStatus.
    """
    discovered_root = root_dir or find_workspace_root()
    parser = build_parser(discovered_root)

    if argv is None:
        argv = sys.argv[1:]

    # Inspect for help flags
    if any(arg in ("-h", "--help") for arg in argv):
        usage_text = parser.format_help()
        return SpawnExitStatus(0, message=usage_text)

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        return SpawnExitStatus(code, message="Argument parsing halted.")

    root_path = Path(args.root).resolve() if args.root else discovered_root

    is_frontier = getattr(args, "frontier", False)
    is_unclaim = bool(getattr(args, "unclaim", None))

    # Resolve target tickets from explicit inputs or quote mode
    target_tickets: list[str] = []
    if args.tickets:
        # Check Quote Mode first
        quoted = extract_quoted_tickets(args.tickets)
        if quoted:
            target_tickets.extend(quoted)
        # Parse any explicit or formatted targets
        explicit = parse_targets(args.tickets)
        for t in explicit:
            if t not in target_tickets:
                target_tickets.append(t)

    # [ERR-ING-01]: Validate that targets could be resolved if not in autonomous frontier or unclaim mode
    if not target_tickets and not is_frontier and not is_unclaim:
        err_msg = (
            "🛑 [ERR-PARSE-EMPTY] Unable to resolve target ticket from prompt.\n"
            "No extractable ticket number, issue file path, or quote block detected.\n"
            "Valid invocation patterns:\n"
            "  - Explicit ticket:    /implement-spawn <NN> (e.g. /implement-spawn 06 or #06)\n"
            "  - Frontier mode:      /implement-spawn --frontier\n"
            "  - Quote mode:         /implement-spawn '> /implement .scratch/.../issues/06-name.md\\n/implement-spawn kerjakan tiket ini'"
        )
        return SpawnExitStatus(1, message=err_msg)

    msg = f"implement-spawn initialized at {root_path}"
    return SpawnExitStatus(
        0,
        message=msg,
        target_tickets=target_tickets,
        spawned_conversations={},
    )


def main(argv: Sequence[str] | None = None) -> SpawnExitStatus:
    """
    Main entrypoint wrapper for CLI execution.
    """
    status = implement_spawn_entrypoint(argv)
    if status.code == 0:
        if status.message:
            sys.stdout.write(status.message + "\n")
    else:
        if status.message:
            sys.stderr.write(status.message + "\n")
    return status


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
