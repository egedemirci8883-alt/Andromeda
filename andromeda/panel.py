"""Andromeda 1.4 local Studio UI backend. Loopback-only, CSRF-protected, consent-gated live orchestration & planner."""
import asyncio
import hashlib
import hmac
import json
import os
import secrets
import subprocess
import time

from starlette.applications import Starlette
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

from .core import Blocked, ROOT, STATE
from .leadership import peer_of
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
        duo.secondary_availability(strict=False),
        return_exceptions=True,
    )
    out = {"google": None, "codex": None, "google_3p": None, "errors": {}, "model": duo.MODEL}
    for key, val in zip(("google", "codex"), res[:2]):
        if isinstance(val, Blocked):
            out["errors"][key] = str(val)
        elif isinstance(val, Exception):
            out["errors"][key] = "DUO_CHECK"
        else:
            out[key] = val
    if isinstance(res[2], dict):
        out["google_3p"] = res[2]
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
        self.pending_promote = None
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

    @staticmethod
    def _norm_quotas(quotas):
        out = {}
        if quotas.get("codex"):
            out["Codex"] = quotas["codex"]
        if quotas.get("google"):
            out["Gemini"] = quotas["google"]
        if quotas.get("google_3p"):
            out["Antigravity3P"] = quotas["google_3p"]
        return out or None

    async def _execute_plan(self, plan, quota_before):
        from . import orchestrator
        from .studio import transact

        state = self.live_run
        norm_q = self._norm_quotas(quota_before or {})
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
                review_mode=plan.get("review_mode", "fast"),
                quotas=norm_q,
            )
            quota_after = await self._snapshot_quotas()
            status = "MERGED" if res["ok"] else ("TEST_FAILED" if res["repair_targets"] else "PARTIAL")
            integrations_summary = [
                {k: i.get(k) for k in ("agent", "status", "ok", "merged", "reason", "review_id", "reviewer", "output_tail", "source_branch")}
                for i in res["integrations"]
            ]
            self._last_context = {
                "ticket": state["ticket"],
                "project_id": plan["project_id"],
                "run_id": plan["run_id"],
                "review_mode": res.get("review_mode", plan.get("review_mode", "fast")),
                "integration_branch": res.get("integration_branch", ""),
                "integration_worktree": res["integration_worktree"],
                "base_ref": res["base_ref"],
                "test_cmd": plan["test_cmd"],
                "shared_memory": plan["shared_memory"],
                "quotas": self._norm_quotas(quota_after or {}),
                "repair_targets": {t["agent"]: t for t in res["repair_targets"]},
            }
            est_tot = ((plan.get("token_estimate") or {}).get("combined_total"))
            autopsy = orchestrator.compute_token_autopsy(res["telemetry"], estimated_total=est_tot)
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
                            "review_mode": res.get("review_mode", "fast"),
                            "integration_branch": res.get("integration_branch", ""),
                            "total_seconds": res["timing"]["total_seconds"],
                            "parallel_seconds": res["timing"]["parallel_seconds"],
                            "telemetry": res["telemetry"],
                            "token_autopsy": autopsy,
                            "integrations": integrations_summary,
                            "quota_before": quota_before,
                            "quota_after": quota_after,
                            "repaired": False,
                        },
                    },
                )
            state.update(
                phase="done",
                done=True,
                ok=res["ok"],
                status=status,
                review_mode=res.get("review_mode", plan.get("review_mode", "fast")),
                integration_branch=res.get("integration_branch", ""),
                timing=res["timing"],
                telemetry=res["telemetry"],
                token_autopsy=autopsy,
                reviews=res["reviews"],
                integrations=integrations_summary,
                quota_after=quota_after,
                repair_targets=res["repair_targets"],
                repair_available=bool(res["repair_targets"]),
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
        from .peer import charge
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
                review_mode=ctx.get("review_mode", "fast"),
                quotas=ctx.get("quotas"),
            )
            quota_after = await self._snapshot_quotas()
            ctx["quotas"] = self._norm_quotas(quota_after or {})
            ag = target["agent"]
            state.setdefault("reviews", []).append(res["review"])
            charge(state.setdefault("telemetry", {}), res["review"]["reviewer"], res["review_usage"])
            repair_cost = {ag: res["telemetry"]}
            charge(repair_cost, res["review"]["reviewer"], res["review_usage"])

            prev_tel = state.get("telemetry", {}).get(ag) or {}
            rep_tel = res["telemetry"]
            combined_tel = {
                "agent": ag,
                "task_id": target["task_id"],
                "model_label": rep_tel.get("model_label") or prev_tel.get("model_label", ""),
                "input_tokens": int(prev_tel.get("input_tokens", 0)) + rep_tel["input_tokens"],
                "cached_input_tokens": int(prev_tel.get("cached_input_tokens", 0)) + rep_tel["cached_input_tokens"],
                "thinking_tokens": int(prev_tel.get("thinking_tokens", 0)) + int(rep_tel.get("thinking_tokens", 0)),
                "output_tokens": int(prev_tel.get("output_tokens", 0)) + rep_tel["output_tokens"],
                "total_tokens": int(prev_tel.get("total_tokens", 0)) + rep_tel["total_tokens"],
                "seconds": round(float(prev_tel.get("seconds", 0.0)) + rep_tel["seconds"], 3),
                "files_written": sorted(set(prev_tel.get("files_written", []) + rep_tel["files_written"])),
                "review_tokens": int(prev_tel.get("review_tokens", 0)),
            }
            state["telemetry"][ag] = combined_tel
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
            count = state.get("repair_count", 0) + 1
            state["repair_count"] = count
            available = ctx["repair_targets"]
            available.pop(ag, None)
            review = res["review"]
            integ = res["integration"]
            if count < 2:
                if (
                    review["criteria_checked"]
                    and review["verdict"] == "CHANGES_REQUESTED"
                    and review["summary"] != target.get("output_tail")
                ):
                    available[ag] = dict(target, rejected=True, output_tail=review["summary"])
                elif (
                    integ.get("status") == "TEST_FAILED"
                    and integ.get("output_tail", "") != target.get("output_tail")
                ):
                    available[ag] = dict(target, rejected=False, output_tail=integ.get("output_tail", ""))
            if count >= 2:
                available.clear()
            if isinstance(state.get("timing"), dict):
                state["timing"]["total_seconds"] = round(float(state["timing"].get("total_seconds", 0.0)) + res["seconds"], 3)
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
                            "review_mode": ctx.get("review_mode", "fast"),
                            "integration_branch": ctx.get("integration_branch", ""),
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
            req_mode = data.get("review_mode")
            loaded = await asyncio.to_thread(transact, self.root, {"op": "read", "id": pid})
            project = loaded.get("project")
            if not project:
                raise Blocked("NOT_FOUND")
            quotas = await self._snapshot_quotas()
            norm_q = self._norm_quotas(quotas)
            plan = await asyncio.to_thread(
                orchestrator.build_project_plan,
                project,
                loaded.get("global_notes", []),
                task_ids,
                quotas=norm_q,
                review_mode=req_mode,
            )
            mode = plan["review_mode"]
            agents_needed = {a["agent"] for a in plan["assignments"]}
            reviewers_needed = {peer_of(a["agent"]) for a in plan["assignments"]} if mode == "deep" else set()
            quota_issues = []

            gq = quotas.get("google")
            g3p = quotas.get("google_3p")
            g_ok = bool(gq and gq.get("window", 0) >= 5 and gq.get("weekly", 0) >= 5) or bool(
                g3p and g3p.get("window", 0) >= 10 and g3p.get("weekly", 0) >= 10
            )
            cq = quotas.get("codex")
            c_ok = bool(cq and not cq.get("low") and min(cq.get("window", 0), cq.get("weekly", 0)) >= 10)

            if "Gemini" in agents_needed and not g_ok:
                quota_issues.append("AGY_QUOTA")
            if "Codex" in agents_needed and not c_ok:
                quota_issues.append("CODEX_BUDGET")
            if mode == "deep":
                if "Gemini" in reviewers_needed and not g_ok and "AGY_QUOTA" not in quota_issues:
                    quota_issues.append("REVIEWER_QUOTA")
                if "Codex" in reviewers_needed and not c_ok and "CODEX_BUDGET" not in quota_issues:
                    quota_issues.append("REVIEWER_QUOTA")

            self.pending_plan = {**plan, "quotas": quotas, "quota_issues": quota_issues}
            return {
                "digest": plan["digest"],
                "run_id": plan["run_id"],
                "review_mode": mode,
                "repo_root": plan["repo_root"],
                "workspace_root": plan["workspace_root"],
                "base_branch": plan["base_branch"],
                "test_preset": plan["test_preset"],
                "memory_counts": plan["memory_counts"],
                "assignments": plan["assignments"],
                "token_estimate": plan.get("token_estimate"),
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

            current = await asyncio.to_thread(transact, self.root, {"op": "read", "id": plan["project_id"]})
            if not current.get("project") or current["project"]["rev"] != plan["project_rev"] or self.pending_plan is not plan:
                raise Blocked("CONSENT_REQUIRED")
            self.pending_plan = None
            ticket = secrets.token_hex(12)
            self.live_run = {
                "ticket": ticket,
                "project_id": plan["project_id"],
                "run_id": plan["run_id"],
                "review_mode": plan.get("review_mode", "fast"),
                "integration_branch": "",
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
            return {"active": (not s["done"]) or self.busy(), "run": s}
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
            target_pid = data.get("project_id")
            existing_proj = None
            if target_pid is not None:
                loaded = await asyncio.to_thread(transact, self.root, {"op": "read", "id": target_pid})
                existing_proj = loaded.get("project")
                if not existing_proj:
                    raise Blocked("NOT_FOUND")
            else:
                loaded = await asyncio.to_thread(transact, self.root, {"op": "read"})
            quotas = await self._snapshot_quotas()
            norm_q = self._norm_quotas(quotas)
            draft = await asyncio.to_thread(
                planner.draft_plan,
                instruction,
                existing_global_notes=loaded.get("global_notes", []),
                existing_project=existing_proj,
                quotas=norm_q,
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
        if op == "inspect-run":
            from .studio import transact
            from .worktree import inspect_branch_diff

            pid = data.get("project_id")
            branch = (data.get("branch") or "").strip()
            loaded = await asyncio.to_thread(transact, self.root, {"op": "read", "id": pid})
            project = loaded.get("project")
            if not project:
                raise Blocked("NOT_FOUND")
            repo_raw = ((project.get("runner") or {}).get("repo_path") or "").strip()
            if not repo_raw:
                raise Blocked("REPO_NOT_CONFIGURED")
            if not branch:
                # Pick latest recorded integration branch
                for r in reversed(project.get("runs", [])):
                    if r.get("integration_branch"):
                        branch = r["integration_branch"]
                        break
            if not branch:
                raise Blocked("BRANCH_NOT_FOUND")
            return await asyncio.to_thread(inspect_branch_diff, repo_raw, branch)
        if op == "promote-preview":
            from .studio import transact
            from .worktree import inspect_branch_diff

            pid = data.get("project_id")
            branch = (data.get("branch") or "").strip()
            loaded = await asyncio.to_thread(transact, self.root, {"op": "read", "id": pid})
            project = loaded.get("project")
            if not project:
                raise Blocked("NOT_FOUND")
            cfg = project.get("runner") or {}
            repo_raw = (cfg.get("repo_path") or "").strip()
            if not repo_raw:
                raise Blocked("REPO_NOT_CONFIGURED")
            if not branch:
                for r in reversed(project.get("runs", [])):
                    if r.get("integration_branch"):
                        branch = r["integration_branch"]
                        break
            if not branch:
                raise Blocked("BRANCH_NOT_FOUND")
            info = await asyncio.to_thread(inspect_branch_diff, repo_raw, branch)
            core = {
                "project_id": project["id"],
                "repo_root": info["repo_root"],
                "base_branch": info["base_branch"],
                "branch": info["branch"],
                "commit": info["commit"],
                "files": info["files"],
                "test_preset": cfg.get("test_preset", "unittest"),
            }
            digest = hashlib.sha256(
                json.dumps(core, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("utf-8")
            ).hexdigest()[:24]
            self.pending_promote = {**core, "digest": digest}
            return {**info, "test_preset": core["test_preset"], "digest": digest}
        if op == "promote-apply":
            from . import orchestrator
            from .studio import transact
            from .worktree import promote_to_main

            if self.busy():
                raise Blocked("BUSY")
            if data.get("confirm") is not True or not self.pending_promote or data.get("digest") != self.pending_promote["digest"]:
                raise Blocked("CONSENT_REQUIRED")
            plan = self.pending_promote
            self.pending_promote = None
            test_cmd = orchestrator.preset_test_cmd(plan["test_preset"])
            res = await asyncio.to_thread(promote_to_main, plan["repo_root"], plan["branch"], test_cmd)
            if res.get("ok"):
                cur = await asyncio.to_thread(transact, self.root, {"op": "read", "id": plan["project_id"]})
                proj = cur.get("project")
                if proj:
                    await asyncio.to_thread(
                        transact,
                        self.root,
                        {
                            "op": "record_promote",
                            "id": proj["id"],
                            "rev": proj["rev"],
                            "branch": plan["branch"],
                            "commit": res.get("commit", ""),
                            "target_branch": res.get("target_branch", "main"),
                        },
                    )
            return res
        if op == "inspect-test-log":
            import re as _re

            branch = (data.get("branch") or "").strip()
            if not branch:
                raise Blocked("BAD_INPUT")
            slug = _re.sub(r"[^A-Za-z0-9_.-]+", "_", branch).strip("_")[:90] or "latest"
            log_file = STATE / "test_logs" / f"{slug}.log"
            if not log_file.is_file():
                return {"branch": branch, "found": False, "text": ""}
            return {"branch": branch, "found": True, "text": log_file.read_text(encoding="utf-8", errors="replace")}
        if op == "open-folder":
            from .studio import transact
            from .worktree import inspect_repo

            pid = data.get("project_id")
            loaded = await asyncio.to_thread(transact, self.root, {"op": "read", "id": pid})
            project = loaded.get("project")
            if not project:
                raise Blocked("NOT_FOUND")
            repo_raw = ((project.get("runner") or {}).get("repo_path") or "").strip()
            if not repo_raw:
                raise Blocked("REPO_NOT_CONFIGURED")
            info = await asyncio.to_thread(inspect_repo, repo_raw)
            if os.name == "nt":
                subprocess.Popen(["explorer.exe", info["root"]], shell=False)
            return {"ok": True, "path": info["root"]}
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
