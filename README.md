# RapidOcrEmbed

English · [简体中文](README.zh-CN.md)

Windows x64 OCR DLLs with embedded PP-OCRv6 text models and a SLANet Plus table
model. The small and medium variants use the same C API. Both run on the CPU with
FP32 model weights and a statically linked C runtime. No separate MNN, ONNX
Runtime, OpenCV or model installation is required.

[Releases](https://github.com/cary-rowen/RapidOcrEmbed/releases) ·
[CI](https://github.com/cary-rowen/RapidOcrEmbed/actions/workflows/dll.yml) ·
[Build guide](docs/build.md) · [Development guide](docs/development.md)

## Quick start

Download and extract a release package. Each package includes a DLL, its C/C++
import library, the public header, a Python example and license notices.

Run the example with **64-bit Python 3.11 or later**. It needs no third-party
Python packages:

```powershell
python ocr.py --dll RapidOcrOnnx_small.dll image.jpg
```

Use `RapidOcrOnnx_medium.dll` for the medium package. The repository copy of the
example is [`examples/ocr.py`](examples/ocr.py). It loads image bytes, initializes
the embedded models, recognizes text with default parameters, decodes UTF-8
output and destroys the handle in `finally`.

## API usage

The public interface is defined in [`include/OcrLiteCApi.h`](include/OcrLiteCApi.h).
C and C++ callers can include it directly and link the matching import library.
No embedded-model macro is needed; `__CLIB__` is reserved for building the DLL.
Import functions by name. Export ordinals are not a stable interface.

| Functions | Purpose |
| --- | --- |
| `OcrInitEmbedded` / `OcrDestroy` | Create and destroy a model handle |
| `OcrDetectMem` / `OcrGetResult` | Recognize encoded image bytes and retrieve text |
| `OcrDetectMemEx` / `OcrGetBlock*` | Retrieve text blocks, positions and confidence scores |
| `OcrInitTableEmbedded` / `OcrDetectTableMem` | Initialize and run table recognition |
| `OcrSetTableMode` | Select SLANet (0) or bordered-table detection with img2table (1) |
| `OcrGetTableResult` | Retrieve table HTML |
| `OcrFreeResult` | Free memory allocated by either `*ResultMem` function |

Reuse a handle for successive images. Serialize all operations on the same
handle, including result access and destruction. Check initialization and
detection return values before reading results.

Pass a positive `nThreads` when initializing a handle to set the CPU inference
thread count for both OCR and SLANet. This controls each inference engine, not
the total number of threads in the host process.

Text results are UTF-8. For caller-owned buffers, query the required byte count
with a null buffer and zero capacity, then allocate one extra byte for the NUL
terminator. Do not pass these buffers to `OcrFreeResult`. Every non-null pointer
returned by `OcrGetResultMem` or `OcrGetTableResultMem` must instead be released
with `OcrFreeResult`, including an allocation whose reported text length is zero.
These allocations can outlive the OCR handle, but must be freed before unloading
the DLL.

### Layout strategies

Call `OcrSetLayoutStrategy` before recognition to select reading order and line
separators. The selection is consumed by the next completed OCR pass, including
OCR within table detection; set it again for each image that needs it. An empty
selection keeps the default OCR order. An unknown nonempty key uses `multi_para`.

| Key | Layout |
| --- | --- |
| `multi_para` | Multiple columns, grouped into paragraphs |
| `multi_line` | Multiple columns, separate lines |
| `multi_none` | Multiple columns, joined text |
| `single_para` | One column, grouped into paragraphs |
| `single_line` | One column, separate lines |
| `single_none` | One column, joined text |
| `single_code` | One column, preserving code indentation |
| `single_vertical` | Vertical text, columns ordered right to left |

`OcrGetLayoutStrategyCount` and `OcrGetLayoutStrategyInfo` enumerate the keys and
their Chinese labels and descriptions. Metadata buffers are optional; positive
capacities include the NUL terminator, and short buffers receive truncated text.
Use sufficient space for complete UTF-8 strings.

## Build from source

Install Visual Studio 2022 with the C++ workload, v143 tools and Windows SDK,
Git, and 64-bit Python 3.11 or later. From the repository root, run:

```powershell
python -m pip install -r requirements-build.txt
python scripts/build_dependencies.py --jobs 2
python scripts/download_models.py small
python scripts/build.py small
python examples/ocr.py --dll dist/small/RapidOcrOnnx_small.dll tests/fixtures/mixed-text.jpg
```

Replace `small` with `medium` to build the other variant. Build them sequentially
in one checkout because downloaded and converted model files are shared. The
compiled dependencies can be reused. See the [build guide](docs/build.md) for
configuration, validation and release packaging.

MNN, MNNConvert, ONNX Runtime and OpenCV are built from pinned source commits.
Model weights are pinned official pretrained downloads; this project does not
train models. The build produces DLLs and import libraries, without a desktop
application or model quantization.

## Repository layout

```text
include/                 Public C API and internal C++ headers
src/                     OCR, table recognition and C API implementation
scripts/                 Dependency builds, model downloads and DLL builds
cmake/                   Dependency patches
third_party/img2table/   Bordered-table detection sources used by the DLL
tests/                   Build, API, lifecycle and recognition regression tests
tests/fixtures/          Text and table test images
examples/                Runnable DLL usage example
docs/                    English and Chinese build and development guides
models/                  Downloaded and converted models; ignored by Git
build/                   Dependency sources, generated headers and builds; ignored
dist/                    DLLs, import libraries and packages; ignored
```

## License

This project is derived from
[RapidAI/RapidOcrOnnx](https://github.com/RapidAI/RapidOcrOnnx). See [LICENSE](LICENSE)
for the project license, and [NOTICE](NOTICE) and [LICENSES](LICENSES) for retained
third-party code and model attribution.
