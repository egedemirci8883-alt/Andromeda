"""Opt-in staged planning. No inference, filesystem reads of project code or execution."""
import ast
from . import quality, work
from .core import Blocked, STATE

def _index(modules, root):
    routes=quality.plan(modules,root)
    by={x["name"]:x for x in modules}
    for x in modules:
        api=x.get("api")
        if (not isinstance(api,str) or not api.strip() or len(api)>500 or "\n" in api
            or not isinstance(x.get("entry"),str) or not quality.IDENT.fullmatch(x["entry"])
            or not isinstance(x.get("args"),list)
            or not all(isinstance(k,str) and quality.IDENT.fullmatch(k) for k in x["args"])
            or not api.startswith(x["entry"]+"(") or len(x["args"])!=len(set(x["args"]))
            or not api.split("->")[0].replace(" ","").strip()==x["entry"]+"("+",".join(x["args"])+")"):
            raise Blocked("BAD_INTERFACE")
    return by,routes

def _names(values,by):
    if not isinstance(values,(list,tuple)) or not all(isinstance(n,str) and n in by for n in values):
        raise Blocked("BAD_INPUT")
    return set(values)

def _boundary(by,names):
    deps={k for n in names for k in by[n].get("needs",[])}-set(names)
    return [n for n in by if n in deps]

def _interfaces(by,names):
    return [n+"."+by[n]["api"] for n in _boundary(by,names)]

def _task(by,names,context):
    deps=_interfaces(by,names)
    return "\n".join([context,
        "Tek Python modülü içinde aşağıdaki saf işlevleri tam istenen adlarla yaz. "
        "Her işlev bağımsız olsun. Yardımcı işlev, örnek ve açıklama yazma. Kesin tamsayı hesabı kullan.",
        *(["Hazır işlevleri düz import ile çağır: "+", ".join(deps)] if deps else []),
        *[by[n]["contract"] for n in names]])

def stage(modules, verified=(), attempted=(), context="", root=STATE):
    """Return at most three independent functions per packet. Never resubmit failed work."""
    by,routes=_index(modules,root)
    ok=_names(verified,by)
    tried=_names(attempted,by)
    if not isinstance(context,str) or len(context)>1800:
        raise Blocked("BAD_INPUT")
    eligible=set(quality.plan([dict(x,needs=[]) for x in modules],root)["workers"])
    queue=[]; pending=[]; local=[]; codex=[]
    for n in routes["order"]:
        x=by[n]
        deps=set(x.get("needs",[]))
        if n in ok:
            if not deps<=ok:
                raise Blocked("UNVERIFIED_DEPENDENCY")
            continue
        if n in tried:
            codex.append(n)
            continue
        if n in routes["local"]:
            local.append(n)
            continue
        if deps and x.get("portable") is not True:
            codex.append(n)
            continue
        if x.get("risk","routine")!="routine" or n not in eligible:
            codex.append(n)
            continue
        if not deps<=ok:
            (codex if deps.intersection(codex) else pending).append(n)
            continue
        queue.append(n)
    batches=[]
    for n in queue:
        if any(by[d].get("risk","routine")!="routine" for d in by[n].get("needs",[])):
            codex.append(n)
            continue
        prev=batches[-1]["names"] if batches else []
        can_merge=len(prev)<3 and by[n]["entry"] not in [by[k]["entry"] for k in prev]
        for group in ([prev+[n],[n]] if prev and can_merge else [[n]]):
            text=_task(by,group,context)
            try:
                decision=work.route(dict(text=text,tool="python",complexity="routine"),strict=True)
            except Blocked:
                continue
            if decision["owner"]!="andromeda" or decision.get("model")!="super":
                continue
            packet=dict(names=group,text=text)
            if len(group)>1:batches[-1]=packet
            else:batches.append(packet)
            break
        else:
            codex.append(n)
    return dict(batches=batches,local=local,codex=codex,pending=pending)

def split(source,items):
    """Separate approved signatures, retaining only imports referenced by each definition."""
    if not isinstance(source,str) or len(source)>40000 or not 1<=len(items)<=3:
        raise Blocked("BAD_INPUT")
    try:
        tree=ast.parse(source)
        compile(tree,"<packet>","exec")
    except (SyntaxError,ValueError,RecursionError,OverflowError):
        return {}
    defs=[node for node in tree.body if isinstance(node,ast.FunctionDef)]
    imports=[node for node in tree.body if isinstance(node,(ast.Import,ast.ImportFrom))]
    result={}
    for item in items:
        name=item["name"]
        match=[f for f in defs if f.name==item["entry"]]
        if len(match)!=1 or match[0].decorator_list:
            continue
        fn=match[0]
        used={n.id for n in ast.walk(fn) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)}
        if any(f.name in used for f in defs if f!=fn):
            continue
        selected=[]
        for imp in imports:
            subset=[a for a in imp.names if (a.asname or a.name.split(".")[0]) in used]
            if isinstance(imp,ast.ImportFrom) and imp.module=="__future__":subset=imp.names
            if subset:
                selected.append(ast.Import(names=subset) if isinstance(imp,ast.Import)
                                else ast.ImportFrom(module=imp.module,names=subset,level=imp.level))
        try:
            part=ast.unparse(ast.Module(body=selected+[fn],type_ignores=[]))+"\n"
        except RecursionError:
            continue
        if not quality.inspect_source(part,item["entry"],item["args"],item.get("needs",[]),item.get("integer",False)):
            result[name]=part
    return result

def handoff(modules, verified, context="", ending="", root=STATE):
    """Keep full unresolved specs but send only direct interfaces of completed work."""
    by,routes=_index(modules,root)
    ok=_names(verified,by)
    for n in routes["order"]:
        if n in ok and not set(by[n].get("needs",[]))<=ok:
            ok.remove(n)
    names=[n for n in by if n not in ok]
    deps=_boundary(by,names)
    parts=[context]
    if deps:
        parts.append("Hazır: "+", ".join(_interfaces(by,names)))
    for n in names:
        x=by[n]
        needs=x.get("needs",[])
        parts.append(n+".py "+x["contract"]+(" [çağır: "+", ".join(needs)+"]" if needs else ""))
    parts.append(ending)
    return dict(names=names,interfaces=deps,prompt="\n".join(parts) if names else "")


def review(modules, sources, run_tests, root=STATE, fresh=()):
    """Trusted host only. Verify in dependency order, retaining only tested code.

    run_tests receives name, source and already verified dependency sources. It must
    run in the host's authorized environment. No execution tool is exposed to MCP.
    """
    by,routes=_index(modules,root)
    new=_names(fresh,by)
    accepted={}
    reports={}
    for name in routes["order"]:
        if name not in sources:
            continue
        item=by[name]
        needs=item.get("needs",[])
        if any(d not in accepted for d in needs):
            reports[name]=dict(passed=False,issues=["UNVERIFIED_DEPENDENCY"])
            continue
        spec=dict(entry=item["entry"],args=item["args"],needs=needs,integer=item.get("integer",False))
        def check(code):
            return run_tests(name,code,dict(accepted))
        try:
            code,report=quality.verify(sources[name],spec,check,item.get("guard"))
        except (TimeoutError,quality.SubprocessError,OSError,Blocked,ValueError,RecursionError):
            report=dict(passed=False,repaired=False,issues=["CHECK_FAILED"])
        reports[name]=report
        if report["passed"]:
            accepted[name]=code
        if name in new and item.get("risk","routine")=="routine":
            quality.history(root,(item["contract"],"super",report["passed"],report["repaired"]))
    return dict(accepted=accepted,reports=reports,
                codex=[name for name in routes["order"] if name not in accepted])

