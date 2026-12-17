import tempfile
import unittest
from pathlib import Path

from equations import calculate, compare_answer, equations, evaluate


class MathTests(unittest.TestCase):
    def test_solve(self):
        cases = [("2x+3=9","x = 3"), ("0.5x=1","x = 2"),
                 (r"\frac{1}{2}x=2","x = 4"), ("x² − 5x + 6=0","두 근의 합 = 5"),
                 ("(y-1)^2=0","2중근"), ("x^2=2","sqrt(2)"), ("x^3=8","x = 2"), (r"\frac{2x+1}{3}=5","x = 7")]
        for eq, expected in cases:
            with self.subTest(eq=eq):
                result,_ = calculate(eq)
                self.assertIn(expected,result)
                self.assertIn("대입 일치",result)

    def test_paddle_bold_variable(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            raw = r"두 근의 합을 구하시오. $$ \mathbf{x}^{2}-5\mathbf{x}+6=0 $$"
            (folder/"page-000001.md").write_text(raw,encoding="utf-8")
            evaluate(folder)
            result = (folder/"math.txt").read_text(encoding="utf-8")
            self.assertIn("두 근의 합 = 5",result)
            self.assertEqual(result.count("대입 일치"),2)
            self.assertIn("합 일치",compare_answer(folder,"**정답:** 5"))
            self.assertIn("합 일치",compare_answer(folder,"**풀이:** 근과 계수의 관계\n\n**답:** 5"))
            self.assertFalse(compare_answer(folder,"답: 5\n정답: 6"))
            self.assertIn("다릅니다",compare_answer(folder,"정답: 6"))

    def test_degenerate(self):
        self.assertIn("실근 없음",calculate("x^2=-1")[0])
        self.assertIn("모든 실수",calculate("x=x")[0])

    def test_unsupported(self):
        for raw in ["1/x=2","x+y=2","__import__('os')=0","x^100000000=1","x/0=1","x=1=2","x^2>=0"]:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                calculate(raw)

    def test_ocr_formats(self):
        self.assertEqual(list(equations(r"문제 $x^{2}=4$ 와 \(y=3\)")),["x^{2}=4","y=3"])
        self.assertEqual(list(equations("방정식 x² − 1 = 0을 푸시오.")),["x² − 1 = 0"])

    def test_verification(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)
            page = path/"page-000001.md"
            raw = r"방정식 \[x^{2}=4\]"
            page.write_text(raw,encoding="utf-8")
            evaluate(path)
            self.assertEqual(page.read_text(encoding="utf-8"),raw)
            self.assertIn("일치",compare_answer(path,"정답: x = 2, -2"))
            self.assertIn("다릅니다",compare_answer(path,"정답: x = 1"))
            self.assertFalse(compare_answer(path,"정답: 4"))
