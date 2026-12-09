"""Check embedded/file OCR parity and safe table calls without a table model."""
import ctypes as c
from pathlib import Path
import shutil
import sys
import tempfile

from smoke_dll import OcrParam


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root))
    from build import MODEL_VERSIONS, CLS_MODEL, KEYS_FILE
    variant = sys.argv[2]
    models = root / "模型转二进制" / "models"
    dll = c.CDLL(str(Path(sys.argv[1]).resolve()))

    def bind(name, result, *args):
        func = getattr(dll, name)
        func.restype, func.argtypes = result, args
        return func

    bind("OcrInit", c.c_void_p, *([c.c_char_p] * 4), c.c_int)
    bind("OcrInitEmbedded", c.c_void_p, c.c_int)
    bind("OcrDestroy", None, c.c_void_p)
    bind("OcrDetectMemEx", c.c_int, c.c_void_p, c.c_char_p, c.c_int, c.POINTER(OcrParam))
    bind("OcrDetectTableMem", c.c_byte, c.c_void_p, c.c_char_p, c.c_int, c.POINTER(OcrParam))
    bind("OcrDetectTable", c.c_byte, c.c_void_p, c.c_char_p, c.c_char_p, c.POINTER(OcrParam))
    bind("OcrSetTableMode", None, c.c_void_p, c.c_int)
    bind("OcrGetTableCellCount", c.c_int, c.c_void_p)
    bind("OcrGetTableStructureScore", c.c_float, c.c_void_p)
    bind("OcrGetBlockText", c.c_int, c.c_void_p, c.c_int, c.c_char_p, c.c_int)
    bind("OcrGetBlockCharScores", c.c_int, c.c_void_p, c.c_int, c.POINTER(c.c_float), c.c_int)
    for name in ("OcrGetResult", "OcrGetTableResult", "OcrGetTableOcrText"):
        bind(name, c.c_int, c.c_void_p, c.c_char_p, c.c_int)

    def text(name, handle, *extra):
        func = getattr(dll, name)
        length = func(handle, *extra, None, 0)
        buffer = c.create_string_buffer(length + 1)
        assert func(handle, *extra, buffer, len(buffer)) == length
        return buffer.value

    param = OcrParam(50, 1024, 0.6, 0.3, 2.0, 0)
    data = (root / "测试" / "1.jpg").read_bytes()

    def recognize(handle):
        count = dll.OcrDetectMemEx(handle, data, len(data), c.byref(param))
        assert count > 0
        blocks = []
        for index in range(count):
            block_text = text("OcrGetBlockText", handle, index)
            scores = (c.c_float * max(1, len(block_text)))()
            length = dll.OcrGetBlockCharScores(handle, index, scores, len(scores))
            assert length == len(block_text.decode("utf-8")) > 0, "Fixture character scores are incomplete"
            blocks.append((block_text, list(scores[:length])))
        return text("OcrGetResult", handle), blocks

    with tempfile.TemporaryDirectory() as directory:
        temp = Path(directory)
        config = MODEL_VERSIONS[variant]
        sources = [models / Path(config["det"]).with_suffix(".mnn"),
                   models / Path(CLS_MODEL).with_suffix(".mnn"),
                   models / Path(config["rec"]).with_suffix(".mnn"), models / KEYS_FILE]
        paths = []
        for source, name in zip(sources, ("det.mnn", "cls.mnn", "rec.mnn", "keys.txt")):
            target = temp / name
            shutil.copyfile(source, target)
            paths.append(str(target).encode("utf-8"))
        file_handle = dll.OcrInit(*paths, 2)
        assert file_handle, "File OCR initialization failed"
        embedded = None
        try:
            embedded = dll.OcrInitEmbedded(2)
            assert embedded
            expected, expected_blocks = recognize(file_handle)
            actual, actual_blocks = recognize(embedded)
            assert (actual, actual_blocks) == (expected, expected_blocks), "File/embedded OCR differs"
            assert b"me too" in actual.lower() and b"love you" in actual.lower(), "Fixture spaces were lost"
            assert dll.OcrDetectTableMem(embedded, data, len(data), None), \
                "A loaded table model must accept a non-table image"

            table_data = (root / "测试" / "333.jpg").read_bytes()
            (temp / "table.jpg").write_bytes(table_data)
            for call in (
                lambda: dll.OcrDetectTableMem(file_handle, table_data, len(table_data), None),
                lambda: dll.OcrDetectTable(file_handle, (str(temp) + "/").encode("utf-8"), b"table.jpg", None),
            ):
                dll.OcrSetTableMode(file_handle, 1)
                assert call(), "Bordered table mode must work without a table model"
                assert dll.OcrGetTableCellCount(file_handle) > 0
                assert text("OcrGetTableResult", file_handle)
                assert text("OcrGetTableOcrText", file_handle)
                dll.OcrSetTableMode(file_handle, 0)
                assert not call(), "An unloaded SLANet model must return failure"
                assert dll.OcrGetTableCellCount(file_handle) == 0
                assert dll.OcrGetTableStructureScore(file_handle) == 0
                assert text("OcrGetTableResult", file_handle) == b""
                assert text("OcrGetTableOcrText", file_handle) == b""
            assert recognize(file_handle) == (expected, expected_blocks), "Rejected table call changed OCR"
        finally:
            if embedded:
                dll.OcrDestroy(embedded)
            dll.OcrDestroy(file_handle)
    print(f"PASS: {variant} spaces, file/embedded parity, unloaded-table failure and OCR reuse")


if __name__ == "__main__":
    main()
