# DLL 构建与发布

[English](build.md) · 简体中文

支持的构建目标为 Windows x64、CPU、FP32、Release 配置，使用静态 C 运行库（`/MT`）。
需要安装 Visual Studio 2022 v143 C++ 工具、Windows SDK、Git 和
64 位 Python 3.11 或更新版本。构建工具版本固定在 `requirements-build.txt` 中，
当前为 CMake 3.31.10 和 PyYAML 6.0.3。

## 源码与模型

[`scripts/dependencies.json`](https://github.com/cary-rowen/RapidOcrEmbed/blob/main/scripts/dependencies.json)
通过完整提交哈希固定 MNN 3.6.2、ONNX Runtime 1.26.0 和 OpenCV 4.6.0 的源码。
MNNConvert 与 MNN 使用同一提交。ONNX Runtime 所需的库和代码生成器，包括
Protobuf 和 FlatBuffers，也从源码构建。OpenCV 包含 `core`、`imgproc`、`imgcodecs`
及所需的图像编解码库；IPP、FFmpeg 和 GPU 后端均关闭。

源码构建范围包括链接进 DLL 的依赖库和模型转换器。构建使用已安装的 Windows 工具、
SDK、Python 和 CMake，不重新构建操作系统或编译工具链。

MNN 的私有 FlatBuffers 符号使用独立命名空间，DLL 不需要 `/FORCE:MULTIPLE`。
[`cmake/onnxruntime-install.patch`](https://github.com/cary-rowen/RapidOcrEmbed/blob/main/cmake/onnxruntime-install.patch)
修正 ONNX Runtime 静态包及其依赖的安装方式，不修改推理代码。
[`cmake/mnn-logging.patch`](https://github.com/cary-rowen/RapidOcrEmbed/blob/main/cmake/mnn-logging.patch)
将 CPU 能力信息限制为详细日志构建，并把 MNN 诊断信息输出到标准错误。
成功的 DLL 调用不会打印识别数据或调试日志。

[`scripts/download_models.py`](https://github.com/cary-rowen/RapidOcrEmbed/blob/main/scripts/download_models.py)
从固定的 Hugging Face 提交下载官方预训练 ONNX 权重和字典配置。
本项目不训练或量化模型。`scripts/build.py` 使用 MNNConvert 转换 OCR 模型，
表格模型保留为 ONNX 格式；FP32 权重和字典均嵌入 DLL，Release 用户不需要外部模型文件。

## 本地构建

以下命令应在[仓库](https://github.com/cary-rowen/RapidOcrEmbed)工作副本根目录执行，
不能在解压后的 Release 包中执行：

```powershell
python -m pip install -r requirements-build.txt
$env:PYTHONUTF8 = '1'
python scripts/build_dependencies.py --jobs 2
python scripts/download_models.py small
python scripts/build.py small
python tests/smoke_dll.py dist/small/RapidOcrOnnx_small.dll dist/small/RapidOcrOnnx_small.lib
python tests/dll_lifetime.py dist/small/RapidOcrOnnx_small.dll
python tests/ocr_regression.py dist/small/RapidOcrOnnx_small.dll small
python examples/ocr.py --dll dist/small/RapidOcrOnnx_small.dll tests/fixtures/mixed-text.jpg
```

将下载、构建和验证命令中的 `small` 替换为 `medium` 可构建另一版本。
同一工作副本中应顺序构建：生成的 C++ 头文件按版本隔离，但 `models/` 中的下载文件、
转换产物和字典共用目录。CI 为每个版本使用独立工作副本。

依赖默认安装到 `build/source-deps/install`。若需使用其他位置，为
`build_dependencies.py` 指定 `--work-dir`，并在运行 `build.py` 前将 `OCR_DEPS_DIR`
设为该工作目录下的 `install` 子目录。

依赖工作目录由构建脚本管理。每次运行会恢复固定源码提交并应用当前补丁，
该目录中对受 Git 跟踪源码的修改会被丢弃。CMake 使用 `--fresh` 重新配置，
清除缓存设置和依赖包路径，同时保留编译产物。每次构建 DLL 都会重新转换模型。
依赖构建失败时不会保留成功清单。

DLL 编译目录为 `build/windows-x64-small` 和 `build/windows-x64-medium`，
各自的模型头文件位于 `generated/models/` 子目录。输出为
`dist/<variant>/RapidOcrOnnx_<variant>.dll` 和 `.lib`。
大型模型头文件需要较多编译内存，medium DLL 使用单个编译任务。
`third_party/img2table` 由根目录 CMake 项目直接编入 DLL。

## CI 与发布包

[工作流](https://github.com/cary-rowen/RapidOcrEmbed/actions/workflows/dll.yml)
先执行格式和 lint 检查，再在 Windows 上构建依赖。small 和 medium 任务分别使用这份依赖构件。
每个任务验证公共导出、导入库、C 调用程序、Python 示例、实际 OCR 和表格推理、CTC 解码、
资源生命周期及失败后的恢复。导入检查会拒绝对独立 MNN、ONNX Runtime、OpenCV
或动态 Visual C++ 运行库的依赖；Windows 系统 DLL 仍然是运行要求。

通过验证的 ZIP 构件包含：

- DLL、导入库、`OcrLiteCApi.h` 和 `ocr.py`。
- 中英文构建指南、项目许可证和归属声明。
- `SHA256SUMS.txt`，记录 DLL 的 SHA-256 校验值。
- `build-manifest.json`，记录依赖源码提交、CMake 版本、配置命令和三方依赖补丁校验值。
- 已应用的补丁、依赖许可证和 ONNX Runtime 第三方声明。
  `LICENSES/onnxruntime-dependencies.txt` 记录其依赖来源。

推送 `v*` 标签后，只有两个版本均通过检查才会创建 GitHub Release。
手动运行工作流只生成构件，不发布 Release。已有 Release 不会被覆盖。
在解压后的包目录中运行：

```powershell
python ocr.py --dll RapidOcrOnnx_small.dll image.jpg
```

medium 包使用 `RapidOcrOnnx_medium.dll`。示例需要 64 位 Python，无需额外的 Python 包。

## 对比识别结果

```powershell
python tests/snapshot_dll.py path/to/library.dll build/snapshot.json
```

分别在独立进程中运行每个 DLL，再比较输出 JSON。快照不包含耗时字段。
CI 会上传两个版本的快照，但不会自动与此前构建进行比较。
编译器或推理库变更可能影响浮点分数的末位。现有图片用于回归验证，不构成全面的准确率评测。
