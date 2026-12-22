"""Andromeda 1.3 local Studio UI backend. Loopback-only, CSRF-protected, consent-gated live orchestration & planner."""
import asyncio
import hmac
import json
import secrets
import time

from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .core import Blocked, ROOT, STATE
from .version import VERSION

PORT = 18770
ASSETS = ROOT / "ui"
STATIC = {
    "studio.html": "text/html",
    "studio.css": "text/css",
    "studio.js": "text/javascript",
    "logo.svg": "image/svg+xml",
}


async def _read_quotas():
    from . import duo

    res = await asyncio.gather(
        duo.availability(strict=False),
        duo.codex_quota(strict=False),
        return_exceptions=True,
    )
    out = {"google": None, "codex": None, "errors": {}, "model": duo.MODEL}
    for key, val in zip(("google", "codex"), res):
        if isinstance(val, Blocked):
            out["errors"][key] = str(val)
        elif isinstance(val, Exception):
            out["errors"][key] = "DUO_CHECK"
        else:
            out[key] = val
    return out


class Panel:
    def __init__(self, root=STATE, port=PORT, runner_map=None, planner_runner=None, repos_root=None):
        self.root = root
        self.origin = f"http://127.0.0.1:{port}"
        self.key = secrets.token_urlsafe(32)
        self.last_seen = time.monotonic()
        self.runner_map = runner_map
        self.planner_runner = planner_runner
        self.repos_root = repos_root
        self.pending_plan = None
        self.pending_draft = None
        self.run_task = None
        self.live_run = None
        self._last_context = None

    def busy(self):
        return self.run_task is not None and not self.run_task.done()

    async def _snapshot_quotas(self):
        if self.runner_map is not None or self.planner_runner is not None:
            return {
                "google": {"window": 90, "weekly": 90, "low": False},
                "codex": {"window": 90, "weekly": 90, "low": False},
                "errors": {},
            }
        return await _read_quotas()

    async def _execute_plan(self, plan, quota_before):
        from . import orchestrator
        from .studio import transact

        state = self.live_run
        try:
            res = await asyncio.to_thread(
                orchestrator.run_coordinated,
                plan["repo_root"],
                plan["workspace_root"],
                self.root,
                plan["run_id"],
                plan["full_assignments"],
                plan["test_cmd"],
                base_branch=plan["base_branch"],
                runner_map=self.runner_map,
                require_exact_files=True,
                progress=state,
            )
            quota_after = await self._snapshot_quotas()
            status = "MERGED" if res["ok"] else ("TEST_FAILED" if res["repair_targets"] else "PARTIAL")
            state.update(
                phase="done",
                done=True,
                ok=res["ok"],
                status=status,
                timing=res["timing"],
                telemetry=res["telemetry"],
                reviews=res["reviews"],
                integrations=[
                    {k: i.get(k) for k in ("agent", "status", "ok", "merged", "reason", "review_id", "reviewer", "output_tail")}
                    for i in res["integrations"]
                ],
                quota_after=quota_after,
                repair_targets=res["repair_targets"],
                repair_available=bool(res["repair_targets"]),
            )
            self._last_context = {
                "ticket": state["ticket"],
                "project_id": plan["project_id"],
                "run_id": plan["run_id"],
                "integration_worktree": res["integration_worktree"],
                "base_ref": res["base_ref"],
                "test_cmd": plan["test_cmd"],
                "shared_memory": plan["shared_memory"],
                "repair_targets": {t["agent"]: t for t in res["repair_targets"]},
            }
            # Persist run telemetry into Studio project ledger
            cur = await asyncio.to_thread(transact, self.root, {"op": "read", "id": plan["project_id"]})
            proj = cur.get("project")
            if proj:
                await asyncio.to_thread(
                    transact,
                    self.root,
                    {
                        "op": "record_run",
                        "id": proj["id"],
                        "rev": proj["rev"],
                        "run": {
                            "run_id": plan["run_id"],
                            "status": status,
                            "total_seconds": res["timing"]["total_seconds"],
                            "parallel_seconds": res["timing"]["parallel_seconds"],
                            "telemetry": res["telemetry"],
                            "integrations": state["integrations"],
                            "quota_before": quota_before,
                            "quota_after": quota_after,
                            "repaired": False,
                        },
                    },
                )
        except Exception as exc:
            state.update(
                phase="failed",
                done=True,
                ok=False,
                status="FAILED",
                error=str(exc) if isinstance(exc, Blocked) else type(exc).__name__,
            )
        finally:
            self.last_seen = time.monotonic()

    async def _execute_repair(self, ctx, target):
        from . import orchestrator
        from .studio import transact

        state = self.live_run
        try:
            res = await asyncio.to_thread(
                orchestrator.run_single_repair,
                target,
                ctx["integration_worktree"],
                self.root,
                ctx["run_id"],
                ctx["test_cmd"],
                base_ref=ctx["base_ref"],
                shared_memory=ctx["shared_memory"],
                runner_map=self.runner_map,
            )
            quota_after = await self._snapshot_quotas()
            ag = target["agent"]
            from .peer import charge
            state.setdefault("reviews", []).append(res["review"])
            charge(state["telemetry"],res["review"]["reviewer"],res["review_usage"])
            repair_cost={ag:res["telemetry"]}
            charge(repair_cost,res["review"]["reviewer"],res["review_usage"])
            # Accumulate repair tokens into telemetry
            prev_tel = state.get("telemetry", {}).get(ag) or {}
            rep_tel = res["telemetry"]
            combined_tel = {
                "agent": ag,
                "task_id": target["task_id"],
                "input_tokens": int(prev_tel.get("input_tokens", 0)) + rep_tel["input_tokens"],
                "cached_input_tokens": int(prev_tel.get("cached_input_tokens", 0)) + rep_tel["cached_input_tokens"],
                "output_tokens": int(prev_tel.get("output_tokens", 0)) + rep_tel["output_tokens"],
                "total_tokens": int(prev_tel.get("total_tokens", 0)) + rep_tel["total_tokens"],
                "seconds": round(float(prev_tel.get("seconds", 0.0)) + rep_tel["seconds"], 3),
                "files_written": sorted(set(prev_tel.get("files_written",[])+rep_tel["files_written"])),
                "review_tokens":prev_tel.get("review_tokens",0),
            }
            state.setdefault("telemetry", {})[ag] = combined_tel
            state.setdefault("agents", {})[ag] = {
                "status": "done" if res["ok"] else "failed",
                "task_id": target["task_id"],
                "tokens": combined_tel,
                "seconds": combined_tel["seconds"],
            }
            state["integrations"] = [
                (
                    {k: res["integration"].get(k) for k in ("agent", "status", "ok", "merged", "reason", "review_id", "reviewer", "output_tail")}
                    if i.get("agent") == ag
                    else i
                )
                for i in state.get("integrations", [])
            ]
            all_ok = all(i.get("ok") for i in state["integrations"])
            count=state.get("repair_count",0)+1
            state["repair_count"]=count
            available=ctx["repair_targets"]
            available.pop(ag,None)
            review=res["review"]
            if (count<2 and review["criteria_checked"] and review["verdict"]=="CHANGES_REQUESTED"
                    and review["summary"]!=target.get("output_tail")):
                available[ag]=dict(target,rejected=True,output_tail=review["summary"])
            if count>=2:
                available.clear()
            state["timing"]["total_seconds"]+=res["seconds"]
            state.update(
                phase="done",
                done=True,
                ok=all_ok,
                status="MERGED" if all_ok else "TEST_FAILED",
                quota_after=quota_after,
                repair_targets=list(available.values()),
                repair_available=bool(available),
                repair_used=True,
            )
            cur = await asyncio.to_thread(transact, self.root, {"op": "read", "id": ctx["project_id"]})
            proj = cur.get("project")
            if proj:
                await asyncio.to_thread(
                    transact,
                    self.root,
                    {
                        "op": "record_run",
                        "id": proj["id"],
                        "rev": proj["rev"],
                        "run": {
                            "run_id": ctx["run_id"] + f"_fix{count}",
                            "status": "MERGED" if res["ok"] else "TEST_FAILED",
                            "total_seconds": res["seconds"],
                            "parallel_seconds": res["seconds"],
                            "telemetry": repair_cost,
                            "integrations": state["integrations"],
                            "quota_before": state.get("quota_before"),
                            "quota_after": quota_after,
                            "repaired": True,
                        },
                    },
                )
        except Exception as exc:
            state.update(
                phase="failed",
                done=True,
                ok=False,
                repair_available=False,
                error=str(exc) if isinstance(exc, Blocked) else type(exc).__name__,
            )
        finally:
            self.last_seen = time.monotonic()

    async def api(self, op, data):
        self.last_seen = time.monotonic()
        if op == "studio":
            from .studio import transact

            return await asyncio.to_thread(transact, self.root, data)
        if op == "duo-quota":
            out = await _read_quotas()
            if out["google"] is None and out["codex"] is None:
                raise Blocked(out["errors"].get("google") or out["errors"].get("codex") or "DUO_CHECK")
            return out
        if op == "decisions":
            return {"text": (ROOT / "KARARLAR.txt").read_text(encoding="utf-8-sig")}
        if op == "orchestrate-preview":
            from . import orchestrator
            from .studio import transact

            pid = data.get("project_id")
            task_ids = data.get("tasks")
            loaded = await asyncio.to_thread(transact, self.root, {"op": "read", "id": pid})
            project = loaded.get("project")
            if not project:
                raise Blocked("NOT_FOUND")
            quotas = await self._snapshot_quotas()
            norm_q = {}
            if quotas.get("codex"):
                norm_q["Codex"] = quotas["codex"]
            if quotas.get("google"):
                norm_q["Gemini"] = quotas["google"]
            plan = await asyncio.to_thread(
                orchestrator.build_project_plan,
                project,
                loaded.get("global_notes", []),
                task_ids,
                quotas=norm_q or None,
            )
            agents_needed = {a["agent"] for a in plan["assignments"]}
            quota_issues = []
            if "Gemini" in agents_needed:
                gq = quotas.get("google")
                if not gq or gq.get("window", 0) < 5 or gq.get("weekly", 0) < 5:
                    quota_issues.append("AGY_QUOTA")
            if "Codex" in agents_needed:
                cq = quotas.get("codex")
                if not cq or cq.get("low") or min(cq.get("window",0),cq.get("weekly",0)) < 10:
                    quota_issues.append("CODEX_BUDGET")
            self.pending_plan = {**plan, "quotas": quotas, "quota_issues": quota_issues}
            return {
                "digest": plan["digest"],
                "run_id": plan["run_id"],
                "repo_root": plan["repo_root"],
                "workspace_root": plan["workspace_root"],
                "base_branch": plan["base_branch"],
                "test_preset": plan["test_preset"],
                "memory_counts": plan["memory_counts"],
                "assignments": plan["assignments"],
                "quotas": quotas,
                "quota_ok": len(quota_issues) == 0,
                "quota_issues": quota_issues,
            }
        if op == "orchestrate-start":
            if self.busy():
                raise Blocked("BUSY")
            if data.get("confirm") is not True or not self.pending_plan or data.get("digest") != self.pending_plan["digest"]:
                raise Blocked("CONSENT_REQUIRED")
            plan = self.pending_plan
            if plan.get("quota_issues"):
                raise Blocked(plan["quota_issues"][0])
            from .studio import transact
            current=await asyncio.to_thread(transact,self.root,{"op":"read","id":plan["project_id"]})
            if current["project"]["rev"]!=plan["project_rev"] or self.pending_plan is not plan:
                raise Blocked("CONSENT_REQUIRED")
            self.pending_plan = None
            ticket = secrets.token_hex(12)
            self.live_run = {
                "ticket": ticket,
                "project_id": plan["project_id"],
                "run_id": plan["run_id"],
                "phase": "preparing",
                "started_mono": time.monotonic(),
                "done": False,
                "ok": None,
                "status": "RUNNING",
                "agents": {
                    a["agent"]: {"status": "queued", "task_id": a["task_id"], "tokens": None, "seconds": None}
                    for a in plan["assignments"]
                },
                "telemetry": {},
                "integrations": [],
                "quota_before": plan["quotas"],
                "quota_after": None,
                "repair_targets": [],
                "repair_available": False,
                "repair_used": False,
                "error": None,
            }
            self.run_task = asyncio.create_task(self._execute_plan(plan, plan["quotas"]))
            return {"ticket": ticket, "run_id": plan["run_id"]}
        if op == "orchestrate-poll":
            if not self.live_run:
                return {"active": False, "run": None}
            s = dict(self.live_run)
            started = s.pop("started_mono", time.monotonic())
            s["elapsed_seconds"] = round(time.monotonic() - started, 1) if not s["done"] else (
                (s.get("timing") or {}).get("total_seconds", round(time.monotonic() - started, 1))
            )
            return {"active": not s["done"], "run": s}
        if op == "orchestrate-repair":
            if self.busy():
                raise Blocked("BUSY")
            if data.get("confirm") is not True or not self._last_context or not self.live_run:
                raise Blocked("CONSENT_REQUIRED")
            if self.live_run.get("repair_used") and not self.live_run.get("repair_available"):
                raise Blocked("REPAIR_LIMIT")
            if data.get("ticket") != self._last_context["ticket"]:
                raise Blocked("CONSENT_REQUIRED")
            agent = data.get("agent")
            target = self._last_context["repair_targets"].get(agent)
            if not target:
                raise Blocked("NOT_FOUND")
            self.live_run.update(
                phase="repairing",
                done=False,
                status="REPAIRING",
                repair_available=False,
                repair_used=True,
                error=None,
            )
            self.live_run["agents"][agent]["status"] = "repairing"
            self.run_task = asyncio.create_task(self._execute_repair(self._last_context, target))
            return {"ticket": self.live_run["ticket"], "agent": agent, "status": "REPAIRING"}
        if op == "plan-draft":
            from . import planner
            from .studio import transact

            instruction = data.get("instruction", "")
            loaded = await asyncio.to_thread(transact, self.root, {"op": "read"})
            quotas = await self._snapshot_quotas()
            norm_q = {}
            if quotas.get("codex"):
                norm_q["Codex"] = quotas["codex"]
            if quotas.get("google"):
                norm_q["Gemini"] = quotas["google"]
            draft = await asyncio.to_thread(
                planner.draft_plan,
                instruction,
                existing_global_notes=loaded.get("global_notes", []),
                quotas=norm_q or None,
                runner=self.planner_runner,
            )
            self.pending_draft = draft
            return draft
        if op == "plan-apply":
            from . import planner

            if data.get("confirm") is not True or not self.pending_draft or data.get("digest") != self.pending_draft["digest"]:
                raise Blocked("CONSENT_REQUIRED")
            draft = self.pending_draft
            self.pending_draft = None
            create_repo = bool(data.get("create_repo", True))
            return await asyncio.to_thread(
                planner.apply_plan,
                self.root,
                draft,
                create_repo=create_repo,
                base_dir=self.repos_root,
            )
        raise Blocked("NOT_FOUND")

    async def handle(self, req):
        if req.headers.get("host") != self.origin[7:]:
            return Response(status_code=403)
        path = req.path_params["path"] or "studio.html"
        if req.method == "GET" and path in STATIC:
            raw = (ASSETS / path).read_bytes()
            if path == "studio.html":
                raw = raw.replace(b"__SESSION__", self.key.encode()).replace(b"__VERSION__", VERSION.encode())
                self.last_seen = time.monotonic()
            return Response(
                raw,
                media_type=STATIC[path],
                headers={
                    "Content-Security-Policy": (
                        "default-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self'; "
                        "frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
                    ),
                    "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff",
                    "Referrer-Policy": "no-referrer",
                },
            )
        if req.method == "GET" and path == "ready":
            return JSONResponse({"app": "andromeda-panel", "version": VERSION})
        if (
            req.method != "POST"
            or not path.startswith("api/")
            or req.headers.get("origin") != self.origin
            or not hmac.compare_digest(req.headers.get("x-panel", "").encode(), self.key.encode())
        ):
            return Response(status_code=403)
        try:
            buf = bytearray()
            async for part in req.stream():
                buf.extend(part)
                if len(buf) > 120000:
                    raise Blocked("TASK_LENGTH")
            data = json.loads(buf)
            if not isinstance(data, dict):
                raise Blocked("BAD_INPUT")
            out = await self.api(path[4:], data)
            return JSONResponse(out, headers={"Cache-Control": "no-store"})
        except Blocked as exc:
            return JSONResponse({"error": str(exc)}, status_code=409)
        except (ValueError, TypeError, KeyError, OSError):
            return JSONResponse({"error": "UNAVAILABLE"}, status_code=400)

    def app(self):
        return Starlette(routes=[Route("/{path:path}", self.handle, methods=["GET", "POST"])])
