"""Check embedded/file OCR parity and safe table calls without a table model."""

import ctypes as c
import shutil
import struct
import sys
import tempfile
from pathlib import Path

from smoke_dll import OcrParam


def blank_bmp(width, height):
    stride = (width * 3 + 3) & ~3
    pixels = (b"\xff" * (width * 3) + b"\0" * (stride - width * 3)) * height
    return (
        struct.pack("<2sIHHI", b"BM", 54 + len(pixels), 0, 0, 54)
        + struct.pack("<IiiHHIIiiII", 40, width, height, 1, 24, 0, len(pixels), 0, 0, 0, 0)
        + pixels
    )


def main():
    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "scripts"))
    from build import CLS_MODEL, KEYS_FILE, MODEL_VERSIONS

    variant = sys.argv[2]
    models = root / "models"
    dll = c.CDLL(str(Path(sys.argv[1]).resolve()))

    def bind(name, result, *args):
        func = getattr(dll, name)
        func.restype, func.argtypes = result, args
        return func

    bind("OcrInit", c.c_void_p, *([c.c_char_p] * 4), c.c_int)
    bind("OcrInitEmbedded", c.c_void_p, c.c_int)
    bind("OcrInitTable", c.c_byte, c.c_char_p, c.c_char_p, c.c_int)
    bind("OcrDestroy", None, c.c_void_p)
    bind("OcrDetectMemEx", c.c_int, c.c_void_p, c.c_char_p, c.c_int, c.POINTER(OcrParam))
    bind("OcrDetectTableMem", c.c_byte, c.c_void_p, c.c_char_p, c.c_int, c.POINTER(OcrParam))
    bind("OcrDetectTable", c.c_byte, c.c_void_p, c.c_char_p, c.c_char_p, c.POINTER(OcrParam))
    bind("OcrSetTableMode", None, c.c_void_p, c.c_int)
    bind("OcrGetBlockCount", c.c_int, c.c_void_p)
    bind("OcrGetBlockAngleScore", c.c_float, c.c_void_p, c.c_int)
    for name in ("OcrDetect", "OcrDetectEx"):
        bind(
            name,
            c.c_int if name.endswith("Ex") else c.c_byte,
            c.c_void_p,
            c.c_char_p,
            c.c_char_p,
            c.POINTER(OcrParam),
        )
    bind("OcrDetectMem", c.c_byte, c.c_void_p, c.c_char_p, c.c_int, c.POINTER(OcrParam))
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
    data = (root / "tests" / "fixtures" / "mixed-text.jpg").read_bytes()

    def recognize(handle):
        count = dll.OcrDetectMemEx(handle, data, len(data), c.byref(param))
        assert count > 0
        blocks = []
        for index in range(count):
            block_text = text("OcrGetBlockText", handle, index)
            scores = (c.c_float * max(1, len(block_text)))()
            length = dll.OcrGetBlockCharScores(handle, index, scores, len(scores))
            assert length == len(block_text.decode("utf-8")) > 0, (
                "Fixture character scores are incomplete"
            )
            blocks.append((block_text, list(scores[:length])))
        return text("OcrGetResult", handle), blocks

    def check_errors(handle, temp):
        directory = (str(temp) + "/").encode("utf-8")
        table_data = (root / "tests" / "fixtures" / "table-form.jpg").read_bytes()
        (temp / "ocr.jpg").write_bytes(data)
        (temp / "table.jpg").write_bytes(table_data)
        (temp / "empty.png").write_bytes(b"")
        (temp / "bad.png").write_bytes(b"not-an-image")
        blank = blank_bmp(100, 100)
        (temp / "blank.bmp").write_bytes(blank)

        def table_state():
            return (
                text("OcrGetTableResult", handle),
                text("OcrGetTableOcrText", handle),
                dll.OcrGetTableCellCount(handle),
                dll.OcrGetTableStructureScore(handle),
            )

        def empty_ocr():
            assert text("OcrGetResult", handle) == b""
            assert dll.OcrGetBlockCount(handle) == 0

        def empty_table():
            assert table_state() == (b"", b"", 0, 0)

        dll.OcrSetTableMode(handle, 0)
        assert dll.OcrDetectTableMem(handle, table_data, len(table_data), None)
        saved_table = table_state()
        expected_ocr = recognize(handle)
        for name in ("OcrDetect", "OcrDetectMem", "OcrDetectEx", "OcrDetectMemEx"):
            call = getattr(dll, name)
            image = (data, len(data)) if "Mem" in name else (directory, b"ocr.jpg")
            explicit = OcrParam(50, 1024, 0.6, 0.3, 2.0, 1)
            expected_count = call(handle, *image, c.byref(explicit))
            expected_text = text("OcrGetResult", handle)
            assert expected_count > 0 and expected_text
            assert call(handle, *image, None) == expected_count, name
            assert text("OcrGetResult", handle) == expected_text, name
            if name.endswith("Ex"):
                assert dll.OcrGetBlockAngleScore(handle, 0) > 0, (
                    "NULL parameters must enable the classifier"
                )
            zeros = OcrParam(0, 0, 0, 0, 0, 1)
            assert call(handle, *image, c.byref(zeros)) == expected_count, name
            assert text("OcrGetResult", handle) == expected_text, "Zero defaults changed"
            if name.endswith("Ex"):
                disabled = OcrParam()
                assert call(handle, *image, c.byref(disabled)) > 0
                assert dll.OcrGetBlockAngleScore(handle, 0) == 0, (
                    "Explicit doAngle=0 must remain disabled"
                )
            invalid = (
                [(b"bad-image", 9), (b"", 0), (None, 1), (data, -1), (blank, len(blank))]
                if "Mem" in name
                else [
                    (directory, filename)
                    for filename in (b"bad.png", b"empty.png", b"missing.png", b"blank.bmp")
                ]
                + [(None, b"ocr.jpg"), (directory, None)]
            )
            for image in invalid:
                assert recognize(handle) == expected_ocr
                assert call(handle, *image, c.byref(param)) == 0, (name, image[1])
                empty_ocr()
                assert table_state() == saved_table, "OCR failure changed table results"
            assert recognize(handle) == expected_ocr, "OCR handle was damaged by a rejected call"

        # Force an OpenCV exception with an invalid resize, rather than only testing early returns.
        invalid_param = OcrParam(-48, 64, 0.6, 0.3, 2.0, 0)
        assert dll.OcrDetectMemEx(handle, blank, len(blank), c.byref(invalid_param)) == 0
        empty_ocr()
        assert table_state() == saved_table, "OCR exception changed table results"
        assert recognize(handle) == expected_ocr

        for mode in (0, 1):
            dll.OcrSetTableMode(handle, mode)
            assert dll.OcrDetectTableMem(handle, table_data, len(table_data), None)
            expected_table = table_state()
            for name in ("OcrDetectTable", "OcrDetectTableMem"):
                call = getattr(dll, name)
                image = (
                    (table_data, len(table_data)) if "Mem" in name else (directory, b"table.jpg")
                )
                assert call(handle, *image, c.byref(param))
                assert table_state() == expected_table, "File/memory table output differs"
                assert call(handle, *image, None)
                assert table_state() == expected_table, "NULL/default table parameters differ"
                zeros = OcrParam()
                assert call(handle, *image, c.byref(zeros))
                assert table_state() == expected_table, "Zero table defaults changed"
                invalid = (
                    [(b"bad-image", 9), (b"", 0), (None, 1), (table_data, -1)]
                    if "Mem" in name
                    else [
                        (directory, filename)
                        for filename in (b"bad.png", b"empty.png", b"missing.png")
                    ]
                    + [(None, b"table.jpg"), (directory, None)]
                )
                for image in invalid:
                    assert dll.OcrDetectTableMem(handle, table_data, len(table_data), None)
                    assert call(handle, *image, None) == 0, (name, image[1])
                    empty_table()
                    assert text("OcrGetResult", handle) == expected_ocr[0], (
                        "Table failure changed OCR"
                    )
                assert dll.OcrDetectTableMem(handle, table_data, len(table_data), None)
                image = (blank, len(blank)) if "Mem" in name else (directory, b"blank.bmp")
                assert call(handle, *image, c.byref(invalid_param)) == 0, "Table exception escaped"
                empty_table()
                assert text("OcrGetResult", handle) == expected_ocr[0], (
                    "Table exception changed OCR"
                )
                assert dll.OcrDetectTableMem(handle, table_data, len(table_data), None)
                assert table_state() == expected_table, (
                    "Table handle was damaged by a rejected call"
                )
            for width, height in ((1, 1000), (1000, 1), (1, 1)):
                thin = blank_bmp(width, height)
                status = dll.OcrDetectTableMem(handle, thin, len(thin), None)
                if mode == 0:
                    assert status, "Loaded SLANet must handle a narrow image"
                elif not status:
                    empty_table()
            assert dll.OcrDetectTableMem(handle, table_data, len(table_data), None)
            assert table_state() == expected_table

        # A failed decode must also close its file handle on every call.
        count_handles = c.windll.kernel32.GetProcessHandleCount
        count_handles.argtypes = [c.c_void_p, c.POINTER(c.c_ulong)]
        count_handles.restype = c.c_int

        def handle_count():
            count = c.c_ulong()
            assert count_handles(c.c_void_p(-1), c.byref(count))
            return count.value

        start = handle_count()
        for _ in range(100):
            assert not dll.OcrDetect(handle, directory, b"bad.png", None)
            assert not dll.OcrDetectTable(handle, directory, b"empty.png", None)
        assert handle_count() <= start + 16, "File handles leaked on failed reads"

    with tempfile.TemporaryDirectory() as directory:
        temp = Path(directory)
        config = MODEL_VERSIONS[variant]
        sources = [
            models / Path(config["det"]).with_suffix(".mnn"),
            models / Path(CLS_MODEL).with_suffix(".mnn"),
            models / Path(config["rec"]).with_suffix(".mnn"),
            models / KEYS_FILE,
        ]
        paths = []
        for source, name in zip(sources, ("det.mnn", "cls.mnn", "rec.mnn", "keys.txt")):
            target = temp / name
            shutil.copyfile(source, target)
            paths.append(str(target).encode("utf-8"))
        (temp / "empty.txt").write_bytes(b"")
        table_model, table_keys = temp / "table.onnx", temp / "table.txt"
        shutil.copyfile(models / "SLANet_plus_onnx" / "SLANet_plus.onnx", table_model)
        shutil.copyfile(models / "slanet_keys.txt", table_keys)
        assert dll.OcrInitTable(str(table_model).encode("utf-8"), str(table_keys).encode("mbcs"), 2)
        for dictionary in (temp / "missing.txt", temp / "empty.txt"):
            assert not dll.OcrInit(*paths[:3], str(dictionary).encode("utf-8"), 2)
            assert not dll.OcrInitTable(
                str(table_model).encode("utf-8"), str(dictionary).encode("mbcs"), 2
            )
        for index in range(4):
            missing = paths.copy()
            missing[index] = None
            assert not dll.OcrInit(*missing, 2)
        file_handle = dll.OcrInit(*paths, 2)
        assert file_handle, "File OCR initialization failed"
        embedded = None
        try:
            embedded = dll.OcrInitEmbedded(2)
            assert embedded
            expected, expected_blocks = recognize(file_handle)
            actual, actual_blocks = recognize(embedded)
            assert (actual, actual_blocks) == (expected, expected_blocks), (
                "File/embedded OCR differs"
            )
            assert b"me too" in actual.lower() and b"love you" in actual.lower(), (
                "Fixture spaces were lost"
            )
            assert dll.OcrDetectTableMem(embedded, data, len(data), None), (
                "A loaded table model must accept a non-table image"
            )

            table_data = (root / "tests" / "fixtures" / "table-form.jpg").read_bytes()
            (temp / "table.jpg").write_bytes(table_data)
            for call in (
                lambda: dll.OcrDetectTableMem(file_handle, table_data, len(table_data), None),
                lambda: dll.OcrDetectTable(
                    file_handle, (str(temp) + "/").encode("utf-8"), b"table.jpg", None
                ),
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
            assert recognize(file_handle) == (expected, expected_blocks), (
                "Rejected table call changed OCR"
            )
            images = temp / "图片"
            images.mkdir()
            check_errors(embedded, images)
        finally:
            if embedded:
                dll.OcrDestroy(embedded)
            dll.OcrDestroy(file_handle)
    print(
        f"PASS: {variant} OCR parity, default parameters, image/dictionary failures, state cleanup and reuse"
    )


if __name__ == "__main__":
    main()
