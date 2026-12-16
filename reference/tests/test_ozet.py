import io
import runpy
import unittest
from pathlib import Path

summarize = runpy.run_path(str(Path(__file__).parents[1] / "src/ozet.py"))["summarize"]


class SummaryTests(unittest.TestCase):
    def test_signed_values(self):
        data = io.StringIO('ad,tutar\n"İzmir, TR",+12\nÇay,-2\n')
        self.assertEqual(summarize(data), {"sayi":2, "toplam":10})

    def test_invalid_number(self):
        with self.assertRaises(ValueError):
            summarize(io.StringIO("ad,tutar\nçay,1.25\n"))
