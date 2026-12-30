"""Andromeda 1.6 stdio MCP server: Codex + Gemini subscription handoff, minimum-token routing & Studio ledger."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mcp.server.mcpserver import MCPServer

from andromeda import duo
from andromeda.core import Blocked, STATE
from andromeda.leadership import select_model_profile
from andromeda.notice import activity
from andromeda.studio import transact
from andromeda.version import VERSION

server = MCPServer("Andromeda", log_level="WARNING")


@server.tool()
def andromeda_status() -> dict:
    """Read local Andromeda 1.4 status. No external or paid model calls."""
    return {
        "version": VERSION,
        "agents": ["Codex", "Gemini"],
        "tools": ["andromeda_status", "andromeda_antigravity", "andromeda_studio_summary", "andromeda_wire_post"],
        "antigravity_installed": duo.AGY.is_file(),
        "overages_disabled": True,
    }


@server.tool()
async def andromeda_antigravity(
    text: str,
    preview: bool = True,
    difficulty: str = "standard",
    domain: str = "general",
) -> dict:
    """Codex to Antigravity Gemini handoff with minimum-token model routing. Default preview=True."""
    try:
        duo.validate(text, max_len=32000)
        profile = select_model_profile("Gemini", domain, difficulty)
        if preview:
            return dict(
                model=profile["model"],
                label=profile["label"],
                overages=False,
                preview=True,
                installed=duo.AGY.is_file(),
            )
        with activity():
            return await duo.ask(text, max_len=32000, model=profile["model"])
    except (Blocked, OSError, ValueError, TimeoutError) as exc:
        return dict(issue=str(exc) if isinstance(exc, Blocked) else "AGY_FAILED", next="stop")


@server.tool()
def andromeda_studio_summary(project_id: int | None = None) -> dict:
    """Read compact project status, global memory, active tasks, worktree claims, and pending wire messages locally."""
    try:
        out = transact(STATE, {"op": "read", "id": project_id})
        p = out.get("project")
        g_notes = [{"ref": g["ref"], "kind": g["kind"], "text": g["text"]} for g in out.get("global_notes", [])]
        if not p:
            return {"project": None, "global_notes": g_notes}
        return {
            "id": p["id"],
            "name": p["name"],
            "rev": p["rev"],
            "progress": p["progress"],
            "global_notes": g_notes,
            "project_notes": [{"ref": n["ref"], "kind": n["kind"], "text": n["text"]} for n in p.get("notes", [])],
            "tasks": [
                {
                    "id": t["id"],
                    "title": t["title"],
                    "owner": t["owner"],
                    "domain": t["domain"],
                    "difficulty": t.get("difficulty", "standard"),
                    "state": t["state"],
                    "files": t["files"],
                }
                for t in p["tasks"]
                if t["state"] != "cancelled"
            ],
            "pending_messages": [m["line"] for m in p.get("messages", []) if not m["read"]],
            "metrics": p.get("metrics"),
        }
    except Blocked as exc:
        return {"issue": str(exc)}


@server.tool()
def andromeda_wire_post(project_id: int, rev: int, sender: str, line: str) -> dict:
    """Post a short canonical wire protocol message (e.g. 'T1 READY - | Test geçti') to Studio locally."""
    try:
        out = transact(STATE, {"op": "message", "id": project_id, "rev": rev, "sender": sender, "line": line})
        return {"ok": True, "rev": out["project"]["rev"], "line": line}
    except Blocked as exc:
        return {"ok": False, "issue": str(exc)}


if __name__ == "__main__":
    server.run(transport="stdio")
