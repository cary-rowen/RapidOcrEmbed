"""Recognize an image with the Windows x64 DLL; no third-party Python packages."""

import argparse
import ctypes as c
import sys
from pathlib import Path


def recognize(dll_path, image_path, threads=2):
    dll = c.CDLL(str(Path(dll_path).resolve()))
    dll.OcrInitEmbedded.argtypes = [c.c_int]
    dll.OcrInitEmbedded.restype = c.c_void_p
    dll.OcrDetectMem.argtypes = [c.c_void_p, c.c_char_p, c.c_int, c.c_void_p]
    dll.OcrDetectMem.restype = c.c_byte
    dll.OcrGetResult.argtypes = [c.c_void_p, c.c_char_p, c.c_int]
    dll.OcrGetResult.restype = c.c_int
    dll.OcrDestroy.argtypes = [c.c_void_p]
    dll.OcrDestroy.restype = None

    data = Path(image_path).read_bytes()
    handle = dll.OcrInitEmbedded(threads)
    if not handle:
        raise RuntimeError("OCR initialization failed")
    try:
        # NULL parameters select the DLL defaults, including text-line orientation.
        if not dll.OcrDetectMem(handle, data, len(data), None):
            raise RuntimeError("Image recognition failed")
        length = dll.OcrGetResult(handle, None, 0)
        buffer = c.create_string_buffer(length + 1)
        if dll.OcrGetResult(handle, buffer, len(buffer)) != length:
            raise RuntimeError("Cannot read the OCR result")
        return buffer.value.decode("utf-8")
    finally:
        dll.OcrDestroy(handle)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--dll", required=True, type=Path)
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()
    if args.threads < 1:
        parser.error("--threads must be positive")
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(recognize(args.dll, args.image, args.threads))
    except (OSError, RuntimeError) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
