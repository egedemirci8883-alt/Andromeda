"""Domain-based rotating leadership between peer engineers (Codex and Gemini).

Design principles (KARARLAR #28, DEVIR.md):
- Never invent or hardcode fabricated benchmark scores.
- Base leadership decisions strictly on:
  1. Hard quota guards (remaining window/weekly quota < 5% blocks or rotates).
  2. Verified local project outcomes (pass rate, first-try rate, median duration)
     once at least MIN_LOCAL_SAMPLES runs exist for each agent in the domain.
  3. Explicitly supplied comparable published benchmarks (same metric, both
     agents scored, cited source and ISO date).
  4. Otherwise mark decision explicitly as unverified_default with fair rotation.
- The non-leader engineer is automatically paired as peer reviewer.
"""
from __future__ import annotations

import math
import re
from statistics import median

from .core import Blocked

AGENTS = ("Codex", "Gemini")
DOMAINS = ("architecture", "backend", "frontend", "integration", "docs", "general")
DIFFICULTIES = ("simple", "standard", "complex")
DIFFICULTY_LABELS = {
    "simple": "Basit",
    "standard": "Orta",
    "complex": "Zor",
}
GEMINI_MODELS = (
    "gemini-4-hydrogen-low",
    "gemini-4-hydrogen-medium",
    "gemini-helium-low",
    "gemini-helium-medium",
    "gemini-helium-high",
    "gemini-4-neon-low",
    "gemini-4-neon-medium",
    "gemini-4-neon-high",
    "gemini-4-carbon-low",
    "gemini-4-carbon-medium",
    "gemini-4-carbon-high",
    "claude-sonnet-5-5-low",
    "claude-sonnet-5-5-medium",
    "claude-sonnet-5-5-high",
    "claude-opus-5-5-low",
    "claude-opus-5-5-medium",
)
GEMINI_MODEL_LABELS = {
    "gemini-4-hydrogen-low": "Gemini Hydrogen (Low)",
    "gemini-4-hydrogen-medium": "Gemini Hydrogen (Medium)",
    "gemini-helium-low": "Gemini Helium (Low)",
    "gemini-helium-medium": "Gemini Helium (Medium)",
    "gemini-helium-high": "Gemini Helium (High)",
    "gemini-4-neon-low": "Gemini Neon (Low)",
    "gemini-4-neon-medium": "Gemini Neon (Medium)",
    "gemini-4-neon-high": "Gemini Neon (High)",
    "gemini-4-carbon-low": "Gemini Carbon (Low)",
    "gemini-4-carbon-medium": "Gemini Carbon (Medium)",
    "gemini-4-carbon-high": "Gemini Carbon (High)",
    "claude-sonnet-5-5-low": "Antigravity · Claude Sonnet 5.5 (Low · 2. Havuz)",
    "claude-sonnet-5-5-medium": "Antigravity · Claude Sonnet 5.5 (Medium · 2. Havuz)",
    "claude-sonnet-5-5-high": "Antigravity · Claude Sonnet 5.5 (High · 2. Havuz)",
    "claude-opus-5-5-low": "Antigravity · Claude Opus 5.5 (Low · 2. Havuz)",
    "claude-opus-5-5-medium": "Antigravity · Claude Opus 5.5 (Medium · 2. Havuz)",
}
CODEX_EFFORTS = ("low", "medium", "high")
CODEX_EFFORT_LABELS = {
    "low": "Codex (low · en az token)",
    "medium": "Codex (medium)",
    "high": "Codex (high)",
}
CONSERVE_QUOTA_PCT = 25
DOMAIN_LABELS = {
    "architecture": "Mimari",
    "backend": "Arka uç",
    "frontend": "Arayüz",
    "integration": "Entegrasyon",
    "docs": "Belge",
    "general": "Genel",
}
DEFAULT_DOMAIN_ORDER = {
    "architecture": "Codex",
    "integration": "Codex",
    "backend": "Codex",
    "frontend": "Gemini",
    "docs": "Gemini",
    "general": "Codex",
}

MIN_LOCAL_SAMPLES = 3
RATE_MARGIN = 0.05
DURATION_MARGIN = 0.15
LOW_QUOTA_PCT = 5
_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def peer_of(agent: str) -> str:
    if agent not in AGENTS:
        raise Blocked("BAD_INPUT")
    return "Gemini" if agent == "Codex" else "Codex"


def validate_domain(domain: str) -> str:
    if not isinstance(domain, str) or domain not in DOMAINS:
        raise Blocked("BAD_INPUT")
    return domain


def validate_difficulty(difficulty: str) -> str:
    if not isinstance(difficulty, str) or difficulty not in DIFFICULTIES:
        raise Blocked("BAD_INPUT")
    return difficulty


def validate_model_override(agent: str, override: str | None) -> str:
    if override is None or override == "" or override == "auto":
        return ""
    if not isinstance(override, str):
        raise Blocked("BAD_INPUT")
    if agent == "Gemini" and override in GEMINI_MODELS:
        return override
    if agent == "Codex" and override in CODEX_EFFORTS:
        return override
    raise Blocked("BAD_INPUT")


def _min_quota(q: dict | None) -> float | None:
    if not isinstance(q, dict):
        return None
    vals = [float(q[k]) for k in ("window", "weekly") if type(q.get(k)) in (int, float) and not isinstance(q.get(k), bool)]
    return min(vals) if vals else None


def _is_lightweight_file_set(files: list[str] | None) -> bool:
    """True when all owned files are tests, sample data, docs, or static web assets."""
    if not files:
        return False
    for f in files:
        low = str(f).replace("\\", "/").lower()
        name = low.rsplit("/", 1)[-1]
        is_light = (
            "tests/" in low
            or "/static/" in low
            or low.startswith("static/")
            or name.startswith(("test_", "sample_", "mock_", "fixture"))
            or name.endswith(("_test.py", ".html", ".css", ".md", ".txt", ".json"))
        )
        if not is_light:
            return False
    return True


def _gemini_effort_for(model: str) -> str:
    if model.endswith("-low") or model == "gemini-4-hydrogen-medium":
        return "low"
    if model.endswith(("-high", "-xhigh")):
        return "high"
    return "medium"


def select_model_profile(
    agent: str,
    domain: str = "general",
    difficulty: str = "standard",
    *,
    quotas: dict[str, dict] | None = None,
    override: str | None = None,
    files: list[str] | None = None,
    has_contract: bool = False,
) -> dict:
    """Pick the lowest-token verified model/effort sufficient for (agent, domain, difficulty)."""
    if agent not in AGENTS:
        raise Blocked("BAD_INPUT")
    validate_domain(domain)
    validate_difficulty(difficulty)
    clean_ov = validate_model_override(agent, override)
    q_min = _min_quota((quotas or {}).get(agent))
    conserve = q_min is not None and q_min < CONSERVE_QUOTA_PCT

    if clean_ov:
        if agent == "Gemini":
            return {
                "agent": "Gemini",
                "model": clean_ov,
                "effort": _gemini_effort_for(clean_ov),
                "label": GEMINI_MODEL_LABELS[clean_ov],
                "auto": False,
                "quota_downshift": False,
                "reason": "Kullanıcı tarafından elle seçildi.",
            }
        return {
            "agent": "Codex",
            "model": "gpt-6.3-astra",
            "effort": clean_ov,
            "label": CODEX_EFFORT_LABELS[clean_ov],
            "auto": False,
            "quota_downshift": False,
            "reason": "Kullanıcı tarafından elle seçildi.",
        }

    quota_downshift = False
    pool_failover = False
    if agent == "Gemini":
        q_3p = _min_quota((quotas or {}).get("Antigravity3P"))
        if q_min is not None and q_min < LOW_QUOTA_PCT and q_3p is not None and q_3p >= 10:
            model = "claude-sonnet-5-5-medium" if difficulty == "complex" and q_3p >= 25 else "claude-sonnet-5-5-low"
            return {
                "agent": "Gemini",
                "model": model,
                "effort": _gemini_effort_for(model),
                "label": GEMINI_MODEL_LABELS[model],
                "auto": True,
                "quota_downshift": True,
                "pool_failover": True,
                "reason": "Gemini kotası %5 altında; Antigravity 2. kota havuzuna (Claude Sonnet 5.5 · ek ücretsiz) otomatik geçildi.",
            }
        if difficulty == "simple" or (domain == "docs" and difficulty != "complex"):
            model = "gemini-4-hydrogen-low"
            reason = "Basit/belge görevi için en hafif model seçildi (minimum token)."
        elif difficulty == "standard":
            if _is_lightweight_file_set(files):
                model = "gemini-4-hydrogen-low"
                reason = "Test, örnek veri veya statik arayüz dosyaları için en düşük düşünme vergili Hydrogen Low seçildi."
            elif has_contract or domain in ("frontend", "general"):
                model = "gemini-4-neon-low"
                reason = (
                    "Ortak sözleşme tanımlı olduğu için düşük düşünme vergili Neon Low seçildi."
                    if has_contract and domain not in ("frontend", "general")
                    else "Orta zorlukta arayüz/genel görev için düşük düşünme seviyesi seçildi."
                )
            else:
                model = "gemini-4-neon-medium"
                reason = "Orta zorlukta arka uç/entegrasyon görevi için dengeli Neon Medium seçildi."
            if conserve and model == "gemini-4-neon-medium":
                model = "gemini-4-neon-low"
                quota_downshift = True
                reason = "Gemini kotası %25 altında; kota korumak için Neon Low seçildi."
            elif conserve and model == "gemini-4-neon-low" and has_contract:
                model = "gemini-4-hydrogen-medium"
                quota_downshift = True
                reason = "Gemini kotası %25 altında; sözleşmeli görev için Hydrogen Medium’a düşürüldü."
        else:
            if domain in ("architecture", "integration", "backend"):
                model = "gemini-4-neon-high"
                reason = "Zor mimari/entegrasyon görevi için Neon High seçildi."
            else:
                model = "gemini-4-neon-medium"
                reason = "Zor görev için dengeli Neon Medium seçildi."
            if conserve and model == "gemini-4-neon-high":
                model = "gemini-4-neon-medium"
                quota_downshift = True
                reason = "Gemini kotası %25 altında; kota korumak için Neon Medium’a düşürüldü."
        return {
            "agent": "Gemini",
            "model": model,
            "effort": _gemini_effort_for(model),
            "label": GEMINI_MODEL_LABELS[model],
            "auto": True,
            "quota_downshift": quota_downshift,
            "pool_failover": pool_failover,
            "reason": reason,
        }

    # Codex: low reasoning already proved high accuracy with lowest token burn on standard jobs
    if difficulty in ("simple", "standard"):
        effort = "low"
        reason = "Basit/orta görevde en az düşünme tokenı için Codex low seçildi."
    else:
        effort = "high" if domain in ("architecture", "integration") else "medium"
        reason = f"Zor {DOMAIN_LABELS[domain].lower()} görevi için Codex {effort} seçildi."
        if conserve:
            effort = "low"
            quota_downshift = True
            reason = "Codex kotası %25 altında; kota korumak için Codex low’a düşürüldü."
    return {
        "agent": "Codex",
        "model": "gpt-6.3-astra",
        "effort": effort,
        "label": CODEX_EFFORT_LABELS[effort],
        "auto": True,
        "quota_downshift": quota_downshift,
        "reason": reason,
    }


def select_review_profile(reviewer: str, *, quotas: dict[str, dict] | None = None) -> dict:
    """Pick the lowest-token sufficient model/effort for independent peer code review."""
    if reviewer not in AGENTS:
        raise Blocked("BAD_INPUT")
    q_min = _min_quota((quotas or {}).get(reviewer))
    conserve = q_min is not None and q_min < CONSERVE_QUOTA_PCT
    if reviewer == "Gemini":
        q_3p = _min_quota((quotas or {}).get("Antigravity3P"))
        if q_min is not None and q_min < LOW_QUOTA_PCT and q_3p is not None and q_3p >= 10:
            return {
                "agent": "Gemini",
                "model": "claude-sonnet-5-5-low",
                "effort": "low",
                "label": GEMINI_MODEL_LABELS["claude-sonnet-5-5-low"],
                "auto": True,
                "quota_downshift": True,
                "pool_failover": True,
                "reason": "Gemini kotası %5 altında; inceleme Antigravity 2. kota havuzuna (Claude Sonnet 5.5 Low) yönlendirildi.",
            }
        model = "gemini-4-hydrogen-low" if conserve else "gemini-4-hydrogen-medium"
        return {
            "agent": "Gemini",
            "model": model,
            "effort": "low",
            "label": GEMINI_MODEL_LABELS[model],
            "auto": True,
            "quota_downshift": conserve,
            "reason": "Çapraz inceleme için hafif ve düşük tokenlı Gemini Hydrogen seçildi.",
        }
    return {
        "agent": "Codex",
        "model": "gpt-6.3-astra",
        "effort": "low",
        "label": CODEX_EFFORT_LABELS["low"],
        "auto": True,
        "quota_downshift": False,
        "reason": "Çapraz inceleme için en az düşünme tokenlı Codex low seçildi.",
    }


def _valid_number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise Blocked("BAD_BENCHMARK")
    num = float(value)
    if not math.isfinite(num):
        raise Blocked("BAD_BENCHMARK")
    return num


def validate_benchmark(entry: dict) -> dict:
    """Validate an explicitly cited, comparable published benchmark entry."""
    if not isinstance(entry, dict):
        raise Blocked("BAD_BENCHMARK")
    domain = entry.get("domain")
    if domain not in DOMAINS:
        raise Blocked("BAD_BENCHMARK")
    source = entry.get("source", "")
    metric = entry.get("metric", "")
    date = entry.get("date", "")
    if not isinstance(source, str) or not source.strip() or len(source.strip()) > 180 or "\0" in source:
        raise Blocked("BAD_BENCHMARK")
    if not isinstance(metric, str) or not metric.strip() or len(metric.strip()) > 120 or "\0" in metric:
        raise Blocked("BAD_BENCHMARK")
    if not isinstance(date, str) or not _DATE_RE.fullmatch(date.strip()):
        raise Blocked("BAD_BENCHMARK")
    higher_is_better = entry.get("higher_is_better", True)
    if type(higher_is_better) is not bool:
        raise Blocked("BAD_BENCHMARK")
    comparable = entry.get("comparable", True)
    if comparable is not True:
        raise Blocked("BAD_BENCHMARK")

    codex_score = _valid_number(entry.get("codex"))
    gemini_score = _valid_number(entry.get("gemini"))
    return {
        "domain": domain,
        "source": source.strip(),
        "metric": metric.strip(),
        "date": date.strip(),
        "codex": codex_score,
        "gemini": gemini_score,
        "higher_is_better": higher_is_better,
        "comparable": True,
    }


def validate_outcome(entry: dict) -> dict:
    """Validate a single factual local project task outcome."""
    if not isinstance(entry, dict):
        raise Blocked("BAD_INPUT")
    domain = validate_domain(entry.get("domain", "general"))
    agent = entry.get("agent")
    if agent not in AGENTS:
        raise Blocked("BAD_INPUT")
    passed = entry.get("passed")
    first_try_ok = entry.get("first_try_ok")
    if type(passed) is not bool or type(first_try_ok) is not bool:
        raise Blocked("BAD_INPUT")
    if first_try_ok and not passed:
        raise Blocked("BAD_INPUT")
    duration_s = entry.get("duration_s")
    clean_dur: float | None = None
    if duration_s is not None:
        if isinstance(duration_s, bool) or not isinstance(duration_s, (int, float)):
            raise Blocked("BAD_INPUT")
        d = float(duration_s)
        if not math.isfinite(d) or d < 0:
            raise Blocked("BAD_INPUT")
        clean_dur = round(d, 3)
    task_id = entry.get("task")
    if task_id is not None and (type(task_id) is not int or not (1 <= task_id <= 500)):
        raise Blocked("BAD_INPUT")
    return {
        "domain": domain,
        "agent": agent,
        "passed": passed,
        "first_try_ok": first_try_ok,
        "duration_s": clean_dur,
        "task": task_id,
    }


def _quota_healthy(q: dict | None) -> bool | None:
    if q is None:
        return None
    if not isinstance(q, dict):
        raise Blocked("BAD_INPUT")
    vals: list[float] = []
    for k in ("window", "weekly"):
        v = q.get(k)
        if v is None:
            continue
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise Blocked("BAD_INPUT")
        vals.append(float(v))
    if not vals:
        return None
    return min(vals) >= LOW_QUOTA_PCT


def summarize_local_outcomes(outcomes: list[dict], domain: str) -> dict[str, dict]:
    validate_domain(domain)
    summary: dict[str, dict] = {}
    for agent in AGENTS:
        rows = [
            o for o in outcomes
            if o.get("domain") == domain and o.get("agent") == agent
        ]
        runs = len(rows)
        if runs == 0:
            summary[agent] = {
                "runs": 0,
                "pass_rate": None,
                "first_try_rate": None,
                "median_duration_s": None,
            }
            continue
        passed = sum(1 for r in rows if r.get("passed") is True)
        first_try = sum(1 for r in rows if r.get("first_try_ok") is True)
        durs = [float(r["duration_s"]) for r in rows if isinstance(r.get("duration_s"), (int, float)) and not isinstance(r.get("duration_s"), bool)]
        summary[agent] = {
            "runs": runs,
            "pass_rate": round(passed / runs, 4),
            "first_try_rate": round(first_try / runs, 4),
            "median_duration_s": round(float(median(durs)), 3) if durs else None,
        }
    return summary


def _fair_rotate(domain: str, recent_leaders: list[str] | None) -> str:
    if recent_leaders:
        counts = {a: sum(1 for x in recent_leaders if x == a) for a in AGENTS}
        if counts["Codex"] < counts["Gemini"]:
            return "Codex"
        if counts["Gemini"] < counts["Codex"]:
            return "Gemini"
        last = recent_leaders[-1]
        if last in AGENTS:
            return peer_of(last)
    return DEFAULT_DOMAIN_ORDER[domain]


def _pick_from_local(stats: dict[str, dict], domain: str, recent_leaders: list[str] | None) -> tuple[str, str]:
    c, g = stats["Codex"], stats["Gemini"]
    if c["pass_rate"] - g["pass_rate"] >= RATE_MARGIN:
        return "Codex", f"Yerel doğruluk daha yüksek (Codex {c['pass_rate']:.0%} / Gemini {g['pass_rate']:.0%})."
    if g["pass_rate"] - c["pass_rate"] >= RATE_MARGIN:
        return "Gemini", f"Yerel doğruluk daha yüksek (Gemini {g['pass_rate']:.0%} / Codex {c['pass_rate']:.0%})."
    if c["first_try_rate"] - g["first_try_rate"] >= RATE_MARGIN:
        return "Codex", f"İlk denemede başarı daha yüksek (Codex {c['first_try_rate']:.0%} / Gemini {g['first_try_rate']:.0%})."
    if g["first_try_rate"] - c["first_try_rate"] >= RATE_MARGIN:
        return "Gemini", f"İlk denemede başarı daha yüksek (Gemini {g['first_try_rate']:.0%} / Codex {c['first_try_rate']:.0%})."
    cd, gd = c["median_duration_s"], g["median_duration_s"]
    if cd is not None and gd is not None and max(cd, gd) > 0:
        if (gd - cd) / gd >= DURATION_MARGIN:
            return "Codex", f"Yerel doğruluk eşit, Codex daha hızlı (medyan {cd}s / {gd}s)."
        if (cd - gd) / cd >= DURATION_MARGIN:
            return "Gemini", f"Yerel doğruluk eşit, Gemini daha hızlı (medyan {gd}s / {cd}s)."
    chosen = _fair_rotate(domain, recent_leaders)
    return chosen, "Yerel sonuçlar denk; dönüşümlü eşit liderlik uygulandı."


def _pick_from_benchmarks(benchmarks: list[dict], domain: str, recent_leaders: list[str] | None) -> tuple[str, str] | None:
    matching = [validate_benchmark(b) for b in benchmarks if isinstance(b, dict) and b.get("domain") == domain]
    if not matching:
        return None
    wins = {"Codex": 0, "Gemini": 0}
    for b in matching:
        if b["codex"] == b["gemini"]:
            continue
        codex_better = (b["codex"] > b["gemini"]) if b["higher_is_better"] else (b["codex"] < b["gemini"])
        wins["Codex" if codex_better else "Gemini"] += 1
    sources = ", ".join(dict.fromkeys(b["source"] for b in matching[:3]))
    if wins["Codex"] > wins["Gemini"]:
        return "Codex", f"Karşılaştırılabilir yayımlanan ölçütler Codex lehine ({sources})."
    if wins["Gemini"] > wins["Codex"]:
        return "Gemini", f"Karşılaştırılabilir yayımlanan ölçütler Gemini lehine ({sources})."
    chosen = _fair_rotate(domain, recent_leaders)
    return chosen, f"Karşılaştırılabilir yayımlanan ölçütler denk ({sources}); dönüşümlü liderlik uygulandı."


def select_leader(
    domain: str,
    *,
    outcomes: list[dict] | None = None,
    benchmarks: list[dict] | None = None,
    quotas: dict[str, dict] | None = None,
    recent_leaders: list[str] | None = None,
    busy_agents: set[str] | list[str] | None = None,
    prefer_idle: bool = False,
) -> dict:
    """Select the domain leader and peer reviewer without fabricated scores."""
    validate_domain(domain)
    outcomes = outcomes or []
    benchmarks = benchmarks or []
    quotas = quotas or {}
    busy = set(busy_agents or ())
    if not busy.issubset(set(AGENTS)):
        raise Blocked("BAD_INPUT")

    stats = summarize_local_outcomes(outcomes, domain)

    # 1. Hard quota safety guard
    q_codex = _quota_healthy(quotas.get("Codex"))
    cq=quotas.get("Codex") or {}
    if cq.get("low") or min(cq.get("window",100),cq.get("weekly",100))<10:
        q_codex=False
    q_gemini = _quota_healthy(quotas.get("Gemini"))
    if q_codex is False and q_gemini is False:
        return {
            "domain": domain,
            "label": DOMAIN_LABELS[domain],
            "leader": None,
            "reviewer": None,
            "basis": "blocked",
            "verified": True,
            "quota_override": True,
            "busy_warning": False,
            "reason": "İki sağlayıcı da kota sınırında. Yeni lider atanmadı.",
            "stats": stats,
        }

    # 2. Evidence-based selection (local history >= 3 samples per agent > published benchmarks > unverified default)
    if stats["Codex"]["runs"] >= MIN_LOCAL_SAMPLES and stats["Gemini"]["runs"] >= MIN_LOCAL_SAMPLES:
        leader, reason = _pick_from_local(stats, domain, recent_leaders)
        basis = "local_history"
        verified = True
    else:
        bench_pick = _pick_from_benchmarks(benchmarks, domain, recent_leaders)
        if bench_pick is not None:
            leader, reason = bench_pick
            basis = "published_benchmark"
            verified = True
        else:
            leader = _fair_rotate(domain, recent_leaders)
            basis = "unverified_default"
            verified = False
            reason = (
                "Doğrulanmadı / varsayılan: bu alan için karşılaştırılabilir yayımlanan ölçüt "
                f"veya ajan başına en az {MIN_LOCAL_SAMPLES} yerel sonuç yok."
            )

    quota_override = False
    if leader == "Codex" and q_codex is False:
        leader = "Gemini"
        basis = "quota_guard"
        quota_override = True
        reason = "Codex kalan kotası %5 altında; liderlik geçici olarak Gemini'ye devredildi."
    elif leader == "Gemini" and q_gemini is False:
        leader = "Codex"
        basis = "quota_guard"
        quota_override = True
        reason = "Gemini kalan kotası %5 altında; liderlik geçici olarak Codex'e devredildi."

    busy_warning = leader in busy
    if prefer_idle and busy_warning:
        alt = peer_of(leader)
        alt_q = q_codex if alt == "Codex" else q_gemini
        if alt not in busy and alt_q is not False:
            reason = f"{leader} aktif oturumda meşgul; boşta olan {alt} atandı. ({reason})"
            leader = alt
            busy_warning = False

    return {
        "domain": domain,
        "label": DOMAIN_LABELS[domain],
        "leader": leader,
        "reviewer": peer_of(leader),
        "basis": basis,
        "verified": verified,
        "quota_override": quota_override,
        "busy_warning": busy_warning,
        "reason": reason,
        "stats": stats,
    }


def domain_board(
    *,
    outcomes: list[dict] | None = None,
    benchmarks: list[dict] | None = None,
    quotas: dict[str, dict] | None = None,
    recent_leaders: list[str] | None = None,
    busy_agents: set[str] | list[str] | None = None,
) -> dict[str, dict]:
    """Compute transparent leadership recommendations across all domains."""
    return {
        d: select_leader(
            d,
            outcomes=outcomes,
            benchmarks=benchmarks,
            quotas=quotas,
            recent_leaders=recent_leaders,
            busy_agents=busy_agents,
        )
        for d in DOMAINS
    }
