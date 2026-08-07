"""PostToolUse hook: quietly apply ruff's safe autofixes to an edited file.

Runs `ruff format` then `ruff check --fix` on the Python file just written or
edited, and reports nothing. Whatever ruff cannot safely autofix waits for the
stop-time sweep in check_stop.py, which reports it and blocks the stop once the
work is done.

The two ruff hooks never double-signal about the same edit: this one only
fixes and never speaks, while the stop hook only reports (and blocks) and never
fires per edit. Never blocks the edit: a missing tool or unexpected error fails
open.

Also touches a per-session marker (see hookbase.mark_session_file) recording
that Python was edited this session, subagent edits included. check_stop.py's
judgment-layer check reads it instead of relying solely on git's working-tree
diff, which a workflow that commits after every task (e.g.
subagent-driven-development) would otherwise leave empty by the time Stop
fires.

A file under the temp directory (see hookbase.is_temp_path) is exempt from
both: it is a throwaway script, not part of any project, so it gets neither
the autofix nor the marker that would otherwise pull it into check_stop.py's
judgment-layer demand.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import hookbase
import toolrunner

TIMEOUT_SECONDS = 30


def _edited_python_file(payload: object) -> Path | None:
    """Extract the edited path from the hook payload when it is Python.

    A path under the temp directory is treated as if it were not Python
    at all: it is a throwaway script, not part of any project, so it gets
    neither the ruff autofix nor the session touched-marker.

    Args:
        payload: The decoded PostToolUse hook JSON.

    Returns:
        The path when it names an existing, non-temp `.py` file, else
        None.
    """
    raw = hookbase.field(hookbase.field(payload, "tool_input"), "file_path")
    if not isinstance(raw, str) or not raw:
        return None
    path = Path(raw)
    if path.suffix != ".py" or not path.exists():
        return None
    if hookbase.is_temp_path(path):
        return None
    return path


def main() -> int:
    """Apply ruff's format and safe autofixes to the edited file, silently.

    Returns:
        Always 0; the hook fails open so it never blocks an edit.
    """
    try:
        payload = json.load(sys.stdin)
    except (json.JSONDecodeError, ValueError):
        return 0
    target = _edited_python_file(payload)
    if target is None:
        return 0
    raw_transcript = hookbase.field(payload, "transcript_path")
    if isinstance(raw_transcript, str) and raw_transcript:
        hookbase.mark_session_file(
            Path(raw_transcript), hookbase.PYTHON_TOUCHED_MARKER
        )
    ruff = toolrunner.tool_command("ruff")
    if ruff is not None:
        hookbase.run_command([*ruff, "format", str(target)], TIMEOUT_SECONDS)
        hookbase.run_command(
            [*ruff, "check", "--fix-only", str(target)], TIMEOUT_SECONDS
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
