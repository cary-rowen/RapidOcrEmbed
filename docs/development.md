# Development

English · [简体中文](development.zh-CN.md)

See the [README](../README.md) for DLL usage and the [build guide](build.md) for
the Windows toolchain and model build. Run the following commands from the
repository root.

## Formatting and lint

```powershell
python -m pip install pre-commit==4.5.1
python -m pre_commit run --all-files
```

The hook versions are pinned in [`.pre-commit-config.yaml`](../.pre-commit-config.yaml).
The checks cover Python lint and formatting with Ruff, C/C++ formatting with
clang-format, CMake formatting, YAML and JSON syntax, GitHub Actions with
actionlint, Markdown, merge markers and whitespace. They run before the CI
dependency build.

Formatting hooks modify files. Review those changes and rerun the command until
it passes. CI runs the same command and fails if a hook changes a file or reports
an error. To run the hooks automatically before local commits, use
`python -m pre_commit install`.

Use UTF-8, LF line endings and the indentation defined in
[`.editorconfig`](../.editorconfig). English is the default documentation
language. Update the matching Chinese document when changing documented
behavior, and retain the language links at the top of each document.

Automatic checks exclude vendored `third_party/`, Clipper (`src/clipper.cpp` and
`include/clipper.hpp`), third-party license texts in `LICENSES/`, and patches in
`cmake/`. Preserve their upstream formatting and attribution. Generated models
and build outputs are ignored by Git and are not formatted.

## Code and error handling

Keep changes focused on an observable behavior or a maintenance problem. Prefer
existing helpers and standard-library facilities; do not add configuration or
abstractions without a caller that needs them.

Use RAII for C++ resources and `with` or `try/finally` for Python resources.
Check subprocess exit status and required outputs before reporting a successful
build. Keep validation at public boundaries. C++ exceptions must not escape the
C API; failed detection calls must clear the relevant results without clearing
unrelated OCR or table state. Preserve function signatures and ownership rules
when changing the public API.

Tests should exercise a contract or a reproducible failure. Add a regression
case that fails for the original defect. Avoid assertions that merely restate
configuration, and keep one-off migration experiments out of the test suite.
Changes to recognition or dependencies need both small and medium validation.

## Tests

Build the DLL and models first using the [build guide](build.md). The Python unit
tests for build scripts and the example run on Windows without a compiled DLL:

```powershell
python -m pip install -r requirements-build.txt
python -m unittest discover -s tests -p 'test_*.py'
```

| Test | Contract |
| --- | --- |
| `test_build.py` | Failed builds, source restoration, variant isolation and model conversion/download failures |
| `test_example.py` | UTF-8 output when Python stdout uses a legacy Windows encoding |
| `smoke_dll.py` | Named exports, import-library filename, embedded inference and result-buffer ownership |
| `api_consumer.c` | Public C header, import-library linkage and handle initialization/destruction |
| `dll_lifetime.py` | Repeated initialization/destruction without sustained private-memory growth |
| `crnn_decode.cpp` | CTC decoding, final space class and file/embedded dictionary consistency |
| `table_lifetime.cpp` | Model reload, input-buffer lifetime and rollback after failed loads |
| `ocr_regression.py` | File/embedded parity, defaults, invalid inputs, state isolation and recovery |
| `snapshot_dll.py` | Recognition output capture for comparison between builds |

Run the DLL checks for a built small variant:

```powershell
python tests/smoke_dll.py dist/small/RapidOcrOnnx_small.dll dist/small/RapidOcrOnnx_small.lib
python tests/dll_lifetime.py dist/small/RapidOcrOnnx_small.dll
python tests/ocr_regression.py dist/small/RapidOcrOnnx_small.dll small
cmake --build build/windows-x64-small --config Release --target api_consumer crnn_decode table_lifetime --parallel 2
& build/windows-x64-small/Release/api_consumer.exe
& build/windows-x64-small/Release/crnn_decode.exe models/PP-OCRv6_small_rec_onnx/PP-OCRv6_small_rec_onnx.mnn models/ppocr_keys_v6.txt
& build/windows-x64-small/Release/table_lifetime.exe models/SLANet_plus_onnx/SLANet_plus.onnx models/slanet_keys.txt
```

Use the corresponding `medium` paths for that variant. Use an ASCII-only checkout
path for the native tests: their model and dictionary loaders do not use a
uniform path encoding. CI copies their inputs to a temporary directory. DLL
image-path tests separately exercise Unicode paths.

Snapshots are uploaded by CI but are not automatically compared with an older
baseline. When investigating output changes, run each DLL in a separate process
with `python tests/snapshot_dll.py <DLL> <JSON>` and compare the results.
