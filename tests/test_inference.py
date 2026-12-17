"""외부 모델이나 서버 없이 OCR 및 Ollama 연동 경계를 검사한다."""
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch

import ocr
import solver


class InferenceTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        for name in ("page-000002.png","page-000001.png"):
            (self.path/name).write_bytes(name.encode())

    def test_single_request_preserves_math_and_page_order(self):
        for model in ("PP-DocLayoutV4","PaddleOCR-VL-1.8"):
            (self.path/model).mkdir()
        raw = [r"조건 (가) $x \le 4$",r"(나) $\int_1^3 x\,dx$"]
        paddle = MagicMock()
        paddle.PaddleOCRVL.return_value.predict.side_effect = [
            [SimpleNamespace(markdown={"markdown_texts":text})] for text in raw
        ]
        with patch.dict(sys.modules,paddleocr=paddle),patch.dict("os.environ"):
            ocr.recognize(self.path,self.path)
        for i, text in enumerate(raw,1):
            self.assertEqual((self.path/f"page-{i:06}.md").read_text(encoding="utf-8"),text)
        response = io.BytesIO(json.dumps({"done":True,"response":"정답: 5"}).encode())
        response.status = 200
        with patch.object(solver,"HTTPConnection") as connection:
            conn = connection.return_value
            conn.getresponse.return_value = response
            solver.solve(self.path,12121)
            conn.request.assert_called_once()
            payload = json.loads(conn.request.call_args.args[2])
            self.assertEqual(payload["model"],"gemma4:e4b-it-q4_K_M")
            self.assertEqual(payload["keep_alive"],0)
            self.assertTrue(payload["stream"])
            self.assertLessEqual(payload["options"]["num_predict"],1600)
            self.assertGreater(payload["options"]["repeat_penalty"],1)
            self.assertLess(payload["prompt"].index(raw[0]),payload["prompt"].index(raw[1]))
        self.assertEqual((self.path/"answer.md").read_text(encoding="utf-8"),"정답: 5")

    def test_reject_missing_page(self):
        (self.path/"page-000001.md").write_text("one")
        with patch.object(solver,"HTTPConnection") as connection, self.assertRaises(ValueError):
            solver.solve(self.path,1)
        connection.assert_not_called()
