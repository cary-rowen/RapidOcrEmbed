"""Load a freshly built DLL and exercise its embedded OCR/table models."""

import ctypes as c
import re
import sys
from pathlib import Path


class OcrParam(c.Structure):
    _fields_ = [
        ("padding", c.c_int),
        ("maxSideLen", c.c_int),
        ("boxScoreThresh", c.c_float),
        ("boxThresh", c.c_float),
        ("unClipRatio", c.c_float),
        ("doAngle", c.c_int),
    ]


def check_output_buffers(dll, handle):
    for name, extra in (
        ("OcrGetResult", ()),
        ("OcrGetTableResult", ()),
        ("OcrGetTableOcrText", ()),
        ("OcrGetLayoutStrategy", ()),
        ("OcrGetBlockText", (0,)),
    ):
        getter = getattr(dll, name)
        getter.restype = c.c_int
        getter.argtypes = [c.c_void_p, *([c.c_int] * len(extra)), c.c_char_p, c.c_int]
        length = getter(handle, *extra, None, 0)
        assert length >= 0
        for capacity in (-1, 0, length, length + 1):
            assert getter(handle, *extra, None, capacity) == length, name
        buffer = c.create_string_buffer(b"!" * (length + 2), length + 2)
        for capacity in (-1, 0, length):
            assert getter(handle, *extra, buffer, capacity) == length, name
            assert buffer.raw == b"!" * (length + 2), "Insufficient capacity wrote data"
        assert getter(handle, *extra, buffer, length + 1) == length
        # An invalid block index returns 0 without writing, even on an empty handle.
        if name != "OcrGetBlockText" or length:
            assert buffer.raw[length:] == b"\0!", "Result copy crossed its capacity"

    dll.OcrGetBlockCount.argtypes = [c.c_void_p]
    dll.OcrGetBlockCount.restype = c.c_int
    dll.OcrGetBlockBox.argtypes = [c.c_void_p, c.c_int, c.POINTER(c.c_int)]
    dll.OcrGetBlockBox.restype = c.c_int
    dll.OcrGetBlockCharScores.argtypes = [c.c_void_p, c.c_int, c.POINTER(c.c_float), c.c_int]
    dll.OcrGetBlockCharScores.restype = c.c_int
    if dll.OcrGetBlockCount(handle):
        assert dll.OcrGetBlockBox(handle, 0, None) == 0
        box = (c.c_int * 9)(*([-1] * 9))
        assert dll.OcrGetBlockBox(handle, 0, box) == 8 and box[8] == -1
        scores = (c.c_float * 2)(-1, -1)
        for capacity in (-1, 0):
            assert dll.OcrGetBlockCharScores(handle, 0, scores, capacity) == 0
            assert list(scores) == [-1, -1]
        assert dll.OcrGetBlockCharScores(handle, 0, None, 10) == 0
        assert dll.OcrGetBlockCharScores(handle, 0, scores, 1) == 1
        assert 0 <= scores[0] <= 1 and scores[1] == -1

    dll.OcrGetTableCellCount.argtypes = [c.c_void_p]
    dll.OcrGetTableCellCount.restype = c.c_int
    dll.OcrGetTableCell.argtypes = [c.c_void_p, c.c_int, *([c.POINTER(c.c_int)] * 4)]
    dll.OcrGetTableCell.restype = c.c_int
    if dll.OcrGetTableCellCount(handle):
        for missing in range(4):
            coords = [c.c_int(-1) for _ in range(4)]
            pointers = [c.byref(value) for value in coords]
            pointers[missing] = None
            assert dll.OcrGetTableCell(handle, 0, *pointers) == 0
            assert all(value.value == -1 for value in coords), "Partial cell coordinates written"
        coords = [c.c_int(-1) for _ in range(4)]
        assert dll.OcrGetTableCell(handle, 0, *[c.byref(value) for value in coords])


def check_layout_metadata(dll):
    dll.OcrGetLayoutStrategyCount.argtypes = []
    dll.OcrGetLayoutStrategyCount.restype = c.c_int
    getter = dll.OcrGetLayoutStrategyInfo
    getter.argtypes = [c.c_int, *([c.c_char_p, c.c_int] * 3)]
    getter.restype = c.c_int
    count = dll.OcrGetLayoutStrategyCount()
    keys = set()
    for index in range(count):
        buffers = [c.create_string_buffer(256) for _ in range(3)]
        assert getter(index, buffers[0], 256, buffers[1], 256, buffers[2], 256)
        values = [buffer.value for buffer in buffers]
        assert all(values), "A layout strategy has missing metadata"
        assert values[0] not in keys, "Duplicate layout key"
        keys.add(values[0])
        assert getter(index, None, 256, None, 256, None, 256)
        for capacity in (-1, 0, 1, 4):
            small = [c.create_string_buffer(b"!!!!!", 5) for _ in range(3)]
            assert getter(index, small[0], capacity, small[1], capacity, small[2], capacity)
            for buffer, value in zip(small, values):
                expected = (
                    value[: capacity - 1] + b"\0" + b"!" * (5 - capacity)
                    if capacity > 0
                    else b"!!!!!"
                )
                assert buffer.raw == expected, "Metadata buffer boundary changed"
    assert b"single_vertical" in keys, "Vertical layout is missing from enumeration"
    for index in (-1, count):
        buffer = c.create_string_buffer(b"!!!!!", 5)
        assert not getter(index, buffer, 5, buffer, 5, buffer, 5)
        assert buffer.raw == b"!!!!!"


def main():
    root = Path(__file__).resolve().parents[1]
    dll_path = Path(sys.argv[1]).resolve()
    if len(sys.argv) > 2:
        assert dll_path.name.encode("ascii") + b"\0" in Path(sys.argv[2]).read_bytes(), (
            "Import library does not reference the packaged DLL filename"
        )
    dll = c.CDLL(str(dll_path))
    header = (root / "include" / "OcrLiteCApi.h").read_text(encoding="utf-8")
    exports = set(re.findall(r"_QM_OCR_API\s+\w+\s+(Ocr\w+)\s*\(", header))
    for name in exports:
        getattr(dll, name)
    check_layout_metadata(dll)

    dll.OcrInitEmbedded.argtypes = [c.c_int]
    dll.OcrInitEmbedded.restype = c.c_void_p
    dll.OcrDestroy.argtypes = [c.c_void_p]
    dll.OcrDestroy.restype = None
    for name in ("OcrDetectMem", "OcrDetectTableMem"):
        func = getattr(dll, name)
        func.argtypes = [c.c_void_p, c.c_char_p, c.c_int, c.POINTER(OcrParam)]
        func.restype = c.c_byte
    for name in ("OcrGetLen", "OcrGetTableLen"):
        getattr(dll, name).argtypes = [c.c_void_p]
        getattr(dll, name).restype = c.c_int
    for name in ("OcrGetResult", "OcrGetTableResult"):
        getattr(dll, name).argtypes = [c.c_void_p, c.c_char_p, c.c_int]
        getattr(dll, name).restype = c.c_int
    for name in ("OcrGetResultMem", "OcrGetTableResultMem"):
        getattr(dll, name).argtypes = [c.c_void_p, c.POINTER(c.c_void_p)]
        getattr(dll, name).restype = c.c_int
    dll.OcrFreeResult.argtypes = [c.c_void_p]
    dll.OcrFreeResult.restype = None
    dll.OcrFreeResult(None)

    retained = []

    def check_allocated(name, expected):
        getter = getattr(dll, name)
        assert getter(handle, None) == 0
        pointer = c.c_void_p(0x1234)
        assert getter(None, c.byref(pointer)) == 0
        assert pointer.value is None
        for _ in range(256):
            pointer = c.c_void_p()
            try:
                assert getter(handle, c.byref(pointer)) == len(expected)
                assert pointer.value, "Even an empty result must own a NUL terminator"
                assert c.string_at(pointer) == expected
            finally:
                dll.OcrFreeResult(pointer)
        pointer = c.c_void_p()
        length = getter(handle, c.byref(pointer))
        retained.append((pointer, expected))
        assert length == len(expected) and pointer.value

    handle = dll.OcrInitEmbedded(2)
    assert handle, "Embedded model initialization failed"
    try:
        check_output_buffers(dll, handle)
        check_allocated("OcrGetResultMem", b"")
        check_allocated("OcrGetTableResultMem", b"")
        data = (root / "tests" / "fixtures" / "mixed-text.jpg").read_bytes()
        param = OcrParam(50, 1024, 0.6, 0.3, 2.0, 1)
        assert dll.OcrDetectMem(handle, data, len(data), c.byref(param)), "OCR failed"
        length = dll.OcrGetLen(handle)
        assert length > 1, "OCR returned no text"
        text = c.create_string_buffer(length + 1)
        assert dll.OcrGetResult(handle, text, len(text)) > 0
        assert "你好" in text.value.decode("utf-8"), (
            "Expected Chinese fixture text was not recognized"
        )
        check_allocated("OcrGetResultMem", text.value)
        dll.OcrDetectMemEx.argtypes = [c.c_void_p, c.c_char_p, c.c_int, c.POINTER(OcrParam)]
        dll.OcrDetectMemEx.restype = c.c_int
        assert dll.OcrDetectMemEx(handle, data, len(data), c.byref(param)) > 0
        dll.OcrSetLayoutStrategy.argtypes = [c.c_void_p, c.c_char_p]
        dll.OcrSetLayoutStrategy.restype = None
        dll.OcrSetLayoutStrategy(handle, b"multi_para")
        assert dll.OcrDetectMemEx(handle, data, len(data), c.byref(param)) > 0
        assert dll.OcrGetLayoutStrategy(handle, None, 0) == 0, "Layout was not consumed"

        data = (root / "tests" / "fixtures" / "table-form.jpg").read_bytes()
        assert dll.OcrDetectTableMem(handle, data, len(data), c.byref(param)), (
            "Table inference failed"
        )
        length = dll.OcrGetTableLen(handle)
        assert length > 1, "Table inference returned no HTML"
        html = c.create_string_buffer(length + 1)
        assert dll.OcrGetTableResult(handle, html, len(html)) > 0
        assert "<table" in html.value.decode("utf-8").lower(), "Invalid table HTML"
        check_allocated("OcrGetTableResultMem", html.value)
        check_output_buffers(dll, handle)
    finally:
        dll.OcrDestroy(handle)
        try:
            for pointer, expected in retained:
                assert c.string_at(pointer) == expected, "Results must outlive their OCR handle"
        finally:
            for pointer, _ in retained:
                dll.OcrFreeResult(pointer)
    print(f"PASS: {dll_path.name}, {len(exports)} exports, embedded OCR and table inference")


if __name__ == "__main__":
    main()
