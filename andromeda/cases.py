"""Bounded Turkish regression datasets. Treat model output as data throughout."""
import json
import re
import time
from . import cloud, hybrid, work
from .core import Blocked

RULES=(("yazım hatalarını düzelt","local"),("sadeleştir","local"),("yeniden yaz","local"),
       ("özetle","lightning"),("sınıflandır","lightning"),("sınav","lightning"),
       ("Python","super"),("birim test","super"),("dokümantasyon","super"),("rapor","super"))


def plan(theme,repair=False):
    if not isinstance(theme,str) or not re.fullmatch(r"[a-zA-ZçğıöşüÇĞİÖŞÜ ]{3,40}",theme):
        raise Blocked("BAD_INPUT")
    theme=" ".join(theme.split())
    if len(theme)<3 or hybrid.classify(theme,"","report","auto")["owner"]!="andromeda":
        raise Blocked("BAD_INPUT")
    return dict(owner="andromeda",model="super",tool="cases",theme=theme,repair=repair,
                version=hybrid.VERSION,limit=1100)


def specification(theme,indices):
    return (f"Konu: {theme}. Türkçe bir görev yönlendiricisi için doğal, gerçekçi ve bağımsız kullanıcı komutları yaz. "
            f"Her komut {theme} sözcüğünü ve o satırın zorunlu ifadesini aynen içersin. "
            "Her komut 9 ile 22 kelime olsun. Diğer satırların zorunlu ifadelerini, model adlarını, "
            "kişi adı ve özel bilgileri kullanma. Her komut aynı tema içinde farklı bir iş istesin. "
            "Yalnızca JSON metin dizisi döndür. Numaralandırma, başlık veya açıklama ekleme. "
            "Her ifade için sırayla tek bir komut üret. Zorunlu ifadeler: "+
            json.dumps([RULES[i][0] for i in indices],ensure_ascii=False))


def parse(text):
    clean=re.sub(r"^\x60{3}(?:json)?\s*|\s*\x60{3}$","",text.strip(),flags=re.I)
    try:
        values=json.loads(clean)
    except (ValueError,RecursionError):
        return []
    return values if isinstance(values,list) else []


def validate(theme,values):
    rows,failed,fixed=[],{},0
    for i,(phrase,expected) in enumerate(RULES):
        raw=values[i] if i<len(values) and isinstance(values[i],str) else ""
        text=" ".join(re.sub(r"^\s*(?:[-*]|\d+[.)])\s+","",raw).split())
        if not text or text.startswith(("=","+","-","@")) or len(text)>450 or hybrid.SENSITIVE.search(text) or work.PRIVATE.search(text):
            failed[i]="invalid"
            continue
        norm=text.casefold()
        if phrase.casefold() not in norm or sum(p.casefold() in norm for p,_ in RULES)!=1:
            failed[i]="keyword"
            continue
        if theme.casefold() not in norm:
            text=f"{theme.capitalize()} konulu atölye çalışmamız için {text}"
        elif len(text.split())<9:
            text=f"Hafta sonu düzenlenecek atölye için {text}"
        if not 9<=len(text.split())<=22 or re.search(r"\b(local|lightning|super|codex)\b",text,re.I):
            failed[i]="length_or_label"
            continue
        try:
            actual=work.route(dict(text=text),strict=True).get("model","codex")
        except Blocked:
            actual=None
        if actual!=expected:
            failed[i]="routing"
            continue
        fixed+=int(raw!=text)
        rows.append([str(i+1),text,expected])
    return rows,failed,fixed


async def generate(job,p,progress):
    job.record("RUNNING")
    theme=p["theme"]
    requests=0
    tokens=0
    async def ask(indices):
        nonlocal requests,tokens
        requests+=1
        messages=[dict(role="system",content='Output only a JSON list of strings, one per requested item. No objects.'),
                  dict(role="user",content=specification(theme,indices))]
        raw,used,finish=await cloud.complete("super",messages,limit=p["limit"],direct=True)
        tokens=tokens+used if type(tokens)==type(used)==int else None
        return parse(raw) if finish!="length" else []

    values=await ask(range(10))
    rows,fail,fixed=validate(theme,values)
    initially=len(fail)
    if fail and p["repair"]:
        values=(values+[None]*10)[:10]
        try:
            retry=await ask(sorted(fail))
        except Blocked:
            retry=[]
            tokens=None
        for i,replacement in zip(sorted(fail),retry):
            values[i]=replacement
        rows,fail,fixed=validate(theme,values)
    job.record("TESTING")
    check=dict(passed=len(rows),failed={str(i+1):v for i,v in fail.items()},
               fixed=fixed+initially-len(fail),requests=requests,local_fixes=fixed,repaired=initially-len(fail))
    issue="CHECK_FAILED" if fail else None
    data=dict(id=job.id,at=int(time.time()),title="Yönlendirme testleri · "+theme,tool="cases",
              model="super",critic=None,audit="off",origin=None,version=hybrid.VERSION,
              tokens=tokens,issue=issue,validation=check,
              files={"senaryolar.csv":work.table([["Sıra","Komut","Beklenen model"],*rows])})
    target=work.folder(job.root)
    target.mkdir(exist_ok=True)
    dest=target/(job.id+".json")
    tmp=dest.with_suffix(".tmp")
    with tmp.open("x",encoding="utf-8") as f:
        json.dump(data,f,ensure_ascii=False)
    tmp.replace(dest)
    progress.update(artifact=data)
    return job.record("BLOCKED" if issue else "DONE",tokens=tokens,passed=len(rows),total=10)
