# small / medium DLL 源码构建与发布

[GitHub Actions](https://github.com/cary-rowen/RapidOcrEmbed/actions/workflows/dll.yml)
先从源码编译依赖，再分别构建 small 和 medium。两个版本的导出、OCR/表格推理、
字典与 CTC 解码、资源生命周期、失败恢复检查全部通过后，才上传 DLL 压缩包。
`v*` 标签还会自动创建 Release；已有 Release 不会被覆盖。

## 构建范围

- MNN 运行库及 MNNConvert：3.6.2，同一源码提交。
- ONNX Runtime：1.26.0，包括其 Protobuf、FlatBuffers 等传递依赖和代码生成器。
- OpenCV：4.6.0，core、imgproc、imgcodecs 及自带图像编解码库。
- 本项目 DLL、导入库和原生测试程序。

三套依赖的源码提交固定在 `RapidOcrEmbed/dependencies.json`。构建统一使用
Visual Studio 2022 / v143、Windows x64、Release、静态 CRT `/MT`。
MNN 内部 FlatBuffers 使用独立命名空间，DLL 不使用 `/FORCE:MULTIPLE`。
OpenCV 关闭需要预编译组件的 IPP/FFmpeg 等可选后端，保留 CPU 图像处理。
CI 检查最终 DLL 不依赖外部 MNN、ORT、OpenCV 或动态 VC CRT DLL。

源码依赖在每次工作流中构建一次，通过本次运行的 artifact 交给 small/medium
两个任务复用。不读取仓库里的 RAR，也不安装预编译 MNN Python 包。
生成的 `build-manifest.json` 记录源码提交、配置命令和 CMake 版本，并随 DLL 发布。
ORT 的传递依赖版本/校验值见包内 `LICENSES/onnxruntime-dependencies.txt`。
ORT 另应用 `RapidOcrEmbed/cmake/onnxruntime-install.patch`，启用传递依赖安装并修正
静态 CMake 包的路径；不改推理代码。补丁和它的 SHA256 随构建清单一起发布。
small/medium 在全新的 CI 机器上只接收安装产物，通过真实 DLL 的编译和推理测试
验证依赖包完整性；构建脚本单元测试在依赖任务中运行一次。

“源码构建”指上述程序库与转换器；MSVC、Windows SDK、Python、CMake、Git 是构建工具。
官方预训练 ONNX 权重和字典配置仍由 `download_models.py` 从固定提交下载，
本流程不训练模型。目标为 CPU、FP32，OCR 使用 MNN，表格使用 ONNX Runtime。
Qt 应用不在这条 DLL 流水线内。

## 本地复现

安装 Visual Studio 2022 C++ 桌面开发工作负载（v143 和 Windows SDK）、
Git、Python 3.11 x64。在仓库根目录运行：

```powershell
python -m pip install PyYAML==6.0.3 cmake==3.31.10
$env:PYTHONUTF8 = '1'
$env:CMAKE_GENERATOR = 'Visual Studio 17 2022'
python RapidOcrEmbed/build_dependencies.py --jobs 2
python RapidOcrEmbed/download_models.py small
python RapidOcrEmbed/build.py small --quant none --dll-only
python RapidOcrEmbed/tests/smoke_dll.py RapidOcrEmbed/output/RapidOcrOnnx_small_none.dll RapidOcrEmbed/output/RapidOcrOnnx_small_none_import.lib
python RapidOcrEmbed/tests/dll_lifetime.py RapidOcrEmbed/output/RapidOcrOnnx_small_none.dll
python RapidOcrEmbed/tests/ocr_regression.py RapidOcrEmbed/output/RapidOcrOnnx_small_none.dll small
```

将下载、构建、验证命令中的 `small` 替换成 `medium` 可构建另一档，依赖无需重建。
默认依赖目录为 `build/source-deps/install`；使用 `--work-dir` 改变依赖工作目录时，
设置 `OCR_DEPS_DIR` 指向对应的 `install` 目录。
源码 DLL 构建目录带 `-source` 后缀，与旧压缩包构建目录隔离。
转换器每次重新生成 MNN 模型，避免沿用旧转换器的输出。

每个 ZIP 包含 DLL、导入库、`OcrLiteCApi.h`、许可证、NOTICE、构建清单及 DLL SHA256。
C++ 调用者包含头文件时需定义 `__EMBEDDED_MODELS__`，不要定义库内部使用的 `__CLIB__`。
模型均已内嵌，无需在用户机器上下载。

对比不同构建的输出可运行 `tests/snapshot_dll.py <DLL> <JSON>`。
更换推理库或编译器可能影响浮点末位；现有回归测试不等于完整准确率或性能评测。
