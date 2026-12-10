# Building and releasing the DLLs

English · [简体中文](build.zh-CN.md)

The supported build is Windows x64, CPU, FP32, Release configuration, with the
static C runtime (`/MT`). Install Visual Studio 2022 with v143 C++ tools and the
Windows SDK, Git, and 64-bit Python 3.11 or later. Build-tool versions are pinned
in `requirements-build.txt` (CMake 3.31.10 and PyYAML 6.0.3).

## Sources and models

[`scripts/dependencies.json`](https://github.com/cary-rowen/RapidOcrEmbed/blob/main/scripts/dependencies.json)
pins full source commit hashes for MNN 3.6.2, ONNX Runtime 1.26.0 and OpenCV 4.6.0.
MNNConvert comes from the same commit as MNN. ONNX Runtime's required libraries
and code generators, including Protobuf and FlatBuffers, are also built from
source. OpenCV includes `core`, `imgproc`, `imgcodecs` and the required image
codecs; IPP, FFmpeg and GPU backends are disabled.

The source build covers the libraries linked into the DLL and the model
converter. It uses installed Windows tools, the SDK, Python and CMake; it does
not rebuild the operating system or compiler toolchain.

MNN's private FlatBuffers symbols use a separate namespace, so the DLL does not
need `/FORCE:MULTIPLE`.
[`cmake/onnxruntime-install.patch`](https://github.com/cary-rowen/RapidOcrEmbed/blob/main/cmake/onnxruntime-install.patch)
corrects installation of the ONNX Runtime static package and its dependencies;
it does not change inference code.
[`cmake/mnn-logging.patch`](https://github.com/cary-rowen/RapidOcrEmbed/blob/main/cmake/mnn-logging.patch)
restricts the CPU capability banner to verbose builds and sends MNN diagnostics
to standard error. Successful DLL calls do not print recognition data or debug logs.

[`scripts/download_models.py`](https://github.com/cary-rowen/RapidOcrEmbed/blob/main/scripts/download_models.py)
downloads official pretrained ONNX weights and dictionary configurations from
pinned Hugging Face revisions. Models are not trained or quantized by this
project. `scripts/build.py` converts the OCR models with MNNConvert and retains
the table model in ONNX format. It embeds the FP32 weights and dictionaries in
the DLL; release users need no external model files.

## Local build

Run these commands from a checkout of the
[repository](https://github.com/cary-rowen/RapidOcrEmbed), not from an extracted
release package:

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

Replace `small` with `medium` in the download, build and validation commands to
build the other variant. Use sequential builds in one checkout: generated C++
headers are separate, but `models/` contains shared downloads, conversion outputs
and dictionaries. CI uses a separate checkout for each variant.

Dependencies are installed under `build/source-deps/install`. To use another
location, pass `--work-dir` to `build_dependencies.py` and set `OCR_DEPS_DIR` to
that directory's `install` subdirectory before running `build.py`.

The dependency work directory is managed by the build script. Each run restores
the pinned source commits and applies the current patches, discarding tracked
source edits in that directory. CMake is configured with `--fresh` to discard
cached settings and package locations while retaining build outputs. Model
conversion runs again on each DLL build. A failed dependency build does not
leave a success manifest.

The DLL build directories are `build/windows-x64-small` and
`build/windows-x64-medium`; generated model headers are under each directory's
`generated/models/`. Outputs are `dist/<variant>/RapidOcrOnnx_<variant>.dll` and
`.lib`. Large model headers require substantial compiler memory. The medium DLL
build uses one compilation job. `third_party/img2table` is compiled directly
into the DLL by the root CMake project.

## CI and release packages

The [workflow](https://github.com/cary-rowen/RapidOcrEmbed/actions/workflows/dll.yml)
first runs formatting and lint checks, then builds the dependencies on Windows.
Independent small and medium jobs reuse that dependency artifact. Each job
checks the public exports, import library, C consumer, Python example, actual
OCR and table inference, CTC decoding, resource lifetimes and recovery after
failed calls. An import check rejects separate MNN, ONNX Runtime, OpenCV or
dynamic Visual C++ runtime dependencies. Windows system DLLs remain required.

Validated ZIP artifacts contain:

- The DLL, import library, `OcrLiteCApi.h` and `ocr.py`.
- English and Chinese build guides, the project license and attribution notices.
- `SHA256SUMS.txt`, containing the DLL's SHA-256 checksum.
- `build-manifest.json`, recording dependency source commits, CMake version,
  configure commands and dependency patch checksums.
- The applied patches, dependency license texts and ONNX Runtime's third-party
  notices. `LICENSES/onnxruntime-dependencies.txt` records its dependency sources.

Pushing a `v*` tag creates a GitHub Release only after both variants pass.
Manual workflow runs produce artifacts without publishing a release. An existing
release is not overwritten. To use an extracted package, run:

```powershell
python ocr.py --dll RapidOcrOnnx_small.dll image.jpg
```

Use `RapidOcrOnnx_medium.dll` for the medium package. The example requires
64-bit Python and no additional Python packages.

## Comparing recognition results

```powershell
python tests/snapshot_dll.py path/to/library.dll build/snapshot.json
```

Run each DLL in a separate process and compare the JSON outputs. Snapshots omit
timing fields. CI uploads snapshots for both variants but does not automatically
compare them against a previous build. Changes to compilers or inference
libraries can affect the final digits of floating-point scores. The fixtures
provide regression coverage, not a comprehensive accuracy benchmark.
