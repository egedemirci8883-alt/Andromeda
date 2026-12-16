from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch
from andromeda import delegation,work
from andromeda.core import Blocked
from andromeda.panel import Panel


class Hybrid(IsolatedAsyncioTestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)

    def test_routing_scenarios(self):
        # Adapted from the synthetic acceptance cases drafted by Andromeda.
        for text,model,tool in [
            ("Günlük iş akış özetini hazırla","lightning","report"),
            ("Veri temizleme Python betiği yaz","super","python"),
            ("API dokümantasyonu oluştur","super","report"),
            ("Birim test taslağı hazırla","super","tests"),
            ("Yazım hatalarını düzelt","local","report"),
            ("Bu notları sınıflandır","lightning","report")]:
            with self.subTest(text=text):
                p=delegation.prepare(text)
                self.assertEqual((p["model"],p["tool"]),(model,tool))

    async def test_critical_overrides_simple_and_tool(self):
        with patch("andromeda.cloud.complete") as request,patch("andromeda.agent.Local.chat") as local:
            for text in ["Mikro servis mimari tasarımı yap","Kritik hata analizi raporu oluştur",
                         "Veri taşıma planı hazırla","Entegrasyon test senaryosu yaz",
                         "Veri taşıma planı ve Python betiği hazırla","Python betiği çalıştır",
                         "Yetkilendirme mantığı tasarla","Fix the bug in production",
                         "Deploy a database migration","GÜVENLİK İNCELEMESİ"]:
                with self.subTest(text=text):
                    a=await delegation.delegate(text,"python",root=self.root,complexity="simple")
                    self.assertEqual(a["next"],"codex")
            request.assert_not_called()
            local.assert_not_called()

    async def test_codex_controls_scope(self):
        for level in ("tiny","complex"):
            a=await delegation.delegate("Rapor yaz",complexity=level,root=self.root)
            self.assertEqual(a["state"],"handoff")
        self.assertEqual(delegation.prepare("Yardım et")["owner"],"codex")
        self.assertEqual(delegation.prepare("Özetle",complexity="routine")["model"],"super")
        self.assertEqual(delegation.prepare("Özetle",complexity="simple")["model"],"lightning")
        self.assertEqual(delegation.prepare("Python yaz",source="x"*6001)["owner"],"codex")
        self.assertEqual(delegation.prepare("Yazım hatalarını düzelt",source="x"*2100)["owner"],"codex")
        with self.assertRaises(Blocked):
            delegation.prepare("Özet",complexity="oops")

    async def test_handoff_failure_does_not_cache(self):
        with patch("andromeda.cloud.complete",side_effect=[Blocked("NVIDIA_503"),("bad",25,"stop")]) as req:
            for reason in ("NVIDIA_503","OUTPUT_INVALID"):
                a=await delegation.delegate("Birim test hazırla",root=self.root)
                self.assertEqual((a["state"],a["reason"]),("handoff",reason))
            self.assertEqual(req.call_count,2)
        self.assertEqual(delegation.dashboard(self.root,{})["metrics"][0]["count"],2)
        self.assertFalse(work.recent(self.root))

    async def test_local_no_cloud_fallback(self):
        with patch("andromeda.agent.Local.chat",side_effect=Blocked("GPU_BUSY")),patch("andromeda.cloud.complete") as cloud:
            a=await delegation.delegate("Metni sadeleştir",root=self.root)
            self.assertEqual(a["reason"],"GPU_BUSY")
            cloud.assert_not_called()
        with self.assertRaises(Blocked):
            work.route(dict(text="Yazım hatalarını düzelt",check=True))

    async def test_dashboard_does_not_double_count(self):
        with patch("andromeda.cloud.complete",return_value=("Kısa metin",123,"stop")) as req:
            for expected in (123,0):
                r=await delegation.delegate("Özetle",source="örnek metin",root=self.root)
                self.assertEqual(r["tokens"],expected)
            req.assert_called_once()
        m=delegation.dashboard(self.root,{})["metrics"]
        self.assertEqual({r["outcome"]:r["tokens"] for r in m},{"cache":0,"done":123})
        self.assertNotIn("örnek metin",str(m))

    async def test_panel_cannot_force_critical(self):
        p=Panel(self.root)
        d=dict(text="Kritik hata düzelt",model="super",kind="work",profile="super",confirm="super")
        pre=await p.api("preview",d)
        self.assertEqual(pre["plan"]["owner"],"codex")
        with self.assertRaisesRegex(Blocked,"CODEX_REQUIRED"):
            await p.api("run",dict(d,digest=pre["digest"]))
        self.assertFalse(p.busy())

    def test_test_format(self):
        files=work.render("tests",'[["A","1","2"],["B","3","4"],["C","5","6"]]')
        self.assertEqual(set(files),{"testler.csv","testler.md"})
        for bad in ('[["A","1","2"],["A","3","4"],["C","5","6"]]','[["A","1","2"]]','[]','{}'):
            with self.assertRaises(Blocked):
                work.render("tests",bad)
