"""Local routing for explicitly submitted, independent tasks. No model calls."""
import re
import unicodedata

from .core import Blocked

VERSION="0.9.5"
SENSITIVE=re.compile(r"(?i)(?:[\w.+-]@[\w.-]+\.[a-z]{2,}|(?:[a-z]:[\\/]|/(?:home|users)/)|\bbearer\s+\S+|(?:password|secret|token|api[_ -]?key|parola|şifre)['\"]?\s*[:=]\s*\S+|(?:github_pat_|ghp_|AKIA)[\w-]{8,}|\b\d{11,16}\b)")


def normalize(text):
    raw=unicodedata.normalize("NFKD",text.casefold().replace("ı","i"))
    return " ".join("".join(c for c in raw if not unicodedata.combining(c)).split())


# Policy takes precedence over the requested output type and provider.
CRITICAL=[
    (r"\b(kurus\w* (dagit|paylas)|kesirli kalan|kupon indirimi|kargo ucreti|fiyatlandir|tax calculation|monetary allocation|shipping fees?)",
     "Parasal hesap ve yuvarlama kuralları Codex’te kalır."),
    (r"\b(mimari|architecture|architectural|system design|sistem tasarim|mikro ?servis|dagitik sistem|distributed system|karmasik|complex algorithm|algoritma tasar|algoritmayi optimize)",
     "Mimari ve karmaşık tasarım kararları Codex’te kalır."),
    (r"\b(guvenlik|security|yetkilendir|kimlik dogrula|authentication|authorization|oauth|sifrele|encryption|odeme|payment|erisim izni)",
     "Güvenlik, ödeme veya erişim kararı gerekiyor."),
    (r"\b(entegr|entegre|integrat|migrat|veri\w* tasi|veri tabani|veritabani|database|schema change|sema degis|indeksleri yeniden|deploy|production|canli ortam|yayinla|refactor|birden fazla dosya|multi[- ]file)",
     "Entegrasyon, veri veya sistem değişikliği gerekiyor."),
    (r"\b(kritik|critical|kok neden|root cause|debug|deadlock|race condition|(?<!yazim )(?<!imla )hata\w* (gider|duzelt|coz)|fix (the )?bug|performans optim|bellek sizintisi|nihai (onay|kontrol)|final review)",
     "Kritik hata analizi veya nihai kontrol gerekiyor."),
    (r"\b(calistir|execute|run\b|sil\b|silelim|delete\b|drop\b|kurulum yap|yukle\b|dosya\w* (duzenle|kaydet|degistir|yaz\b)|uygula\b|git (push|commit)|terminal|powershell|shell command|send email)",
     "Çalıştırma veya kalıcı değişiklik Codex’in kontrolünde kalır.")
]


LEVELS=("auto","tiny","simple","routine","complex")


def classify(goal,source,tool,requested,strict=False,level="auto"):
    if level not in LEVELS:
        raise Blocked("BAD_INPUT")
    if level=="tiny":
        return dict(owner="codex",reason="Bu kadar küçük bir iş için devir maliyetine gerek yok.")
    if level=="complex":
        return dict(owner="codex",reason="Codex bu işi karmaşık olarak işaretledi.")
    q=normalize(goal)
    if strict and level=="auto" and not source and (
        re.search(r"\b(tek (kelime|satir|cumle)|bir kelime|one word|one line|tek nokta)\b",q)
        or re.search(r"\b([1-9]|10) (farkli )?(turkce )?(regresyon )?(test\b|testi\b|testler|senaryo|ornek komut)",q)
    ):
        return dict(owner="codex",reason="Küçük ve tek adımlı iş, devir gerektirmiyor.")
    for pattern,reason in CRITICAL:
        if re.search(pattern,q):
            return dict(owner="codex",reason=reason)
    summary=re.search(r"\b(ozet|summari|siniflandir|classif|etiketle)",q)
    simple=re.search(r"\b(yazim hata|imla|noktalama|harfler|yeniden yaz|sadelestir|kisalt|parafraz|duzeltme yap|rewrite|proofread|rephrase|typo|cevir|translate|maddele|madde madde yaz|sirala)",q)
    if tool=="auto":
        for kind,pattern in (
            ("tests",r"\b(birim test|unit ?test|test (taslag|senaryo|plani|ornek|yaz|hazirla|case)|pytest)"),
            ("report",r"\b(dokuman|belge|readme|documentation|kilavuz|kullanim not|report|rapor)"),
            ("csv",r"\b(csv|tabloyu analiz)"),
            ("study",r"\b(quiz|kart|sinav|soru cevap)"),
            ("review",r"\b(incele|hata bul|kod denet|code review|bug)"),
            ("python",r"\b(python|fonksiyon|betik|script)"),
            ("plan",r"\b(plan|takvim|adim|yol harit|yapilacak)")):
            if re.search(pattern,q):
                tool=kind
                break
        else:
            if strict and not (simple or summary or level=="simple"):
                return dict(owner="codex",reason="Bağımsız ve rutin bir çıktı türü belirlenemedi.")
            tool="report"
    size=len(goal)+len(source)
    if strict and tool!="csv" and size>6000:
        return dict(owner="codex",reason="Görevi bağımsız, daha kısa parçalara ayır.")
    if requested=="auto" and tool=="report" and not summary and (simple or level=="simple") and level!="routine" and size>2000:
        return dict(owner="codex",reason="Yerel metin görevi 2.000 karakteri aşıyor. Metni bölerek yeniden dene.")
    if requested=="local" and (tool!="report" or size>2000):
        raise Blocked("LOCAL_SCOPE")
    if requested!="auto":
        model=requested
        reason="Model elle seçildi."
    elif level=="routine":
        model="super"
        reason="Codex bu bağımsız taslak için Super’ı seçti."
    elif (tool=="report" and summary) or tool in {"csv","study"}:
        model="lightning"
        reason="Kısa özet, sınıflandırma veya yapılandırılmış içerik."
    elif tool=="report" and (simple or level=="simple") and size<=2000:
        model="local"
        reason="Kısa metin dönüşümü cihazda yapılabilir."
    else:
        model="super"
        reason="Bağımsız taslak veya inceleme gerekiyor."
    return dict(owner="andromeda",tool=tool,model=model,reason=reason,
                complexity="simple" if model in ("local","lightning") else "routine")
