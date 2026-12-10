# DLL 源码构建与发布

构建目标为 Windows x64、CPU、FP32、静态 CRT `/MT` 的 small / medium DLL。
使用 Visual Studio 2022 / v143、Windows SDK、Git、Python 3.11 x64 和 CMake 3.31.10。

## 依赖与模型

`scripts/dependencies.json` 固定 MNN 3.6.2、
ONNX Runtime 1.26.0 和 OpenCV 4.6.0 的源码提交。MNNConvert 与 MNN 运行库
来自同一提交；ORT 的 Protobuf、FlatBuffers 等依赖和代码生成器也从源码构建。
OpenCV 编译 core、imgproc、imgcodecs 和所需图像编解码库，关闭 IPP、FFmpeg 等
预编译后端。模型不做 FP16/INT8 量化。

MNN 的私有 FlatBuffers 符号使用独立命名空间，DLL 无需 `/FORCE:MULTIPLE`。
`cmake/onnxruntime-install.patch` 修正 ORT
静态依赖包的安装；补丁不改推理代码。

`download_models.py` 从固定提交下载官方预训练 ONNX 权重和字典配置，保存到 `models/`。
`build.py` 使用源码构建的 MNNConvert 转换 OCR 模型，表格模型保持 ONNX 格式，
随后在 `build/windows-x64-<variant>/generated/models/` 生成各版本独立的内嵌头文件。
发布的 DLL 不依赖外部模型文件。

## 本地复现

在仓库根目录运行：

```powershell
python -m pip install PyYAML==6.0.3 cmake==3.31.10
$env:PYTHONUTF8 = '1'
python scripts/build_dependencies.py --jobs 2
python scripts/download_models.py small
python scripts/build.py small
python tests/smoke_dll.py dist/small/RapidOcrOnnx_small.dll dist/small/RapidOcrOnnx_small.lib
python tests/dll_lifetime.py dist/small/RapidOcrOnnx_small.dll
python tests/ocr_regression.py dist/small/RapidOcrOnnx_small.dll small
python examples/ocr.py --dll dist/small/RapidOcrOnnx_small.dll tests/fixtures/mixed-text.jpg
```

将下载、构建和验证命令中的 `small` 替换成 `medium` 即可构建另一档。
依赖目录默认为 `build/source-deps/install`；如果为 `build_dependencies.py`
指定了 `--work-dir`，将环境变量 `OCR_DEPS_DIR` 设为对应的 `install` 目录。
模型转换每次重新执行，避免沿用旧转换器的输出。
依赖工作目录中的源码由脚本管理；每次构建会恢复固定提交，再应用当前补丁。

DLL 编译目录为 `build/windows-x64-small` 或 `build/windows-x64-medium`。
大型模型头文件消耗较多编译内存，medium 使用串行构建。`third_party/img2table`
由根目录的 CMake 项目直接编入 DLL，两种表格模式均由 DLL 回归测试覆盖。

## CI 与 Release

[GitHub Actions](https://github.com/cary-rowen/RapidOcrEmbed/actions/workflows/dll.yml)
先从源码构建依赖，再交给独立的 small/medium 任务使用。流水线验证导出及导入库、
实际 OCR/表格推理、CTC 解码、资源生命周期、失败恢复和包内 Python 示例。
CI 还检查 DLL 不依赖外部 MNN、ORT、OpenCV 或动态 VC CRT DLL，并记录识别输出。

ZIP 包含 DLL、导入库、C API 头文件、`ocr.py`、构建说明、许可证、NOTICE、
`SHA256SUMS.txt` 和 `build-manifest.json`。清单记录源码提交、CMake 配置和
ORT 安装补丁的 SHA256；ORT 传递依赖版本见包内 `LICENSES/onnxruntime-dependencies.txt`。
包内同时保留 ONNX Runtime 的第三方声明和 OpenCV 安装的编解码库许可文本。

全部检查通过后上传 ZIP。`v*` 标签触发 Release，已有 Release 不会被覆盖。
解压 Release 后，可在包目录运行 `python ocr.py --dll RapidOcrOnnx_small.dll image.jpg`；
medium 包使用 `RapidOcrOnnx_medium.dll`。示例需要 64 位 Python，不需要额外的 Python 包。

对比不同构建的识别输出可运行 `python tests/snapshot_dll.py <DLL> <JSON>`。
快照不含耗时；更换编译器或推理库可能影响浮点末位，现有用例并非完整准确率评测。
