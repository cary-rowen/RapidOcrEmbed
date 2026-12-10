"""Build the small/medium Windows x64 DLLs with FP32 embedded models."""

import argparse
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MODEL_VERSIONS = {
    "small": {
        "det": "PP-OCRv6_small_det_onnx/PP-OCRv6_small_det_onnx.onnx",
        "rec": "PP-OCRv6_small_rec_onnx/PP-OCRv6_small_rec_onnx.onnx",
        "rec_config": "PP-OCRv6_small_rec_onnx/PP-OCRv6_small_rec_onnx.yml",
    },
    "medium": {
        "det": "PP-OCRv6_medium_det_onnx/PP-OCRv6_medium_det_onnx.onnx",
        "rec": "PP-OCRv6_medium_rec_onnx/PP-OCRv6_medium_rec_onnx.onnx",
        "rec_config": "PP-OCRv6_medium_rec_onnx/PP-OCRv6_medium_rec_onnx.yml",
    },
}

CLS_MODEL = "PP-LCNet_x1_0_textline_ori_infer.onnx"
KEYS_FILE = "ppocr_keys_v6.txt"
TABLE_MODEL = "SLANet_plus_onnx/SLANet_plus.onnx"
TABLE_CONFIG = "SLANet_plus_onnx/SLANet_plus.yml"
TABLE_KEYS_FILE = "slanet_keys.txt"

DEPS_DIR = os.path.abspath(
    os.environ.get(
        "OCR_DEPS_DIR",
        os.path.join(os.path.dirname(__file__), "..", "build", "source-deps", "install"),
    )
)
MNN_CONVERTER = os.path.join(DEPS_DIR, "mnn", "bin", "MNNConvert.exe")


def model_to_header(input_path, output_path, key):
    """Stream model bytes into a header; prepend the CTC blank to the OCR dictionary."""
    var_name = "keys_data" if key == "keys" else f"{key}_model"
    if key == "keys":
        data = ("blank\n" + Path(input_path).read_text(encoding="utf-8")).encode("utf-8")
        total = len(data)
        source = io.BytesIO(data)
    else:
        total = os.path.getsize(input_path)
        source = open(input_path, "rb")

    with source, open(output_path, "w", encoding="utf-8", newline="\n") as header:
        header.write(f"// Auto-generated from {os.path.basename(input_path)}\n")
        header.write(f"// Model size: {total} bytes\n\n")
        header.write(f"#ifndef __{var_name.upper()}_H__\n")
        header.write(f"#define __{var_name.upper()}_H__\n\n")
        header.write("#include <stddef.h>\n\n")
        header.write(f"const unsigned char {var_name}[] = {{\n")
        while chunk := source.read(4096):
            for i in range(0, len(chunk), 16):
                values = ", ".join(f"0x{byte:02x}" for byte in chunk[i : i + 16])
                header.write(f"    {values},\n")
        header.write("};\n\n")
        header.write(f"const size_t {var_name}_size = {total};\n\n")
        header.write(f"#endif //__{var_name.upper()}_H__\n")

    print(f"Generated: {output_path} ({total / 1024:.1f} KiB)")
    return total


def convert_to_mnn(onnx_path, converter_path):
    """Convert with the source-built MNN converter, preserving FP32 weights."""
    mnn_path = os.path.splitext(onnx_path)[0] + ".mnn"
    if not os.path.isfile(onnx_path):
        raise FileNotFoundError(onnx_path)
    print(f"Converting {os.path.basename(onnx_path)} to MNN (FP32)...")
    with tempfile.TemporaryDirectory(prefix="mnn-convert-") as temporary:
        tmp_onnx = os.path.join(temporary, "model.onnx")
        tmp_mnn = os.path.join(temporary, "model.mnn")
        shutil.copy2(onnx_path, tmp_onnx)
        subprocess.run(
            [
                converter_path,
                "-f",
                "ONNX",
                "--modelFile",
                tmp_onnx,
                "--MNNModel",
                tmp_mnn,
                "--bizCode",
                "biz",
            ],
            check=True,
        )
        if not os.path.isfile(tmp_mnn) or os.path.getsize(tmp_mnn) == 0:
            raise RuntimeError(f"MNN conversion produced no model: {onnx_path}")
        shutil.copy2(tmp_mnn, mnn_path)
    return mnn_path


def generate_embedded_models(version, models_dir, output_dir):
    """Generate model and dictionary headers for the requested variant."""
    import yaml

    config = MODEL_VERSIONS[version]
    for relative_path in (*config.values(), CLS_MODEL, TABLE_MODEL, TABLE_CONFIG):
        path = os.path.join(models_dir, relative_path)
        if not os.path.isfile(path) or os.path.getsize(path) == 0:
            raise FileNotFoundError(f"Required model/config is missing or empty: {path}")

    converter_path = MNN_CONVERTER
    if not os.path.isfile(converter_path):
        raise FileNotFoundError("MNNConvert not found. Run scripts/build_dependencies.py first.")

    if os.path.exists(output_dir):
        for f in os.listdir(output_dir):
            if f.endswith(".h"):
                os.remove(os.path.join(output_dir, f))

    os.makedirs(output_dir, exist_ok=True)

    total_size = 0

    print(f"Using MNN converter: {converter_path}")

    for key, relative_path in (("det", config["det"]), ("cls", CLS_MODEL), ("rec", config["rec"])):
        model_path = convert_to_mnn(os.path.join(models_dir, relative_path), converter_path)
        total_size += model_to_header(model_path, os.path.join(output_dir, f"model_{key}.h"), key)

    keys_path = os.path.join(models_dir, KEYS_FILE)
    rec_config_path = os.path.join(models_dir, config["rec_config"])
    with open(rec_config_path, "r", encoding="utf-8") as f:
        rec_config = yaml.safe_load(f)
    character_dict = rec_config["PostProcess"]["character_dict"]
    with open(keys_path, "w", encoding="utf-8") as f:
        for char in character_dict:
            f.write(char + "\n")
    print(f"Generated keys file: {keys_path}")
    size = model_to_header(keys_path, os.path.join(output_dir, "model_keys.h"), "keys")
    total_size += size

    table_model_path = os.path.join(models_dir, TABLE_MODEL)
    size = model_to_header(table_model_path, os.path.join(output_dir, "model_table.h"), "table")
    total_size += size
    print(f"Table model embedded (ONNX): {table_model_path}")

    table_config_path = os.path.join(models_dir, TABLE_CONFIG)
    table_keys_path = os.path.join(models_dir, TABLE_KEYS_FILE)
    with open(table_config_path, "r", encoding="utf-8") as f:
        table_config = yaml.safe_load(f)
    table_dict = list(table_config["PostProcess"]["character_dict"])
    if table_config["PostProcess"].get("merge_no_span_structure", True):
        if "<td></td>" not in table_dict:
            table_dict.append("<td></td>")
        if "<td>" in table_dict:
            table_dict.remove("<td>")
    with open(table_keys_path, "w", encoding="utf-8") as f:
        for char in table_dict:
            f.write(char + "\n")
    print(f"Generated table keys file: {table_keys_path}")
    size = model_to_header(
        table_keys_path, os.path.join(output_dir, "model_table_keys.h"), "table_keys"
    )
    total_size += size

    models_header = os.path.join(output_dir, "embedded_models.h")
    with open(models_header, "w", encoding="utf-8") as f:
        f.write("// Auto-generated embedded models header\n")
        f.write(f"// PP-OCRv6 {version} models: OCR(MNN) + Table(ONNX)\n")
        f.write("// Include this header to use embedded models\n\n")
        f.write("#ifndef _EMBEDDED_MODELS_H_\n")
        f.write("#define _EMBEDDED_MODELS_H_\n\n")
        f.write('#include "model_det.h"\n')
        f.write('#include "model_cls.h"\n')
        f.write('#include "model_rec.h"\n')
        f.write('#include "model_keys.h"\n')
        f.write('#include "model_table.h"\n')
        f.write('#include "model_table_keys.h"\n\n')
        f.write("#endif //_EMBEDDED_MODELS_H_\n")

    print(f"Total embedded size: {total_size / 1024 / 1024:.2f} MiB")
    return total_size


def build_version(version, base_dir, models_dir):
    binary = os.path.join(base_dir, "build", f"windows-x64-{version}")
    headers = os.path.join(binary, "generated", "models")
    generate_embedded_models(version, models_dir, headers)
    name = f"RapidOcrOnnx_{version}"
    configure = [
        "cmake",
        "--fresh",
        "-S",
        base_dir,
        "-B",
        binary,
        "-G",
        "Visual Studio 17 2022",
        "-T",
        "v143,host=x64",
        "-A",
        "x64",
        "-DCMAKE_CONFIGURATION_TYPES=Release",
        f"-DOCR_DEPS_DIR={DEPS_DIR}",
        "-DOCR_EMBEDDED_MODELS=ON",
        f"-DOCR_DLL_NAME={name}",
    ]
    subprocess.run(configure, check=True)
    # Large model headers need substantial compiler memory.
    jobs = 1 if version == "medium" else 2
    subprocess.run(
        [
            "cmake",
            "--build",
            binary,
            "--config",
            "Release",
            "--target",
            "RapidOcrOnnx",
            "--parallel",
            str(jobs),
        ],
        check=True,
    )
    outputs = [Path(binary) / "Release" / f"{name}.{ext}" for ext in ("dll", "lib")]
    if not all(path.is_file() and path.stat().st_size for path in outputs):
        raise RuntimeError("Build output is missing or empty")
    destination = Path(base_dir) / "dist" / version
    destination.mkdir(parents=True, exist_ok=True)
    for path in outputs:
        shutil.copy2(path, destination / path.name)
        print(f"Built: {destination / path.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=tuple(MODEL_VERSIONS), nargs="?", default="small")
    args = parser.parse_args()
    base_dir = str(Path(__file__).resolve().parents[1])
    models_dir = os.path.join(base_dir, "models")
    try:
        build_version(args.variant, base_dir, models_dir)
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
