# RapidOcrEmbed

[English](README.md) · 简体中文

Windows x64 OCR DLL，内嵌 PP-OCRv6 文字模型和 SLANet Plus 表格模型。
small 和 medium 使用同一套 C API，均采用 CPU 推理、FP32 模型权重和静态 C 运行库。
无需另外安装 MNN、ONNX Runtime、OpenCV 或下载模型。

[下载 Release](https://github.com/cary-rowen/RapidOcrEmbed/releases) ·
[CI](https://github.com/cary-rowen/RapidOcrEmbed/actions/workflows/dll.yml) ·
[构建指南](docs/build.zh-CN.md) · [开发指南](docs/development.zh-CN.md)

## 快速开始

下载并解压 Release。每个包包含 DLL、对应的 C/C++ 导入库、公共头文件、Python 示例和许可声明。

使用 **64 位 Python 3.11 或更新版本**运行示例，无需安装第三方 Python 包：

```powershell
python ocr.py --dll RapidOcrOnnx_small.dll image.jpg
```

medium 包使用 `RapidOcrOnnx_medium.dll`。仓库中的示例位于
[`examples/ocr.py`](examples/ocr.py)，演示读取图片字节、初始化内嵌模型、使用默认参数识别、
解码 UTF-8 结果，以及在 `finally` 中销毁句柄。

## API 使用

公共接口定义见 [`include/OcrLiteCApi.h`](include/OcrLiteCApi.h)。
C 和 C++ 调用者可直接包含此头文件并链接对应的导入库，无需定义内嵌模型宏；
`__CLIB__` 仅供构建 DLL 使用。按函数名称导入，导出序号不属于稳定接口。

| 函数 | 用途 |
| --- | --- |
| `OcrInitEmbedded` / `OcrDestroy` | 创建、销毁模型句柄 |
| `OcrDetectMem` / `OcrGetResult` | 识别编码后的图片字节并读取文本 |
| `OcrDetectMemEx` / `OcrGetBlock*` | 读取文本块、位置和置信度 |
| `OcrInitTableEmbedded` / `OcrDetectTableMem` | 初始化并执行表格识别 |
| `OcrSetTableMode` | 选择 SLANet（0）或 img2table 有框表格检测（1） |
| `OcrGetTableResult` | 读取表格 HTML |
| `OcrFreeResult` | 释放两个 `*ResultMem` 函数分配的内存 |

连续识别图片时复用句柄。同一句柄的所有操作应串行执行，包括读取结果和销毁句柄。
读取结果前应检查初始化和识别函数的返回值。

初始化句柄时传入正数 `nThreads`，可同时设置 OCR 和 SLANet 的 CPU 推理线程数。
该参数作用于各推理引擎，并非宿主进程的线程总数上限。

文本结果使用 UTF-8 编码。调用者自行管理缓冲区时，先用空指针和容量 0 查询所需字节数，
再额外分配一个字节存放 NUL 终止符；这些缓冲区不应传给 `OcrFreeResult`。
`OcrGetResultMem` 和 `OcrGetTableResultMem` 返回的所有非空指针都必须由
`OcrFreeResult` 释放，包括报告文本长度为 0 的分配。这些内存可以在 OCR 句柄销毁后继续使用，
但必须在卸载 DLL 前释放。

### 排版策略

识别前调用 `OcrSetLayoutStrategy` 设置阅读顺序和分隔方式。
设置在下一次完成的 OCR 处理中使用后清空，包括表格检测内部的 OCR；
需要排版的每张图片都应重新设置。空策略保留默认 OCR 顺序，未知的非空键使用 `multi_para`。

| 键 | 排版方式 |
| --- | --- |
| `multi_para` | 多栏，按段落合并 |
| `multi_line` | 多栏，保留分行 |
| `multi_none` | 多栏，连接文本 |
| `single_para` | 单栏，按段落合并 |
| `single_line` | 单栏，保留分行 |
| `single_none` | 单栏，连接文本 |
| `single_code` | 单栏，保留代码缩进 |
| `single_vertical` | 竖排，列从右向左排列 |

`OcrGetLayoutStrategyCount` 和 `OcrGetLayoutStrategyInfo` 可枚举策略键及其中文名称、说明。
元数据缓冲区可传空指针；正数容量包含 NUL 终止符，容量不足时截断写入。
应分配足够空间以取得完整的 UTF-8 字符串。

## 从源码构建

安装 Visual Studio 2022 C++ 工作负载、v143 工具、Windows SDK、Git 和
64 位 Python 3.11 或更新版本。在仓库根目录运行：

```powershell
python -m pip install -r requirements-build.txt
python scripts/build_dependencies.py --jobs 2
python scripts/download_models.py small
python scripts/build.py small
python examples/ocr.py --dll dist/small/RapidOcrOnnx_small.dll tests/fixtures/mixed-text.jpg
```

将 `small` 替换为 `medium` 可构建另一版本。同一工作副本中的下载模型和转换产物共用目录，
因此应顺序构建两个版本；已编译的依赖可以复用。
配置、验证和发布打包说明见[构建指南](docs/build.zh-CN.md)。

MNN、MNNConvert、ONNX Runtime 和 OpenCV 均从固定源码提交构建。
模型权重仍使用固定版本的官方预训练模型，本项目不进行模型训练。
构建产物为 DLL 和导入库，不包含桌面应用或模型量化功能。

## 仓库目录

```text
include/                 公共 C API 和内部 C++ 头文件
src/                     OCR、表格识别和 C API 实现
scripts/                 依赖构建、模型下载和 DLL 构建
cmake/                   三方依赖补丁
third_party/img2table/   DLL 使用的有框表格检测源码
tests/                   构建、API、生命周期和识别回归测试
tests/fixtures/          文字和表格测试图片
examples/                可运行的 DLL 调用示例
docs/                    中英文构建指南和开发指南
models/                  下载及转换后的模型，不纳入 Git
build/                   依赖源码、生成头文件和编译目录，不纳入 Git
dist/                    DLL、导入库和发布包，不纳入 Git
```

## 许可证

本项目派生自 [RapidAI/RapidOcrOnnx](https://github.com/RapidAI/RapidOcrOnnx)。
项目许可证见 [LICENSE](LICENSE)，保留的第三方代码和模型归属见
[NOTICE](NOTICE) 与 [LICENSES](LICENSES)。
