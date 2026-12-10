"""Verify the native decoder, invalid inputs, and the actual models embedded in a DLL."""
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
from build import CLS_MODEL, MODEL_VERSIONS, TABLE_MODEL
from model_compression import compress_model


def main():
    decoder, dll_path, variant = sys.argv[1:]
    with tempfile.TemporaryDirectory() as directory:
        original, packed = Path(directory) / "original.bin", Path(directory) / "packed.bin"

        def check(valid=True):
            result = subprocess.run([decoder, str(packed), str(original)], capture_output=True)
            expected = 0 if valid else 2
            assert result.returncode == expected, (result.returncode, result.stderr.decode(errors="replace"))

        rng = random.Random(42)
        for size in (1, 2, 3, 4, 65535, 65536, 65537, 65538, 65539, 131075):
            original.write_bytes(rng.randbytes(size))
            compress_model(original, packed)
            check()
        valid = packed.read_bytes()
        corrupted = bytearray(valid)
        corrupted[-1] ^= 0xff
        for invalid in (b"", valid[:7], b"BAD!" + valid[4:], valid[:-1], bytes(corrupted),
                        valid + b"extra", valid[:4] + struct.pack("<I", 0) + valid[8:],
                        valid[:4] + struct.pack("<I", 0x80000000) + valid[8:],
                        valid[:4] + struct.pack("<I", 8) + valid[8:]):
            packed.write_bytes(invalid)
            check(False)
        original.write_bytes(b"")
        try:
            compress_model(original, packed)
        except ValueError:
            pass
        else:
            raise AssertionError("Empty model was accepted")

        models = root / "模型转二进制" / "models"
        config = MODEL_VERSIONS[variant]
        sources = {"det": Path(config["det"]).with_suffix(".mnn"),
                   "cls": Path(CLS_MODEL).with_suffix(".mnn"),
                   "rec": Path(config["rec"]).with_suffix(".mnn"), "table": Path(TABLE_MODEL)}
        dll = Path(dll_path).read_bytes()
        for name, source in sources.items():
            generated = (root / "include" / "models" / f"model_{name}.bin").read_bytes()
            offset = dll.find(generated)
            assert offset >= 0, f"Packaged DLL does not contain the generated {name} model"
            packed.write_bytes(dll[offset:offset + len(generated)])
            original = models / source
            check()
            print(f"PASS: {name} model from DLL restores every original byte", flush=True)
    print("PASS: lossless model decoding, block boundaries and malformed data")


if __name__ == "__main__":
    main()
