"""Regression checks for build failures that must fail CI."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import build
import download_models
import build_dependencies


class BuildTests(unittest.TestCase):
    def test_ort_patch_survives_windows_checkout(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            subprocess.run(["git", "init", "--quiet", directory], check=True)
            git = ["git", "-C", directory, "-c", "core.autocrlf=true"]
            for name in (".gitattributes", build_dependencies.ORT_PATCH.name):
                (root / name).write_bytes((build_dependencies.ORT_PATCH.parent / name).read_bytes())
            subprocess.run([*git, "add", "."], check=True, capture_output=True)
            copied_patch = root / build_dependencies.ORT_PATCH.name
            copied_patch.unlink()
            subprocess.run([*git, "checkout-index", "--all"], check=True)
            self.assertNotIn(b"\r\n", copied_patch.read_bytes())
            subprocess.run([*git, "apply", "--numstat", str(copied_patch)],
                           check=True, stdout=subprocess.DEVNULL)

    def test_changed_converter_does_not_reuse_old_model(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "model.onnx"
            model.write_bytes(b"onnx")
            model.with_suffix(".mnn").write_bytes(b"previous converter output")
            with patch.object(build.subprocess, "run", side_effect=RuntimeError("new converter failed")):
                with self.assertRaises(RuntimeError):
                    build.convert_to_mnn(str(model), "converter")

    def test_incomplete_dependencies_cannot_leave_success_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "install" / "build-manifest.json"
            manifest.parent.mkdir()
            manifest.write_text("old successful build")
            with patch.object(sys, "argv", ["build_dependencies.py", "--work-dir", directory]), \
                 patch.object(build_dependencies, "build", side_effect=RuntimeError("compile failed")):
                with self.assertRaises(RuntimeError):
                    build_dependencies.main()
            self.assertFalse(manifest.exists())

    def test_wrong_source_revision_stops_before_submodules(self):
        with tempfile.TemporaryDirectory() as directory:
            source = {"repository": "https://example.invalid/repo", "revision": "a" * 40}
            with patch.object(build_dependencies, "run") as run, \
                 patch.object(build_dependencies.subprocess, "check_output", return_value="b" * 40):
                with self.assertRaises(RuntimeError):
                    build_dependencies.checkout(source, Path(directory))
            self.assertFalse(any("submodule" in call.args for call in run.call_args_list))

    def test_converter_failure_never_embeds_onnx_or_partial_output(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "model.onnx"
            model.write_bytes(b"onnx")

            def fail(cmd, **kwargs):
                Path(cmd[cmd.index("--MNNModel") + 1]).write_bytes(b"incomplete")
                raise subprocess.CalledProcessError(1, cmd)

            with patch.object(build.subprocess, "run", side_effect=fail):
                with self.assertRaises(subprocess.CalledProcessError):
                    build.convert_to_mnn(str(model), "converter")
            self.assertFalse(model.with_suffix(".mnn").exists())

    def test_converter_must_produce_nonempty_model(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "model.onnx"
            model.write_bytes(b"onnx")
            with patch.object(build.subprocess, "run"):
                with self.assertRaises(RuntimeError):
                    build.convert_to_mnn(str(model), "converter")

    def test_failed_build_returns_nonzero(self):
        with patch.object(sys, "argv", ["build.py", "small"]), \
             patch.object(build.os.path, "exists", return_value=True), \
             patch.object(build.os, "listdir", return_value=[]), \
             patch.object(build, "find_mnn_converter", return_value="converter"), \
             patch.object(build, "build_version", return_value=False):
            self.assertEqual(build.main(), 1)

    def test_missing_models_do_not_delete_existing_headers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            headers = root / "headers"
            headers.mkdir()
            header = headers / "model_det.h"
            header.write_text("keep")
            with self.assertRaises(FileNotFoundError):
                build.generate_embedded_models("small", root / "missing", headers)
            self.assertEqual(header.read_text(), "keep")

    def test_failed_download_keeps_previous_model(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "model.onnx"
            model.write_bytes(b"previous model")
            with patch.object(download_models, "urlretrieve", side_effect=OSError("offline")), \
                 patch.object(download_models.time, "sleep"):
                with self.assertRaises(OSError):
                    download_models.download("https://example.invalid/model", model)
            self.assertEqual(model.read_bytes(), b"previous model")
            self.assertFalse(model.with_suffix(".onnx.part").exists())


if __name__ == "__main__":
    unittest.main()
