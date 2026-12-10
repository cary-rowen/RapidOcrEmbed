"""Regression checks for build failures that must fail CI."""

import io
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build
import build_dependencies
import download_models


class BuildTests(unittest.TestCase):
    def test_incomplete_dependencies_cannot_leave_success_manifest(self):
        with tempfile.TemporaryDirectory() as directory:
            manifest = Path(directory) / "install" / "build-manifest.json"
            manifest.parent.mkdir()
            manifest.write_text("old successful build")
            with (
                patch.object(sys, "argv", ["build_dependencies.py", "--work-dir", directory]),
                patch.object(
                    build_dependencies, "build", side_effect=RuntimeError("compile failed")
                ),
            ):
                with self.assertRaises(RuntimeError):
                    build_dependencies.main()
            self.assertFalse(manifest.exists())

    def test_checkout_rejects_unexpected_revision(self):
        with tempfile.TemporaryDirectory() as directory:
            source = {"repository": "https://example.invalid/repo", "revision": "a" * 40}
            with (
                patch.object(build_dependencies, "run"),
                patch.object(build_dependencies.subprocess, "check_output", return_value="b" * 40),
            ):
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
            subprocess.run(
                [
                    "git",
                    "-C",
                    str(origin),
                    "-c",
                    "user.name=Test",
                    "-c",
                    "user.email=test@example.invalid",
                    "commit",
                    "-qm",
                    "upstream",
                ],
                check=True,
            )
            revision = subprocess.check_output(
                ["git", "-C", str(origin), "rev-parse", "HEAD"], text=True
            ).strip()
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

        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(build, "generate_embedded_models", side_effect=generate) as generation,
            patch.object(build.subprocess, "run") as configure,
        ):
            configure.side_effect = subprocess.CalledProcessError(1, "cmake")
            with self.assertRaises(subprocess.CalledProcessError):
                build.build_version("small", directory, "models")
            small_header = Path(generation.call_args.args[2]) / "model_rec.h"
            with self.assertRaises(subprocess.CalledProcessError):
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
        with (
            patch.object(sys, "argv", ["build.py", "small"]),
            patch.object(build, "generate_embedded_models"),
            patch.object(
                build.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "cmake")
            ),
        ):
            self.assertEqual(build.main(), 1)

    def test_header_preserves_binary_bytes_and_dictionary_indices(self):
        binary = bytes(range(256)) * 17 + b"\x00\xff"
        cases = (
            ("rec", binary, binary),
            ("keys", "你\r\nA\r\n \r\n".encode(), "blank\n你\nA\n \n".encode()),
        )
        for key, data, expected in cases:
            with self.subTest(key=key), tempfile.TemporaryDirectory() as directory:
                source = Path(directory) / "input"
                header = Path(directory) / "output.h"
                source.write_bytes(data)
                self.assertEqual(build.model_to_header(source, header, key), len(expected))
                content = header.read_text(encoding="utf-8")
                actual = bytes(int(value, 16) for value in re.findall(r"0x([0-9a-f]{2})", content))
                self.assertEqual(actual, expected)

    def test_missing_build_inputs_do_not_delete_existing_headers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            headers = root / "headers"
            headers.mkdir()
            header = headers / "model_det.h"
            header.write_text("keep")
            with self.assertRaises(FileNotFoundError):
                build.generate_embedded_models("small", root / "missing", headers)
            self.assertEqual(header.read_text(), "keep")
            for relative in (
                *build.MODEL_VERSIONS["small"].values(),
                build.CLS_MODEL,
                build.TABLE_MODEL,
                build.TABLE_CONFIG,
            ):
                source = root / relative
                source.parent.mkdir(parents=True, exist_ok=True)
                source.write_bytes(b"input")
            with patch.object(build, "MNN_CONVERTER", str(root / "missing-converter.exe")):
                with self.assertRaises(FileNotFoundError):
                    build.generate_embedded_models("small", root, headers)
            self.assertEqual(header.read_text(), "keep")

    def test_failed_download_keeps_previous_model(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "model.onnx"
            model.write_bytes(b"previous model")
            with (
                patch.object(download_models, "urlopen", side_effect=OSError("offline")),
                patch.object(download_models.time, "sleep"),
            ):
                with self.assertRaises(OSError):
                    download_models.download("https://example.invalid/model", model)
            self.assertEqual(model.read_bytes(), b"previous model")
            self.assertFalse(model.with_suffix(".onnx.part").exists())

    def test_download_rejects_truncated_response_before_replacing_model(self):
        with tempfile.TemporaryDirectory() as directory:
            model = Path(directory) / "model.onnx"
            model.write_bytes(b"previous model")

            def response(*args, **kwargs):
                stream = io.BytesIO(b"partial")
                stream.headers = {"Content-Length": "100"}
                return stream

            with (
                patch.object(download_models, "urlopen", side_effect=response),
                patch.object(download_models.time, "sleep"),
            ):
                with self.assertRaises(ValueError):
                    download_models.download("https://example.invalid/model", model)
            self.assertEqual(model.read_bytes(), b"previous model")
            self.assertFalse(model.with_suffix(".onnx.part").exists())


if __name__ == "__main__":
    unittest.main()
