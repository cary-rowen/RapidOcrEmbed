"""Build the small/medium Windows x64 DLLs with FP32 embedded models."""
import argparse
from pathlib import Path
import os
import subprocess
import sys
import shutil
import tempfile

# 模型版本配置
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

# 共用的文本方向模型
CLS_MODEL = "PP-LCNet_x1_0_textline_ori_infer.onnx"
KEYS_FILE = "ppocr_keys_v6.txt"
# 表格识别模型 (ONNX格式)
TABLE_MODEL = "SLANet_plus_onnx/SLANet_plus.onnx"
TABLE_CONFIG = "SLANet_plus_onnx/SLANet_plus.yml"
TABLE_KEYS_FILE = "slanet_keys.txt"

DEPS_DIR = os.path.abspath(os.environ.get(
    "OCR_DEPS_DIR", os.path.join(os.path.dirname(__file__), "..", "build", "source-deps", "install")))
MNN_CONVERTER = os.path.join(DEPS_DIR, "mnn", "bin", "MNNConvert.exe")

def find_mnn_converter():
    return MNN_CONVERTER if os.path.isfile(MNN_CONVERTER) else None


def model_to_header(input_path, output_path, key):
    """将模型文件转换为C头文件 (流式写入，低内存)"""
    var_name = f"{key}_model"
    if key == 'keys':
        var_name = "keys_data"

    chunk_size = 4096

    with open(output_path, 'w', encoding='utf-8') as f:
        if key == 'keys':
            with open(input_path, 'r', encoding='utf-8') as tf:
                text_content = tf.read()
            data = ("blank\n" + text_content).encode('utf-8')
            total = len(data)
            f.write(f'// Auto-generated from {os.path.basename(input_path)}\n')
            f.write(f'// Model size: {total} bytes\n\n')
            f.write(f'#ifndef __{var_name.upper()}_H__\n')
            f.write(f'#define __{var_name.upper()}_H__\n\n')
            f.write(f'const unsigned char {var_name}[] = {{\n')
            for i in range(0, total, 16):
                chunk = data[i:i+16]
                hex_values = ', '.join(f'0x{b:02x}' for b in chunk)
                f.write(f'    {hex_values},\n')
            f.write(f'}};\n\n')
            f.write(f'const size_t {var_name}_size = {total};\n\n')
            f.write(f'#endif //__{var_name.upper()}_H__\n')
        else:
            total = os.path.getsize(input_path)
            f.write(f'// Auto-generated from {os.path.basename(input_path)}\n')
            f.write(f'// Model size: {total} bytes\n\n')
            f.write(f'#ifndef __{var_name.upper()}_H__\n')
            f.write(f'#define __{var_name.upper()}_H__\n\n')
            f.write(f'const unsigned char {var_name}[] = {{\n')
            with open(input_path, 'rb') as rf:
                offset = 0
                while offset < total:
                    buf = rf.read(chunk_size)
                    if not buf:
                        break
                    for i in range(0, len(buf), 16):
                        line = buf[i:i+16]
                        hex_values = ', '.join(f'0x{b:02x}' for b in line)
                        f.write(f'    {hex_values},\n')
                    offset += len(buf)
            f.write(f'}};\n\n')
            f.write(f'const size_t {var_name}_size = {total};\n\n')
            f.write(f'#endif //__{var_name.upper()}_H__\n')

    print(f'Generated: {output_path} ({total / 1024:.1f} KB)')
    return total


def convert_to_mnn(onnx_path, converter_path):
    """Convert with the source-built MNN converter, preserving FP32 weights."""
    mnn_path = os.path.splitext(onnx_path)[0] + '.mnn'
    if not os.path.isfile(onnx_path):
        raise FileNotFoundError(onnx_path)
    print(f'Converting {os.path.basename(onnx_path)} to MNN (FP32)...')
    with tempfile.TemporaryDirectory(prefix="mnn-convert-") as temporary:
        tmp_onnx = os.path.join(temporary, 'model.onnx')
        tmp_mnn = os.path.join(temporary, 'model.mnn')
        shutil.copy2(onnx_path, tmp_onnx)
        subprocess.run([converter_path, '-f', 'ONNX', '--modelFile', tmp_onnx,
                        '--MNNModel', tmp_mnn, '--bizCode', 'biz'], check=True)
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

    # 清理输出目录
    if os.path.exists(output_dir):
        for f in os.listdir(output_dir):
            if f.endswith('.h'):
                os.remove(os.path.join(output_dir, f))

    os.makedirs(output_dir, exist_ok=True)

    total_size = 0

    # 查找MNN转换器
    converter_path = find_mnn_converter()
    if not converter_path:
        print("ERROR: MNNConvert not found! Run build_dependencies.py first.")
        sys.exit(1)
    print(f'Using MNN converter: {converter_path}')

    # det模型 (MNN格式)
    det_path = os.path.join(models_dir, config["det"])
    if os.path.exists(det_path):
        det_path = convert_to_mnn(det_path, converter_path)
        size = model_to_header(det_path, os.path.join(output_dir, "model_det.h"), "det")
        total_size += size

    # cls模型 (MNN格式)
    cls_path = os.path.join(models_dir, CLS_MODEL)
    if os.path.exists(cls_path):
        cls_path = convert_to_mnn(cls_path, converter_path)
        size = model_to_header(cls_path, os.path.join(output_dir, "model_cls.h"), "cls")
        total_size += size

    # rec模型 (MNN格式)
    rec_path = os.path.join(models_dir, config["rec"])
    if os.path.exists(rec_path):
        rec_path = convert_to_mnn(rec_path, converter_path)
        size = model_to_header(rec_path, os.path.join(output_dir, "model_rec.h"), "rec")
        total_size += size

    # keys文件 - 强制从配置文件重新生成
    keys_path = os.path.join(models_dir, KEYS_FILE)
    rec_config_path = os.path.join(models_dir, config["rec_config"])
    if os.path.exists(rec_config_path):
        with open(rec_config_path, 'r', encoding='utf-8') as f:
            rec_config = yaml.safe_load(f)
        character_dict = rec_config['PostProcess']['character_dict']
        with open(keys_path, 'w', encoding='utf-8') as f:
            for char in character_dict:
                f.write(char + '\n')
        print(f'Generated keys file: {keys_path}')
        size = model_to_header(keys_path, os.path.join(output_dir, "model_keys.h"), "keys")
        total_size += size

    # 表格识别模型 (ONNX格式)
    table_model_path = os.path.join(models_dir, TABLE_MODEL)
    if os.path.exists(table_model_path):
        size = model_to_header(table_model_path, os.path.join(output_dir, "model_table.h"), "table")
        total_size += size
        print(f'Table model embedded (ONNX): {table_model_path}')

    # 表格字典文件 - 从配置文件生成
    table_config_path = os.path.join(models_dir, TABLE_CONFIG)
    table_keys_path = os.path.join(models_dir, TABLE_KEYS_FILE)
    if os.path.exists(table_config_path):
        with open(table_config_path, 'r', encoding='utf-8') as f:
            table_config = yaml.safe_load(f)
        table_dict = list(table_config['PostProcess']['character_dict'])
        if table_config['PostProcess'].get('merge_no_span_structure', True):
            if "<td></td>" not in table_dict:
                table_dict.append("<td></td>")
            if "<td>" in table_dict:
                table_dict.remove("<td>")
        with open(table_keys_path, 'w', encoding='utf-8') as f:
            for char in table_dict:
                f.write(char + '\n')
        print(f'Generated table keys file: {table_keys_path}')
        size = model_to_header(table_keys_path, os.path.join(output_dir, "model_table_keys.h"), "table_keys")
        total_size += size

    # 生成embedded_models.h
    models_header = os.path.join(output_dir, "embedded_models.h")
    with open(models_header, 'w', encoding='utf-8') as f:
        f.write(f'// Auto-generated embedded models header\n')
        f.write(f'// PP-OCRv6 {version} models: OCR(MNN) + Table(ONNX)\n')
        f.write(f'// Include this header to use embedded models\n\n')
        f.write('#ifndef _EMBEDDED_MODELS_H_\n')
        f.write('#define _EMBEDDED_MODELS_H_\n\n')
        f.write('#include "model_det.h"\n')
        f.write('#include "model_cls.h"\n')
        f.write('#include "model_rec.h"\n')
        f.write('#include "model_keys.h"\n')
        f.write('#include "model_table.h"\n')
        f.write('#include "model_table_keys.h"\n\n')
        f.write('#endif //_EMBEDDED_MODELS_H_\n')

    print(f'Total embedded size: {total_size / 1024 / 1024:.2f} MB')
    return total_size


def build_version(version, base_dir, models_dir):
    headers = os.path.join(base_dir, "build", "generated", "models")
    generate_embedded_models(version, models_dir, headers)
    binary = os.path.join(base_dir, "build", f"windows-x64-{version}")
    name = f"RapidOcrOnnx_{version}"
    configure = [
        "cmake", "-S", base_dir, "-B", binary,
        "-G", "Visual Studio 17 2022", "-T", "v143,host=x64", "-A", "x64",
        "-DCMAKE_CONFIGURATION_TYPES=Release", f"-DOCR_DEPS_DIR={DEPS_DIR}",
        "-DOCR_EMBEDDED_MODELS=ON", f"-DOCR_DLL_NAME={name}",
    ]
    if subprocess.run(configure).returncode:
        return False
    # Large model headers need substantial compiler memory.
    jobs = 1 if version == "medium" else 2
    if subprocess.run(["cmake", "--build", binary, "--config", "Release",
                       "--target", "RapidOcrOnnx", "--parallel", str(jobs)]).returncode:
        return False
    outputs = [Path(binary) / "Release" / f"{name}.{ext}" for ext in ("dll", "lib")]
    if not all(path.is_file() and path.stat().st_size for path in outputs):
        raise RuntimeError("Build output is missing or empty")
    destination = Path(base_dir) / "dist" / version
    destination.mkdir(parents=True, exist_ok=True)
    for path in outputs:
        shutil.copy2(path, destination / path.name)
        print(f"Built: {destination / path.name}")
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("variant", choices=tuple(MODEL_VERSIONS), nargs="?", default="small")
    args = parser.parse_args()
    base_dir = str(Path(__file__).resolve().parents[1])
    models_dir = os.path.join(base_dir, "models")
    if not os.path.exists(models_dir):
        print("Run scripts/download_models.py first.", file=sys.stderr)
        return 1
    if not find_mnn_converter():
        print("Run scripts/build_dependencies.py first.", file=sys.stderr)
        return 1
    return 0 if build_version(args.variant, base_dir, models_dir) else 1


if __name__ == "__main__":
    sys.exit(main())
