"""Build the Windows x64 static dependencies and MNN converter from pinned sources."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCES = json.loads((ROOT / "dependencies.json").read_text(encoding="utf-8"))
PATCHES = {
    name: ROOT.parent / "cmake" / filename
    for name, filename in (
        ("mnn", "mnn-logging.patch"),
        ("onnxruntime", "onnxruntime-install.patch"),
    )
}


def run(*args):
    subprocess.run([str(arg) for arg in args], check=True)


def checkout(source, destination):
    if not (destination / ".git").exists():
        run("git", "init", destination)
        run("git", "-C", destination, "remote", "add", "origin", source["repository"])
    run("git", "-C", destination, "fetch", "--depth", "1", "origin", source["revision"])
    run("git", "-C", destination, "checkout", "--force", "--detach", "FETCH_HEAD")
    actual = subprocess.check_output(
        ["git", "-C", str(destination), "rev-parse", "HEAD"], text=True
    ).strip()
    if actual != source["revision"]:
        raise RuntimeError(f"Unexpected source revision: {actual}")
    run("git", "-C", destination, "submodule", "update", "--init", "--recursive", "--depth", "1")


def build(name, workspace, options, jobs, source_subdir="", targets=()):
    source = workspace / "src" / name
    binary = workspace / "build" / name
    prefix = workspace / "install" / name
    checkout(SOURCES[name], source)
    patch = PATCHES.get(name)
    if patch:
        run("git", "-C", source, "apply", "--check", patch)
        run("git", "-C", source, "apply", patch)
    configure = [
        "cmake",
        "--fresh",
        "-S",
        source / source_subdir,
        "-B",
        binary,
        "-G",
        "Visual Studio 17 2022",
        "-A",
        "x64",
        "-T",
        "v143,host=x64",
        "-DCMAKE_POLICY_DEFAULT_CMP0091=NEW",
        "-DCMAKE_MSVC_RUNTIME_LIBRARY=MultiThreaded",
        "-DCMAKE_CONFIGURATION_TYPES=Release",
        "-DBUILD_SHARED_LIBS=OFF",
        "-DCMAKE_FIND_USE_PACKAGE_REGISTRY=OFF",
        "-DCMAKE_FIND_USE_SYSTEM_PACKAGE_REGISTRY=OFF",
        f"-DCMAKE_INSTALL_PREFIX={prefix.as_posix()}",
        *options,
    ]
    run(*configure)
    command = ["cmake", "--build", binary, "--config", "Release", "--parallel", jobs]
    if targets:
        command += ["--target", *targets]
    run(*command)
    if name == "mnn":
        # MNN's converter has no install rule; do not install its private protobuf over ORT's.
        shutil.copytree(source / "include", prefix / "include", dirs_exist_ok=True)
        (prefix / "lib").mkdir(parents=True, exist_ok=True)
        (prefix / "bin").mkdir(parents=True, exist_ok=True)
        shutil.copy2(binary / "Release" / "MNN.lib", prefix / "lib")
        shutil.copy2(binary / "Release" / "MNNConvert.exe", prefix / "bin")
    else:
        run("cmake", "--install", binary, "--config", "Release")
    if name == "opencv":
        shutil.copy2(
            source / "3rdparty" / "libwebp" / "COPYING",
            prefix / "etc" / "licenses" / "libwebp-COPYING",
        )
    if name == "onnxruntime":
        # ORT's static package references SafeInt but does not install its headers.
        headers = list((binary / "_deps" / "safeint-src").glob("*.hpp"))
        if not headers:
            raise FileNotFoundError("SafeInt headers are missing from the ONNX Runtime build")
        for header in headers:
            shutil.copy2(header, prefix / "include")
        shutil.copy2(source / "cmake" / "deps.txt", prefix / "dependencies.txt")
        shutil.copy2(source / "ThirdPartyNotices.txt", prefix)
    if patch:
        shutil.copy2(patch, prefix)
    shutil.copy2(source / ("LICENSE.txt" if name == "mnn" else "LICENSE"), prefix / "LICENSE")
    return [str(arg) for arg in configure]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work-dir", type=Path, default=ROOT.parent / "build" / "source-deps")
    parser.add_argument("--jobs", type=int, default=2)
    args = parser.parse_args()
    if os.name != "nt":
        parser.error("This recipe targets Windows x64 with Visual Studio 2022 C++ tools.")
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    workspace = args.work_dir.resolve()
    manifest_path = workspace / "install" / "build-manifest.json"
    manifest_path.unlink(missing_ok=True)
    manifest = {
        "sources": SOURCES,
        "configure": {},
        "patches": {
            patch.name: hashlib.sha256(patch.read_bytes()).hexdigest() for patch in PATCHES.values()
        },
    }
    manifest["configure"]["mnn"] = build(
        "mnn",
        workspace,
        [
            "-DMNN_BUILD_SHARED_LIBS=OFF",
            "-DMNN_WIN_RUNTIME_MT=ON",
            "-DMNN_SEP_BUILD=OFF",
            "-DMNN_BUILD_CONVERTER=ON",
            "-DMNN_BUILD_TOOLS=OFF",
            "-DMNN_BUILD_TEST=OFF",
            "-Dprotobuf_MSVC_STATIC_RUNTIME=ON",
            # These are private symbols, not part of MNN's public API or model format.
            "-DCMAKE_CXX_FLAGS_INIT=/Dflatbuffers=mnn_flatbuffers",
        ],
        args.jobs,
        targets=("MNN", "MNNConvert"),
    )
    manifest["configure"]["opencv"] = build(
        "opencv",
        workspace,
        [
            "-DBUILD_LIST=core,imgproc,imgcodecs",
            "-DBUILD_WITH_STATIC_CRT=ON",
            "-DOPENCV_SKIP_CMAKE_ROOT_CONFIG=ON",
            "-DOPENCV_CONFIG_INSTALL_PATH=lib/cmake/opencv4",
            # OpenCV otherwise exports unbuilt dependencies of modules outside BUILD_LIST.
            "-DWITH_PROTOBUF=OFF",
            "-DWITH_QUIRC=OFF",
            "-DWITH_ADE=OFF",
            "-DWITH_EIGEN=OFF",
            "-DBUILD_TESTS=OFF",
            "-DBUILD_PERF_TESTS=OFF",
            "-DBUILD_EXAMPLES=OFF",
            "-DBUILD_opencv_apps=OFF",
            "-DBUILD_JAVA=OFF",
            "-DBUILD_opencv_python3=OFF",
            "-DWITH_IPP=OFF",
            "-DWITH_ITT=OFF",
            "-DWITH_FFMPEG=OFF",
            "-DWITH_MSMF=OFF",
            "-DWITH_OPENCL=OFF",
            "-DWITH_CUDA=OFF",
            "-DOPENCV_FORCE_3RDPARTY_BUILD=ON",
        ],
        args.jobs,
    )
    manifest["configure"]["onnxruntime"] = build(
        "onnxruntime",
        workspace,
        [
            "-Donnxruntime_BUILD_SHARED_LIB=OFF",
            "-Donnxruntime_BUILD_UNIT_TESTS=OFF",
            "-Donnxruntime_ENABLE_PYTHON=OFF",
            "-Donnxruntime_USE_CUDA=OFF",
            "-Donnxruntime_USE_DML=OFF",
            "-Donnxruntime_USE_TELEMETRY=OFF",
            "-Dprotobuf_MSVC_STATIC_RUNTIME=ON",
            "-Donnxruntime_USE_VCPKG=OFF",
            "-DABSL_MSVC_STATIC_RUNTIME=ON",
            "-DONNX_USE_MSVC_STATIC_RUNTIME=ON",
            "-DGSL_INSTALL=ON",
            "-DFETCHCONTENT_TRY_FIND_PACKAGE_MODE=NEVER",
        ],
        args.jobs,
        source_subdir="cmake",
    )
    manifest["cmake"] = subprocess.check_output(["cmake", "--version"], text=True).strip()
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Source-built dependencies: {manifest_path.parent}", flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
