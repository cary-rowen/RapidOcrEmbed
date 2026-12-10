# RapidOcrEmbed

Windows x64 OCR DLL，内嵌 PP-OCRv6 文字识别模型和 SLANet Plus 表格模型。
提供 small / medium 两种版本，使用 CPU、FP32 和静态 CRT；无需安装
MNN、ONNX Runtime、OpenCV 或另外下载模型。

[下载 Release](https://github.com/cary-rowen/RapidOcrEmbed/releases) ·
[CI 构建](https://github.com/cary-rowen/RapidOcrEmbed/actions/workflows/dll.yml) ·
[源码构建说明](docs/build.md)

## 使用

解压对应版本的 Release。包内包含 DLL、C/C++ 导入库、`OcrLiteCApi.h`、
Python 调用示例、构建清单和许可证。small 和 medium 使用同一套 C API。

使用 **64 位 Python 3.11 或更新版本**运行包内示例，无需安装第三方 Python 包：

```powershell
python ocr.py --dll RapidOcrOnnx_small.dll image.jpg
```

仓库中的相同示例位于 [`examples/ocr.py`](examples/ocr.py)。它演示初始化、读取图片字节、
使用默认参数识别、取得 UTF-8 文本，以及在 `finally` 中销毁句柄。
连续识别多张图片时应复用句柄，在所有请求结束后再销毁。

接口定义以 [`include/OcrLiteCApi.h`](include/OcrLiteCApi.h) 为准：

| 接口 | 用途 |
|------|------|
| `OcrInitEmbedded` / `OcrDestroy` | 创建、销毁模型句柄 |
| `OcrDetectMem` / `OcrGetResult` | 从图片字节识别，读取文本 |
| `OcrDetectMemEx` / `OcrGetBlock*` | 获取文本块、位置、置信度 |
| `OcrInitTableEmbedded` / `OcrDetectTableMem` | 表格识别 |
| `OcrSetTableMode` | 选择 SLANet（0）或 img2table（1） |
| `OcrGetTableResult` | 读取表格 HTML |
| `OcrFreeResult` | 释放由 `OcrGetResultMem` 或 `OcrGetTableResultMem` 分配的内存 |

调用者自己提供 `OcrGetResult` 的缓冲区时无需调用 `OcrFreeResult`。
两个 `*ResultMem` 返回的非空指针必须交回 DLL 释放，包括长度为 0 的结果。
按函数名称导入；导出序号不是稳定接口。C++ 调用者定义 `__EMBEDDED_MODELS__`，
不定义库内部使用的 `__CLIB__`。

## 构建

安装 Visual Studio 2022 C++ 工作负载（v143、Windows SDK）、Git 和 64 位 Python。
在仓库根目录运行：

```powershell
python -m pip install PyYAML==6.0.3 cmake==3.31.10
python scripts/build_dependencies.py --jobs 2
python scripts/download_models.py small
python scripts/build.py small
python examples/ocr.py --dll dist/small/RapidOcrOnnx_small.dll tests/fixtures/mixed-text.jpg
```

将 `small` 替换成 `medium` 可构建另一版本。依赖编译一次即可复用。
构建只生成 DLL 和导入库，不包含桌面应用或量化选项。CI 同时验证两种版本，
通过后提供构件；推送 `v*` 标签会发布 Release。

## 目录

```text
include/                 C API 和内部 C++ 头文件
src/                     OCR、表格识别与 C API 实现
scripts/                 源码依赖构建、模型下载、DLL 构建
cmake/                   ONNX Runtime 安装修正补丁
third_party/img2table/   DLL 使用的表格识别 C++ 源码
tests/                   构建、接口、资源生命周期和识别回归测试
tests/fixtures/          文字和表格识别的回归图片
examples/                可运行的 DLL 调用示例
docs/                    构建说明
models/                  下载的模型，不纳入 Git
build/                   源码依赖、生成头文件和编译目录，不纳入 Git
dist/                    DLL 和导入库，不纳入 Git
```

MNN 负责文字识别，ONNX Runtime 负责表格模型推理，OpenCV 负责图像处理；
三者及模型转换器均由固定源码提交构建。模型权重仍使用固定版本的官方预训练模型。

## 许可证

基于 [RapidAI/RapidOcrOnnx](https://github.com/RapidAI/RapidOcrOnnx) 的派生项目。
项目许可证见 [LICENSE](LICENSE)，保留的第三方代码及模型归属见
[NOTICE](NOTICE) 和 [LICENSES](LICENSES)。
