from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import io
import json
import sys
import time
import unittest
from unittest.mock import MagicMock, patch

import ocr
from equations import evaluate
from metrics import Profile
from solver import validate, read_response
from subject import classify
from symbolic import analyze


class Features(unittest.TestCase):
    def test_calculus(self):
        for formula,result in [
            (r"\frac{d}{dx}(x^3+ax)","3*x**2"),
            (r"\int_{0}^{1} x^2\,dx","1/3"),
            (r"\int_{-1}^{2}|x| dx","5/2"),
            (r"\int x^2 dx","미분 일치"),
            (r"\lim_{x \to 0}\frac{\sin(x)}{x}","극한 = 1"),
            (r"\lim_{x\to 0}\frac{1}{x}","불일치"),
            (r"|x-2|=3","{-1, 5}"), ("ax+b=0","-b/a"),
            ("|x-1|+|x-2|+|x-3|=2","{2}"),
        ]:
            with self.subTest(formula=formula):
                self.assertIn(result,analyze(formula,{}))

    def test_symbolic_page(self):
        with TemporaryDirectory() as td:
            folder=Path(td)
            raw = r"$f(x)=x^3+ax$ 과 $g(x)=\sum_{n=1}^{3}\left|\frac{f(x)}{x^2+1}+k_n\right|$"
            (folder/"page-000001.md").write_text(raw,encoding="utf-8")
            evaluate(folder)
            math=(folder/"math.txt").read_text(encoding="utf-8")
            self.assertIn("3*x**2",math)
            self.assertIn("k_3",math)
            self.assertNotIn("대입 일치",math)

    def test_unsafe_and_unknown(self):
        for raw in ["f(x)=__import__('os')","f(x)=x^99999",r"\int (1/0) dx",r"g(x)=h(x)"]:
            with self.assertRaises(ValueError):
                analyze(raw,{})

    def test_routing(self):
        self.assertEqual(classify("윗글에서 화자의 태도는?"),"국어")
        self.assertEqual(classify("방정식 $x=2$"),"수학")
        self.assertEqual(classify("윗글에서 화자의 태도는?\n함수 f(x)"),"혼합")
        self.assertEqual(classify("f'(2)"),"수학")

    def test_stopping(self):
        for answer,meta in [("정답 0 (가정 하에)",{"done":True}),
                            ("중간 결과",{"done":True,"done_reason":"length"}),
                            ("",{})]:
            self.assertIn("실패",validate(answer,meta,"조건"))
        response=io.BytesIO((json.dumps({"response":"a"*15})+"\n").encode()*80)
        response.status=200
        text,_=read_response(response)
        self.assertIn("반복",text)
        self.assertLess(response.tell(),len(response.getvalue()))

    def test_sampler(self):
        stats=Profile()
        with patch("metrics.tree_rss",return_value=2**20):
            with stats.stage("OCR") as row:
                row.note = "인식"
                time.sleep(.01)
            stats.skip("SymPy")
            with self.assertRaises(ValueError), stats.stage("LLM"):
                raise ValueError()
        self.assertIn("인식",stats.summary())
        self.assertIn("1.0 MiB",stats.summary())
        self.assertIn("생략",stats.summary())
        self.assertIn("실패",stats.summary())
        self.assertGreater(stats.rows[0].seconds,0)

    def test_duplicate_pages_preserve_order(self):
        with TemporaryDirectory() as d:
            folder=Path(d)
            for model in ("PP-DocLayoutV4","PaddleOCR-VL-1.8"):
                (folder/model).mkdir()
            for i,v in enumerate([b"A",b"B",b"A"]):
                (folder/f"page-{i}.png").write_bytes(v)
            paddle=MagicMock()
            predict=paddle.PaddleOCRVL.return_value.predict
            predict.side_effect=[[SimpleNamespace(markdown={"markdown_texts":s})] for s in "AB"]
            with patch.dict(sys.modules,paddleocr=paddle),patch.dict("os.environ"):
                ocr.recognize(folder,folder)
            self.assertEqual(predict.call_count,2)
            self.assertEqual([p.read_text() for p in sorted(folder.glob("*.md"))],list("ABA"))
