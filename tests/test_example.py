"""Check that redirected OCR text survives Windows legacy code pages."""

import io
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "examples"))
import ocr


class ExampleTests(unittest.TestCase):
    def test_redirected_text_is_utf8(self):
        output = io.BytesIO()
        with (
            io.TextIOWrapper(output, encoding="cp1252") as stdout,
            patch.object(sys, "stdout", stdout),
            patch.object(sys, "argv", ["ocr.py", "--dll", "ocr.dll", "image.jpg"]),
            patch.object(ocr, "recognize", return_value="你好"),
        ):
            ocr.main()
            stdout.flush()
            self.assertEqual(output.getvalue().decode("utf-8").splitlines(), ["你好"])


if __name__ == "__main__":
    unittest.main()
