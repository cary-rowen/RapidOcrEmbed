"""Lossless storage for embedded models: ROC1 + uint32 size + shuffled zlib data."""
from pathlib import Path
import struct
import zlib


def compress_model(source, destination):
    source, destination = Path(source), Path(destination)
    size = source.stat().st_size
    if not 0 < size <= 0x7fffffff:
        raise ValueError(f"Invalid embedded model size: {size}")
    compressor = zlib.compressobj(level=9)
    with source.open("rb") as src, destination.open("wb") as dst:
        dst.write(b"ROC1" + struct.pack("<I", size))
        while block := src.read(65536):
            # Group byte positions, without interpreting or rounding float values.
            end = len(block) // 4 * 4
            shuffled = b"".join(block[i:end:4] for i in range(4)) + block[end:]
            dst.write(compressor.compress(shuffled))
        dst.write(compressor.flush())
