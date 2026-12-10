# 开发指南

[English](development.md) · 简体中文

DLL 使用说明见 [README](../README.zh-CN.md)，Windows 工具链和模型构建说明见
[构建指南](build.zh-CN.md)。以下命令均在仓库根目录运行。

## 格式与 lint

```powershell
python -m pip install pre-commit==4.5.1
python -m pre_commit run --all-files
```

工具版本固定在 [`.pre-commit-config.yaml`](../.pre-commit-config.yaml) 中。
检查涵盖 Ruff 的 Python lint 和格式化、clang-format 的 C/C++ 格式化、CMake 格式化、
YAML 和 JSON 语法、actionlint 的 GitHub Actions 检查，以及 Markdown、合并冲突标记和空白字符。
CI 会先运行这些检查，再开始编译依赖。

格式化钩子会修改文件。检查修改内容后重新运行命令，直至通过。
CI 使用同一命令；只要钩子修改了文件或报告错误，检查就会失败。
若需在本地提交前自动执行，可运行 `python -m pre_commit install`。

文件采用 UTF-8、LF 换行及 [`.editorconfig`](../.editorconfig) 规定的缩进。
文档默认使用英文；修改文档描述的行为时，应同步更新对应中文文档，并保留每篇文档顶部的语言链接。

自动检查排除 `third_party/`、Clipper（`src/clipper.cpp` 和 `include/clipper.hpp`）、
`LICENSES/` 下的第三方许可文本，以及 `cmake/` 下的补丁。
这些文件应保留上游格式和归属声明。生成模型和编译产物不纳入 Git，也不参与格式化。

## 代码与错误处理

每项修改应解决明确的行为或维护问题。优先使用现有函数和标准库，
不要为没有实际调用方的需求增加配置或抽象层。

C++ 资源使用 RAII 管理，Python 资源使用 `with` 或 `try/finally`。
报告构建成功前应检查子进程退出状态和必需产物。保留公共边界上的输入校验。
C++ 异常不能越过 C API；识别失败必须清空对应结果，同时保留无关的 OCR 或表格状态。
修改公共接口时，应保持函数签名和内存所有权规则兼容。

测试应验证明确契约或可复现的失败。修复缺陷时增加能在原实现上失败的回归用例。
避免仅复述配置值的断言，不将一次性迁移实验保留在测试套件中。
修改识别行为或依赖时，需要同时验证 small 和 medium。

## 测试

DLL 和模型按[构建指南](build.zh-CN.md)准备。构建脚本和示例的 Python 单元测试在
Windows 上运行，不需要已编译的 DLL：

```powershell
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -p 'test_*.py'
```

| 测试 | 验证内容 |
| --- | --- |
| `test_build.py` | 构建失败、源码恢复、版本隔离，以及模型转换和下载失败 |
| `test_example.py` | Python 标准输出采用 Windows 旧编码时仍能输出 UTF-8 |
| `smoke_dll.py` | 按名导出、导入库文件名、内嵌推理和结果缓冲区所有权 |
| `api_consumer.c` | 公共 C 头文件、导入库链接和句柄初始化、销毁 |
| `dll_lifetime.py` | 反复初始化、销毁时不出现持续的私有内存增长 |
| `crnn_decode.cpp` | CTC 解码、末尾空格类别及文件与内嵌字典一致性 |
| `table_lifetime.cpp` | 模型重载、输入缓冲区生命周期和加载失败回滚 |
| `ocr_regression.py` | 文件与内嵌模式一致性、默认参数、非法输入、状态隔离和恢复 |
| `snapshot_dll.py` | 记录识别输出，供不同构建之间比较 |

已构建 small 后，可运行：

```powershell
python tests/smoke_dll.py dist/small/RapidOcrOnnx_small.dll dist/small/RapidOcrOnnx_small.lib
python tests/dll_lifetime.py dist/small/RapidOcrOnnx_small.dll
python tests/ocr_regression.py dist/small/RapidOcrOnnx_small.dll small
cmake --build build/windows-x64-small --config Release --target api_consumer crnn_decode table_lifetime --parallel 2
& build/windows-x64-small/Release/api_consumer.exe
& build/windows-x64-small/Release/crnn_decode.exe models/PP-OCRv6_small_rec_onnx/PP-OCRv6_small_rec_onnx.mnn models/ppocr_keys_v6.txt
& build/windows-x64-small/Release/table_lifetime.exe models/SLANet_plus_onnx/SLANet_plus.onnx models/slanet_keys.txt
```

验证 medium 时使用相应的 `medium` 路径。原生测试应从仅含 ASCII 字符路径下的工作副本运行，
因为其模型和字典加载器没有使用统一的路径编码。CI 会将这些测试的输入复制到临时目录。
DLL 图片路径测试另行覆盖 Unicode 路径。

CI 会上传快照，但不会自动与旧基线比较。排查输出变化时，使用
`python tests/snapshot_dll.py <DLL> <JSON>`，在独立进程中分别运行每个 DLL 后比较结果。
