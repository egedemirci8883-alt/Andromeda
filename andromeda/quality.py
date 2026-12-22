"""Module planning and local checks. Nothing supplied by an MCP caller is executed."""
import ast
import hashlib
import json
import re
from subprocess import SubprocessError
from graphlib import TopologicalSorter, CycleError
from . import hybrid, work
from .core import STATE, ROOT, Blocked
from .bridge import store

LIB = ROOT / "components"
IDENT = re.compile(r"[a-z][a-z0-9_]{0,63}")
ALLOWED = set("math decimal re csv io collections typing copy functools json dataclasses itertools __future__".split())


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def catalogue():
    try:
        records = json.loads((LIB/"manifest.json").read_text(encoding="utf-8"))
        if isinstance(records, dict):
            return {n: v for n, v in records.items() if IDENT.fullmatch(n) and isinstance(v, dict)}
    except (OSError, ValueError):
        pass
    return {}


def component(name, contract):
    record = catalogue().get(name)
    if not record or record.get("contract") != digest(contract):
        return None
    path = LIB / (name + ".py")
    try:
        if path.is_symlink() or path.resolve().parent != LIB.resolve():
            return None
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() == record.get("source"):
            return raw.decode("utf-8")
    except (OSError, UnicodeError):
        pass
    return None


def history(root=STATE, update=None):
    with store(root) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS module_quality
            (signature TEXT PRIMARY KEY, attempts INTEGER, passes INTEGER, repairs INTEGER)""")
        if update:
            contract, model, passed, repaired = update
            db.execute("""INSERT INTO module_quality VALUES (?,1,?,?)
                ON CONFLICT(signature) DO UPDATE SET attempts=attempts+1,
                passes=passes+excluded.passes, repairs=repairs+excluded.repairs""",
                (digest(model+"\n"+contract), int(passed), int(repaired and passed)))
        return {k:(a,b,c) for k,a,b,c in db.execute("SELECT * FROM module_quality")}


def summary(root=STATE):
    rows = history(root).values()
    return dict(components=sorted(catalogue()), attempts=sum(a for a,b,c in rows),
                passes=sum(b for a,b,c in rows), repaired=sum(c for a,b,c in rows))


def plan(modules, root=STATE):
    if not isinstance(modules, list) or not 1 <= len(modules) <= 40:
        raise Blocked("BAD_INPUT")
    graph, specs = {}, {}
    for item in modules:
        if not isinstance(item, dict):
            raise Blocked("BAD_INPUT")
        name, contract, needs = item.get("name"), item.get("contract"), item.get("needs", [])
        if (not isinstance(name,str) or not IDENT.fullmatch(name) or name in graph
            or not isinstance(contract,str) or not contract.strip() or len(contract)>10000
            or not isinstance(needs,list) or len(needs)>40
            or not all(isinstance(n,str) and IDENT.fullmatch(n) for n in needs)
            or len(set(needs))!=len(needs) or item.get("risk","routine") not in ("routine","money","critical")):
            raise Blocked("BAD_INPUT")
        graph[name], specs[name] = needs, item
    if any(dep not in graph for deps in graph.values() for dep in deps):
        raise Blocked("MISSING_DEPENDENCY")
    try:
        order = list(TopologicalSorter(graph).static_order())
    except CycleError:
        raise Blocked("DEPENDENCY_CYCLE") from None
    stats = history(root)
    result = dict(order=order, local=[], workers=[], codex=[], reasons={})
    for name in order:
        spec = specs[name]
        contract = spec["contract"]
        a,b,_ = stats.get(digest("super\n"+contract), (0,0,0))
        if (graph[name] or spec.get("risk")=="critical" or hybrid.SENSITIVE.search(contract)
            or work.PRIVATE.search(contract) or len(contract)>2800 or "\0" in contract):
            route, reason = "codex","integration_or_critical"
        elif component(name, contract) is not None:
            route, reason = "local","exact_match"
        elif spec.get("risk")=="money" or hybrid.classify(contract,"","python","auto",strict=True,level="routine")["owner"]=="codex":
            route, reason = "codex","policy"
        elif a >= 3 and b*3 < a*2:
            route, reason = "codex","prior_failures"
        else:
            route, reason = "workers","independent"
        result[route].append(name)
        result["reasons"][name] = reason
    return result


def consolidate(routes, passed):
    """Missing evidence counts as a failure. Combine repairs and integration once."""
    return [n for n in routes["order"] if n in routes["codex"] or passed.get(n) is not True]


def inspect_source(source, entry, args, needs=(), integer=False):
    """Diagnostic checks only. Never use this as a sandbox."""
    if (not isinstance(source,str) or len(source)>40000 or not isinstance(entry,str)
        or not IDENT.fullmatch(entry) or not isinstance(args,(list,tuple)) or not isinstance(needs,(list,tuple))
        or not all(isinstance(x,str) and IDENT.fullmatch(x) for x in (*args,*needs))):
        return ["BAD_INPUT"]
    try:
        tree = ast.parse(source)
        compile(tree, "<module>", "exec")
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return ["SYNTAX"]
    issues, imports = set(), set()
    matches = [n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name==entry]
    if len(matches)!=1:
        issues.add("ENTRY")
    else:
        fn = matches[0].args
        if ([a.arg for a in fn.posonlyargs+fn.args]!=list(args) or fn.vararg or fn.kwarg or fn.kwonlyargs):
            issues.add("SIGNATURE")
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef,ast.Import,ast.ImportFrom)):
            continue
        if isinstance(node,ast.Expr) and isinstance(node.value, ast.Constant):
            continue
        if (isinstance(node,ast.If) and isinstance(node.test,ast.Compare)
            and ast.dump(node.test)==ast.dump(ast.parse("__name__ == '__main__'",mode="eval").body)
            and not node.orelse):
            continue
        if isinstance(node,(ast.Assign,ast.AnnAssign)) and not any(isinstance(v,ast.Call) for v in ast.walk(node)):
            continue
        issues.add("TOP_LEVEL")
    for node in ast.walk(tree):
        if isinstance(node,ast.Import):
            imports.update(a.name for a in node.names)
        if isinstance(node,ast.ImportFrom):
            imports.add(node.module or "")
            if node.level or any(x.name=="*" for x in node.names):
                issues.add("IMPORT")
        if isinstance(node,ast.Name) and node.id in {"open","exec","eval","compile","__import__","input","breakpoint"}:
            issues.add("DYNAMIC")
        if integer and (isinstance(node,ast.Div) or isinstance(node,ast.Constant) and isinstance(node.value,float)
                        or isinstance(node,ast.Name) and node.id=="float"):
            issues.add("FLOAT")
    if imports-ALLOWED-set(needs):
        issues.add("IMPORT")
    if set(needs)-imports:
        issues.add("DEPENDENCY")
    return sorted(issues)


def add_guard(source, entry, argument, kind, error):
    """Only for explicitly declared argument types and error codes. Retest before use."""
    if (kind not in ("list","str","int","dict") or not IDENT.fullmatch(argument)
        or not re.fullmatch("[A-Z][A-Z_0-9]{0,39}", error)):
        raise Blocked("BAD_INPUT")
    tree = ast.parse(source)
    matches = [f for f in tree.body if isinstance(f,ast.FunctionDef) and f.name==entry]
    if (len(matches)!=1 or argument not in [a.arg for a in matches[0].args.args]
        or argument in ("type",kind,"ValueError")):
        raise Blocked("BAD_INPUT")
    fn = matches[0]
    pos = int(ast.get_docstring(fn) is not None)
    guard = ast.parse(f"if type({argument}) is not {kind}:\n    raise ValueError({error!r})").body[0]
    if pos==len(fn.body) or ast.dump(fn.body[pos]) != ast.dump(guard):
        fn.body.insert(pos,guard)
    return ast.unparse(tree)+"\n"


def verify(source, spec, run_tests, guard=None):
    """run_tests is a trusted local harness, never an MCP parameter."""
    def evaluate(code):
        issues = inspect_source(code, **spec)
        if issues:
            return {"issues":issues, "passed":False}
        report = run_tests(code)
        return dict(report, passed=report.get("count",0)>0 and report.get("failures")==[])
    before = evaluate(source)
    if before["passed"] or not guard or before.get("issues"):
        return source, dict(before=before,passed=before["passed"],repaired=False)
    candidate = add_guard(source, spec["entry"], *guard)
    after = evaluate(candidate)
    return (candidate if after["passed"] else source), dict(
        before=before, after=after, passed=after["passed"], repaired=after["passed"])


def review_batch(modules, sources, run_tests, root=STATE, fresh=()):
    """Trusted host supplies reviewed sources, contracts, tests and fresh inference IDs.

    run_tests(name, code) runs only in a host-approved test environment.
    Only new worker outputs count toward routing statistics. Do not learn from replays.
    """
    routes = plan(modules, root)
    specs = {m["name"]:m for m in modules}
    accepted, reports = {}, {}
    for name in routes["local"] + routes["workers"]:
        item = specs[name]
        contract = item["contract"]
        local = name in routes["local"]
        src = component(name,contract) if local else sources.get(name)
        if not src or not item.get("entry") or "args" not in item:
            continue
        spec = dict(entry=item["entry"], args=item["args"],
                    integer=item.get("integer",item.get("risk")=="money"))
        try:
            code, report = verify(src,spec,lambda text: run_tests(name,text),
                                  None if local else item.get("guard"))
        except (TimeoutError, SubprocessError, OSError, Blocked, ValueError, RecursionError):
            report = dict(passed=False,repaired=False,issues=["CHECK_FAILED"])
        reports[name] = report
        if report["passed"]:
            accepted[name] = code
        if not local and name in fresh:
            history(root,(contract,"super",report["passed"],report["repaired"]))
    pending = consolidate(routes,{name:True for name in accepted})
    return dict(accepted=accepted,reports=reports,codex=pending)

