"""Regression checks for build failures that must fail CI."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build
import download_models
import build_dependencies


class BuildTests(unittest.TestCase):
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

    def test_checkout_rejects_unexpected_revision(self):
        with tempfile.TemporaryDirectory() as directory:
            source = {"repository": "https://example.invalid/repo", "revision": "a" * 40}
            with patch.object(build_dependencies, "run"), \
                 patch.object(build_dependencies.subprocess, "check_output", return_value="b" * 40):
                with self.assertRaises(RuntimeError):
                    build_dependencies.checkout(source, Path(directory))

    def test_checkout_restores_pinned_source_before_reapplying_patches(self):
        with tempfile.TemporaryDirectory() as directory:
            origin = Path(directory) / "origin"
            origin.mkdir()
            subprocess.run(["git", "init", "-q", str(origin)], check=True)
            original = origin / "source.txt"
            original.write_text("upstream")
            subprocess.run(["git", "-C", str(origin), "add", "source.txt"], check=True)
            subprocess.run(["git", "-C", str(origin), "-c", "user.name=Test", "-c",
                            "user.email=test@example.invalid", "commit", "-qm", "upstream"], check=True)
            revision = subprocess.check_output(["git", "-C", str(origin), "rev-parse", "HEAD"], text=True).strip()
            source = {"repository": str(origin), "revision": revision}
            cache = Path(directory) / "cache"
            build_dependencies.checkout(source, cache)
            (cache / "source.txt").write_text("previous patch")
            build_dependencies.checkout(source, cache)
            self.assertEqual((cache / "source.txt").read_text(), "upstream")

    def test_building_another_variant_preserves_generated_models(self):
        def generate(version, models, output):
            Path(output).mkdir(parents=True, exist_ok=True)
            (Path(output) / "model_rec.h").write_text(version)

        with tempfile.TemporaryDirectory() as directory, \
             patch.object(build, "generate_embedded_models", side_effect=generate) as generation, \
             patch.object(build.subprocess, "run") as configure:
            configure.return_value.returncode = 1
            build.build_version("small", directory, "models")
            small_header = Path(generation.call_args.args[2]) / "model_rec.h"
            build.build_version("medium", directory, "models")
            self.assertEqual(small_header.read_text(), "small")

    def test_converter_failure_never_embeds_onnx_or_partial_output(self):
        for previous in (None, b"previous model"):
            with self.subTest(previous=previous), tempfile.TemporaryDirectory() as directory:
                model = Path(directory) / "model.onnx"
                model.write_bytes(b"onnx")
                output = model.with_suffix(".mnn")
                if previous is not None:
                    output.write_bytes(previous)

                def fail(cmd, **kwargs):
                    Path(cmd[cmd.index("--MNNModel") + 1]).write_bytes(b"incomplete")
                    raise subprocess.CalledProcessError(1, cmd)

                with patch.object(build.subprocess, "run", side_effect=fail):
                    with self.assertRaises(subprocess.CalledProcessError):
                        build.convert_to_mnn(str(model), "converter")
                self.assertEqual(output.read_bytes() if output.exists() else None, previous)

    def test_converter_must_produce_nonempty_model(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "model.onnx"
            model.write_bytes(b"onnx")
            with patch.object(build.subprocess, "run"):
                with self.assertRaises(RuntimeError):
                    build.convert_to_mnn(str(model), "converter")

    def test_failed_build_returns_nonzero(self):
        for arguments, variant in (([], "small"), (["small"], "small"), (["medium"], "medium")):
            with self.subTest(arguments=arguments), \
                 patch.object(sys, "argv", ["build.py", *arguments]), \
                 patch.object(build.os.path, "exists", return_value=True), \
                 patch.object(build, "find_mnn_converter", return_value="converter"), \
                 patch.object(build, "build_version", return_value=False) as compile_model:
                self.assertEqual(build.main(), 1)
                compile_model.assert_called_once()
                self.assertEqual(compile_model.call_args.args[0], variant)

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
