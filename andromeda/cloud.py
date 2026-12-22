"""Direct, opt-in NVIDIA NIM calls for the desktop panel. No fallback or retries."""
import asyncio
import json
import os
from pathlib import Path

import httpx

from .core import Blocked, config

BASE = "https://integrate.api.nvidia.com/v1"
CLOUD = {"super":"nvidia/nemotron-3.5-super-vl-120b-a12b",
         "lightning":"nvidia/nemotron-3.5-lightning-30b-a3b",
         "ultra":"nvidia/nemotron-3-ultra-550b-a55b",
         "review":"mistralai/mistral-large-4-1t-a52b"}


def credential():
    key=os.environ.get("NVIDIA_API_KEY","").strip()
    if not key:
        try:
            source=Path.home()/".cline/data/settings/providers.json"
            s=json.loads(source.read_bytes())["providers"]["openai-compatible"]["settings"]
            if s["baseUrl"].rstrip("/")!=BASE:
                raise Blocked("NVIDIA_KEY")
            key=s["apiKey"].strip()
        except (AttributeError,ValueError,TypeError,KeyError,OSError):
            raise Blocked("NVIDIA_KEY") from None
    if not key.startswith("nvapi-") or not key.isascii() or any(i.isspace() for i in key):
        raise Blocked("NVIDIA_KEY")
    return key


def catalog():
    try:
        credential()
        connected=True
    except Blocked:
        connected=False
    reg=config()
    return {name:{"id":mid,"configured":connected and name in reg.profiles and
                 reg.profiles[name].enabled and reg.profiles[name].provider=="nvidia" and reg.profiles[name].model==mid}
            for name,mid in CLOUD.items()}


async def complete(name, messages, *, limit=2048, progress=None, transport=None, direct=False):
    if not isinstance(name,str) or name not in CLOUD:
        raise Blocked("UNKNOWN_PROFILE")
    p=config().profiles.get(name)
    if not p or not p.enabled or p.provider!="nvidia" or p.model!=CLOUD[name]:
        raise Blocked("PROFILE_DISABLED")
    if not isinstance(limit,int) or not 1<=limit<=3072:
        raise Blocked("TOKEN_LIMIT")
    body=dict(model=CLOUD[name], messages=messages, temperature=.2, max_tokens=limit, stream=True,
              stream_options={"include_usage":True})
    if direct:
        body["chat_template_kwargs"]={"enable_thinking":False}
    auth={"Authorization":"Bearer "+credential()}
    text=""
    tokens=None
    finish=None
    try:
        async with asyncio.timeout(115), httpx.AsyncClient(
                timeout=httpx.Timeout(85,connect=12),trust_env=False,transport=transport,
                follow_redirects=False) as client:
            async with client.stream("POST",BASE+"/chat/completions",headers=auth,json=body) as r:
                if progress is not None:
                    progress["usage"]={"limit":limit}
                    for header,key in (("x-ratelimit-remaining-tokens","remaining_rate_tokens"),
                                       ("x-ratelimit-remaining-requests","remaining_requests")):
                        value=r.headers.get(header,"")
                        if value.isdigit() and len(value)<18:
                            progress["usage"][key]=int(value)
                if r.status_code!=200:
                    raise Blocked("NVIDIA_"+str(r.status_code))
                async for line in r.aiter_lines():
                    if not line.startswith("data:"):
                        continue
                    value=line[5:].strip()
                    if value=="[DONE]":
                        break
                    if not value:
                        continue
                    part=json.loads(value)
                    if "error" in part:
                        raise Blocked("NVIDIA_STREAM")
                    usage=part.get("usage") or {}
                    if progress is not None:
                        progress["usage"].update({k:usage[k] for k in ("prompt_tokens","completion_tokens","total_tokens")
                                                  if type(usage.get(k)) is int})
                    if type(usage.get("total_tokens")) is int:
                        tokens=usage["total_tokens"]
                    for choice in part.get("choices",[]):
                        finish=choice.get("finish_reason") or finish
                        content=(choice.get("delta") or {}).get("content")
                        if isinstance(content,str):
                            text+=content
                            if progress is not None:
                                progress["text"]=text
                else:
                    if not finish:
                        raise Blocked("STREAM_INCOMPLETE")
    except (httpx.TimeoutException,TimeoutError):
        raise Blocked("NVIDIA_TIMEOUT") from None
    except (httpx.HTTPError,ValueError,TypeError):
        raise Blocked("NVIDIA_CONNECTION") from None
    if not text.strip():
        raise Blocked("NVIDIA_LENGTH" if finish=="length" else "EMPTY_RESPONSE")
    return text,tokens,finish


class DraftClient:
    def __init__(self,name,progress=None):
        self.name=name
        self.progress=progress
        self.tokens=None

    async def chat(self,messages,**opts):
        report={}
        text,self.tokens,finish=await complete(self.name,messages,limit=min(opts["max_tokens"],2500),progress=report)
        if self.progress is not None:
            self.progress["usage"]=report.get("usage",{})
        if finish=="length":
            raise Blocked("NVIDIA_LENGTH")
        text=text.strip()
        if text.startswith(chr(96)*3) and text.endswith(chr(96)*3):
            text=text.partition("\n")[2][:-3].strip()
        return {"content":text}


async def check(name):
    try:
        text,tokens,finish=await complete(name,[{"role":"user","content":"Reply with only OK."}],limit=192)
        return {"name":name,"http":200,"ok":text.strip().strip(".*").upper()=="OK",
                "tokens":tokens,"finish":finish}
    except Blocked as exc:
        return {"name":name,"error":str(exc)}
