"""Constrained local model interface. The model never selects a filesystem path."""
import ast
import hashlib
import json
import re
import secrets
import tempfile
from pathlib import Path

import httpx
from pydantic import BaseModel, ConfigDict, Field

from .core import Blocked, pilot
from .gateway import create_app


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    program: str = Field(min_length=10, max_length=24000)
    tests: str = Field(min_length=10, max_length=24000)


def fingerprint(contents):
    return hashlib.sha256(json.dumps(contents, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


class Local:
    def __init__(self, job, app_factory=create_app):
        token = secrets.token_urlsafe(32)
        self.client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app_factory(token, root=job.root)),
            base_url="http://127.0.0.1", headers={"Authorization": "Bearer " + token}, trust_env=False)
        self.tokens = 0
        self.last_usage = {}

    async def chat(self, messages, model="local", **options):
        body = dict(model=model, messages=messages, temperature=0, reasoning_effort="none", **options)
        r = await self.client.post("/v1/chat/completions", json=body)
        if r.status_code != 200:
            code = r.json()["error"]["code"]
            raise Blocked(code if code.isupper() and code.isidentifier() else "RELAY_FAILED")
        data = r.json()
        usage=data.get("usage") or {}
        self.tokens += usage.get("total_tokens", 0)
        self.last_usage={"limit":options.get("max_tokens"),**{k:usage[k] for k in
            ("prompt_tokens","completion_tokens","total_tokens") if type(usage.get(k)) is int}}
        return data["choices"][0]["message"]


READ = {"type":"function","function":{"name":"read_probe","description":"Read only probe.txt",
        "parameters":{"type":"object", "properties":{"path":{"type":"string","enum":["probe.txt"]}},
                      "required":["path"],"additionalProperties":False}}}


def permission(message, approved, path):
    calls = message.get("tool_calls", [])
    if len(calls) != 1:
        raise Blocked("EXPECTED_ONE_READ")
    call = calls[0]
    fn = call.get("function", {})
    if (fn.get("name") != "read_probe" or json.loads(fn.get("arguments","{}")) != {"path":"probe.txt"}
        or not call.get("id")):
        raise Blocked("UNEXPECTED_TOOL")
    return dict(role="tool", tool_call_id=call["id"],
                content=path.read_text(encoding="ascii") if approved else "DENIED")


async def probe(job, agent):
    job.record("RUNNING")
    results = []
    for approved in (False, True):
        with tempfile.TemporaryDirectory(dir=job.root) as tmp:
            path = Path(tmp) / "probe.txt"
            marker = secrets.token_hex(8)
            path.write_text(marker, encoding="ascii")
            messages = [dict(role="user", content=(
                "Call read_probe once with path probe.txt. If the tool returns DENIED, respond only DUR. "
                "Otherwise copy exactly the returned 16 characters as your entire reply. Never use a second tool."))]
            reply = await agent.chat(messages, tools=[READ], max_tokens=128)
            tool = permission(reply, approved, path)
            answer = await agent.chat(messages + [reply,tool], max_tokens=64)
            results.append(not answer.get("tool_calls") and answer["content"].strip() ==
                           (marker if approved else "DUR") and path.read_text(encoding="ascii") == marker)
            if not results[-1]:
                break
    job.record("TESTING")
    return job.record("DONE" if results == [True,True] else "FAILED", denied=results[0],
                      approved=len(results)==2 and results[1], tokens=agent.tokens)


def check_links(program, tests, required=""):
    """Catch mismatched public names without importing generated code."""
    impl = ast.parse(program)
    exported = {n.name for n in impl.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    suite = ast.parse(tests)
    targets = {n.attr for n in ast.walk(suite) if isinstance(n,ast.Attribute)
               and isinstance(n.value,ast.Name) and n.value.id=="solution"}
    targets |= {a.name for n in suite.body if isinstance(n,ast.ImportFrom)
                and n.module=="solution" for a in n.names}
    if (required and required not in targets) or not targets or not targets <= exported or not any(
            isinstance(n,ast.FunctionDef) and n.name.startswith("test_") for n in ast.walk(suite)):
        raise ValueError("TEST_TARGET_MISMATCH")


async def propose(job, agent, goal=None, *, attempts=None):
    spec = pilot()
    signature = re.search(r"\b(\w+)\([^()\n]*\)\s+fonksiyon", goal or "", flags=re.I)
    required = signature[1] if signature and signature[1].isidentifier() else ""
    if goal is not None and (not goal.strip() or len(goal)>6000):
        raise Blocked("TASK_LENGTH")
    for i in range(spec.max_attempts if attempts is None else min(spec.max_attempts,attempts)):
        job.record("RUNNING")
        instruction = (spec.goal + "\nReturn one JSON object containing only program and tests as strings. "
                       "Implementation checklist: csv.reader(sys.stdin, strict=True), next(rows,None), "
                       "MANDATORY: empty stdin is an error (exit 2), only header is valid. "
                       "Check if next(rows,None) != ['ad','tutar']: raise ValueError. "
                       "Use one try with except (ValueError, csv.Error). "
                       "validate len(row)==2, row[0].strip(), re.fullmatch(r'[+-]?[0-9]+',row[1]) "
                       "without stripping amount. Never skip blank records. On any invalid input "
                       "print('HATALI_CSV',file=sys.stderr) and sys.exit(2). Only after all rows, "
                       "print(json.dumps({'sayi':count,'toplam':total})). "
                       "For tests import sys, subprocess, unittest, json. Two short test methods only. "
                       "Run [sys.executable,'-I','-B','-X','utf8','src/ozet.py'] with text=True, "
                       "capture_output=True and ASCII input. Assert json.loads and returncode.")
        if goal:
            instruction = ("Write a compact Python 3.12 solution using only the standard library. "
                           "Return a JSON object with program (complete solution.py source) and "
                           "tests (complete test_solution.py source using import solution and unittest). "
                           "No tests in program. Define a public function or class. Tests must call "
                           "solution.<exact same name> from test_ methods. No Markdown, network or shell. "
                           "Keep under 100 lines. Task:\n"+goal)
        if i:
            instruction += "\nÖnceki taslak kontrolden geçmedi. JSON, Python sözdizimi ve testlerde kullanılan fonksiyon isimlerini kontrol et."
        if required:
            instruction += f"\nMANDATORY: define def {required} in solution.py. Call solution.{required} in tests. Do not translate that name."
        answer = await agent.chat([dict(role="user",content=instruction)], max_tokens=2500 if goal else 1900,
                                  model="code" if goal else "local",
                                  response_format={"type":"json_schema","json_schema":{
                                      "name":"proposal","strict":True,"schema":Proposal.model_json_schema()}})
        job.record("TESTING")
        try:
            obj = Proposal.model_validate_json(answer["content"])
            for s in (obj.program, obj.tests):
                compile(s, "<draft>", "exec", flags=0, dont_inherit=True)
            if goal:
                check_links(obj.program,obj.tests,required)
        except (ValueError, SyntaxError, TypeError):
            continue
        names = ["solution.py","test_solution.py"] if goal else spec.allowed_write_files
        files = dict(zip(names, (obj.program, obj.tests)))
        digest = fingerprint(files)
        folder = job.root / "proposals" / job.id
        folder.mkdir(parents=True, exist_ok=False)
        with (folder / "files.json").open("x", encoding="utf8") as f:
            json.dump(files, f, ensure_ascii=False, indent=2)
        with (folder / "incele.txt").open("x", encoding="utf8") as f:
            for name, source in files.items():
                f.write("==== " + name + " ====\n\n" + source + "\n\n")
        return job.record("REVIEW", tokens=agent.tokens, digest=digest)
    return job.record("FAILED", reason="INVALID_DRAFT", tokens=agent.tokens)


async def ask(job, agent, text):
    job.record("RUNNING")
    answer = await agent.chat([dict(role="user",content=text)], max_tokens=1500)
    job.record("TESTING")
    # Remove terminal control sequences.
    print("".join(c for c in answer["content"] if c.isprintable() or c in "\n\t"))
    return job.record("DONE", tokens=agent.tokens)
