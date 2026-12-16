"""Offline CLI checks using temporary paths and simulated Torch devices."""

from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import check_setup


class SetupTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name) / "ComfyUI"
        for relative, names in {**check_setup.CORE, **check_setup.PHOTO}.items():
            path = self.root / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("\n".join(names), encoding="utf-8")

    def check(self, *flags):
        fake = SimpleNamespace(__version__="test", backends=SimpleNamespace())
        buf = io.StringIO()
        with (
            patch.object(check_setup.importlib, "import_module", return_value=fake),
            redirect_stdout(buf),
        ):
            code = check_setup.main(["--comfy-root", str(self.root), *flags])
        return code, buf.getvalue()

    def test_layout_and_optional_weights(self):
        for base in (self.root / "custom_nodes", self.root.parent):
            self.assertEqual(check_setup.find_comfy(base / "PoseDepth"), self.root)
        before = set(self.root.rglob("*"))
        self.assertEqual(self.check()[0], 0)
        self.assertEqual(self.check("--require-estimator")[0], 1)
        self.assertIn("模型文件缺失", self.check("--lang", "zh")[1])
        self.assertEqual(set(self.root.rglob("*")), before)
        (self.root / "comfy_api/latest/_io.py").unlink()
        self.assertEqual(self.check()[0], 1)

    def test_overrides_and_checksum(self):
        user, models = self.root / "profile", self.root / "weights"
        settings = user / "__pose_depth/settings.json"
        settings.parent.mkdir(parents=True)
        settings.write_text(
            '{"estimate_device":"cpu","sam_model":"custom.safetensors"}'
        )
        weight = models / "detection/custom.safetensors"
        weight.parent.mkdir(parents=True)
        weight.write_bytes(b"x" * 256)
        flags = ["--user-directory", str(user), "--models-directory", str(models)]
        code, output = self.check(*flags, "--require-estimator")
        self.assertEqual(code, 0)
        self.assertIn("estimate_device = cpu", output)
        self.assertEqual(self.check(*flags, "--verify-model")[0], 1)
        settings.write_text("[]")
        self.assertEqual(self.check(*flags)[0], 1)

    def test_devices(self):
        gpu = SimpleNamespace(is_available=lambda: True)
        torch = SimpleNamespace(backends=SimpleNamespace(), version=SimpleNamespace())
        self.assertEqual(check_setup.devices(torch), ["CPU"])
        torch.cuda = torch.xpu = torch.backends.mps = gpu
        self.assertEqual(check_setup.devices(torch), ["CUDA", "XPU", "MPS", "CPU"])
        torch.version.hip = "6.0"
        self.assertEqual(check_setup.devices(torch)[0], "ROCm")


if __name__ == "__main__":
    unittest.main()
