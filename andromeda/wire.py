import re
import unicodedata

_OPS = frozenset({"REQ", "READY", "BLOCK", "REVIEW", "DONE"})
_REF_RE = re.compile(r"M[1-9][0-9]{0,5}")
_TASK_RE = re.compile(r"T[1-9][0-9]{0,2}")
_BAD_CATS = frozenset({"Cc", "Cf", "Zl", "Zp", "Cs"})


def encode(task: int, op: str, refs: list[str], body: str) -> str:
    if type(task) is not int or not (1 <= task <= 500):
        raise ValueError("invalid task")
    if not isinstance(op, str) or op not in _OPS:
        raise ValueError("invalid op")
    if not isinstance(refs, list) or len(refs) > 8:
        raise ValueError("invalid refs")
    seen: set[str] = set()
    for r in refs:
        if not isinstance(r, str) or not _REF_RE.fullmatch(r) or r in seen:
            raise ValueError("invalid ref")
        seen.add(r)
    if not isinstance(body, str) or len(body) > 240:
        raise ValueError("invalid body")
    if body and (body[0].isspace() or body[-1].isspace()):
        raise ValueError("invalid body whitespace")
    if any(unicodedata.category(c) in _BAD_CATS for c in body):
        raise ValueError("invalid body character")
    head = f"T{task} {op} {','.join(refs) if refs else '-'}"
    return f"{head} | {body}" if body else head


def decode(line: str) -> dict[str, int | str | list[str]]:
    if not isinstance(line, str):
        raise ValueError("invalid line")
    head, sep, body = line.partition(" | ")
    if sep and not body:
        raise ValueError("empty body")
    parts = head.split(" ")
    if len(parts) != 3:
        raise ValueError("invalid header")
    t_str, op, r_str = parts
    if not _TASK_RE.fullmatch(t_str):
        raise ValueError("invalid task")
    task = int(t_str[1:])
    refs = [] if r_str == "-" else r_str.split(",")
    if encode(task, op, refs, body) != line:
        raise ValueError("non-canonical line")
    return {"task": task, "op": op, "refs": refs, "body": body}
