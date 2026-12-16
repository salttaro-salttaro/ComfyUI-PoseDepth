"""Use ComfyUI's Python environment. No network, photos or weights are required."""

import importlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
from PIL import Image
import torch

PLUGIN = Path(__file__).resolve().parents[1]
# Also support a checkout beside ComfyUI, outside custom_nodes.
sys.path[:0] = [
    str(PLUGIN.parent),
    str(PLUGIN.parents[1]),
    str(PLUGIN.parent / "ComfyUI"),
]
sys.argv = sys.argv[:1]
plugin = importlib.import_module(PLUGIN.name)
projects = plugin.projects


class EditorTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        directory = patch.object(projects, "PROJECTS", Path(tmp.name))
        directory.start()
        self.addCleanup(directory.stop)
        settings = patch.dict(projects.SETTINGS, {}, clear=True)
        settings.start()
        self.addCleanup(settings.stop)

    def test_migrate_edit_and_camera(self):
        original = projects.local("demo")
        camera = dict(yaw=18, pitch=4, roll=-37, fov=65, aim=0.88, span=2.4)
        record = projects.pose_edit.edit_sync(original, "base", "举起右手", camera)
        state = (
            "?format=landscape&view=pose&softness=15&yaw=18&pitch=4&roll=-37&span=2.4&aim=0.88&fov=65&rev="
            + record["rev"]
            + "#"
            + record["id"]
        )
        folder, scene, _, snapshot = projects.resolve(state)
        vertices, faces = projects._mesh(folder / "mesh.bin")
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(projects, "PROJECTS", Path(tmp)),
        ):
            restored, after, soft, portable = projects.resolve(snapshot)
            self.assertEqual((after, soft), (scene, 15))
            self.assertEqual(after["roll"], -37)
            self.assertIn("view=pose", portable)
            self.assertFalse((restored / "source.png").exists())
            v, f = projects._mesh(restored / "mesh.bin")
            np.testing.assert_array_equal(v, vertices)
            np.testing.assert_array_equal(f, faces)
            self.assertEqual(projects.resolve(portable)[3], portable)

    def test_depth_preview_matches_node(self):
        for frame in ("landscape", "portrait"):
            with self.subTest(frame=frame):
                project = f"?format={frame}&yaw=-31&pitch=-17&roll=29&softness=32&view=depth#demo"
                folder, scene, soft, snapshot = projects.resolve(project)
                png = plugin.routes.render_png(folder, scene, soft, "depth")
                with Image.open(io.BytesIO(png)) as preview:
                    pixels = np.array(preview.convert("RGB"))
                depth = plugin.PoseDepthEditor.execute(snapshot).args[0]
                np.testing.assert_array_equal(pixels, (depth[0] * 255).byte().numpy())

    def test_roll_framing_and_legacy_links(self):
        camera = plugin.pose_edit.camera_params({"roll": -90}, projects.camera)
        self.assertEqual(camera["roll"], -90)
        self.assertEqual(
            projects.resolve("?roll=0#demo")[3], projects.resolve("demo")[3]
        )
        for angle in (-90, 37, 90, 180):
            with self.subTest(angle=angle):
                folder, scene, _, _ = projects.resolve(f"?roll={angle}#demo")
                xyz, _ = projects._mesh(folder / "mesh.bin")
                project, _ = plugin.engine.pose.from_points.camera(scene)
                uv = project(xyz)
                self.assertTrue(np.all((uv >= 0) & (uv <= 1)))

    def test_pan_state_and_projection(self):
        camera = plugin.pose_edit.camera_params(
            {"pan": -12.35, "panY": 7.6}, projects.camera
        )
        self.assertEqual((camera["pan"], camera["panY"]), (-12.35, 7.6))
        self.assertEqual(
            projects.resolve("?pan=0&panY=0#demo")[3], projects.resolve("demo")[3]
        )
        for bad in ("pan=100.01", "panY=-101", "pan=nan", "panY=inf"):
            with self.assertRaises(ValueError):
                projects.resolve(f"?{bad}#demo")
        for frame in ("portrait", "landscape"):
            for fov in (0, 65):
                with self.subTest(frame=frame, fov=fov):
                    query = f"?format={frame}&fov={fov}&pitch=-12&yaw=47&roll=61"
                    folder, original, _, _ = projects.resolve(query + "#demo")
                    _, moved, _, snapshot = projects.resolve(
                        query + "&pan=-12.35&panY=7.6#demo"
                    )
                    self.assertEqual(projects.resolve(snapshot)[1], moved)
                    xyz, _ = projects._mesh(folder / "mesh.bin")
                    project, _ = plugin.engine.pose.from_points.camera(original)
                    offset, _ = plugin.engine.pose.from_points.camera(moved)
                    uv, z = project(xyz, with_depth=True)
                    shifted, depth = offset(xyz, with_depth=True)
                    np.testing.assert_allclose(shifted, uv + [-0.1235, 0.076])
                    np.testing.assert_array_equal(depth, z)

    def test_pan_translates_all_guides(self):
        query = "?format=portrait&fov=65&pitch=18&yaw=34&roll=-29&span=3.4&aim=0.91"
        before = plugin.PoseDepthEditor.execute(query + "#demo").args
        folder, scene, soft, snapshot = projects.resolve(
            query + "&pan=12.5&panY=-6.25#demo"
        )
        after = plugin.PoseDepthEditor.execute(snapshot).args
        for slot, kind in ((0, "depth"), (1, "guide")):
            with self.subTest(kind=kind):
                # At 1536 x 2048 the requested pan is exactly 192 right, 128 up.
                expected = before[slot].roll((-128, 192), dims=(1, 2))
                self.assertLess(float((expected - after[slot]).abs().mean()), 1e-6)
                png = plugin.routes.render_png(folder, scene, soft, kind)
                with Image.open(io.BytesIO(png)) as preview:
                    pixels = np.array(preview.convert("RGB"))
                np.testing.assert_array_equal(
                    pixels, (after[slot][0] * 255).byte().numpy()
                )
        self.assertTrue(before[2].vertices.equal(after[2].vertices))

    def test_obsolete_view_preserves_framing(self):
        current = "?lang=zh&format=landscape&pan=13.5&roll=-23#demo"
        legacy = current.replace("?", "?view=light&light=-68&elevation=23&")
        expected = projects.resolve(current)[3]
        depth, pose, _, snapshot, description = plugin.PoseDepthEditor.execute(
            legacy
        ).args
        self.assertEqual(tuple(depth.shape), (1, 1562, 2048, 3))
        self.assertEqual(pose.shape, depth.shape)
        self.assertEqual(snapshot, expected)
        self.assertIn("逆时针旋转23°", description)

    def test_estimator_device_policy(self):
        from subprocess import CompletedProcess

        success = CompletedProcess([], 0, stderr=b"")
        out_of_memory = CompletedProcess([], 1, stderr=b"CUDA out of memory")
        invalid_model = CompletedProcess(
            [], 1, stderr=b"torch/cuda/warning\nInvalid model"
        )
        with patch.object(
            projects.subprocess, "run", side_effect=[out_of_memory, success]
        ) as run:
            with self.assertLogs(projects.__name__, level="WARNING"):
                projects.run_estimator(["worker"], "cuda")
            self.assertEqual(
                [c.args[0] for c in run.call_args_list],
                [["worker"], ["worker", "--cpu"]],
            )
        for device, mode in (("cpu", "auto"), ("cuda", "cpu")):
            with (
                patch.dict(projects.SETTINGS, estimate_device=mode),
                patch.object(projects.subprocess, "run", return_value=success) as run,
            ):
                projects.run_estimator(["worker"], device)
                self.assertEqual(run.call_args.args[0], ["worker", "--cpu"])
        with patch.object(
            projects.subprocess, "run", return_value=invalid_model
        ) as run:
            with self.assertRaisesRegex(RuntimeError, "Invalid model"):
                projects.run_estimator(["worker"], "cuda")
            self.assertEqual(run.call_count, 1)

    def test_large_tensor(self):
        # A strided test image exercises the 24 MP and long-edge limits.
        rgb = torch.linspace(0, 1, 6400).view(1, 1, -1, 1).expand(1, 4000, 6400, 3)
        _, landscape = projects.from_tensor(rgb)
        self.assertEqual(landscape.size, (2048, 1280))
        rgba = torch.linspace(0, 1, 3200).view(1, -1, 1, 1).expand(1, 3200, 240, 4)
        _, portrait = projects.from_tensor(rgba)
        self.assertEqual(portrait.size, (154, 2048))
        self.assertTrue(all(value > 250 for value in portrait.getpixel((0, 0))))

    def test_manual_prompt_workflow(self):
        with patch("http.client.HTTPConnection.request", side_effect=AssertionError):
            outputs = plugin.PoseDepthEditor.execute("?lang=zh#demo").args
        self.assertEqual(len(outputs), 5)
        self.assertIn("站姿", outputs[4])

    def test_parameters(self):
        self.assertEqual(projects.resolve("?span=2.1#demo")[1]["fov"], 0)
        self.assertEqual(projects.resolve("demo")[1]["fov"], 40)
        for value in (
            "#../foo",
            "?span=nan#demo",
            "?roll=181#demo",
            "?roll=-181#demo",
            "?softness=150#demo",
            "?rig=x#demo",
            "?v=2#demo",
            "?rev=..#demo",
        ):
            with self.subTest(value=value), self.assertRaises(ValueError):
                projects.resolve(value)
        self.assertFalse("source" in projects.parse(projects.resolve("demo")[3])[1])

    def test_output_schema_matches_example_and_locales(self):
        schema = plugin.PoseDepthEditor.define_schema()
        names = ["depth", "pose", "mesh", "project", "pose_prompt"]
        self.assertEqual([out.display_name for out in schema.outputs], names)
        file = PLUGIN / "example_workflows/PoseDepth.json"
        graph = json.loads(file.read_text(encoding="utf-8"))
        node = next(n for n in graph["nodes"] if n["type"] == schema.node_id)
        self.assertEqual(node["widgets_values"], ["demo"])
        self.assertEqual([out["name"] for out in node["outputs"]], names)
        self.assertEqual([link[2] for link in graph["links"]], [0, 1])
        for lang in ("en", "zh"):
            file = PLUGIN / "locales" / lang / "nodeDefs.json"
            defs = json.loads(file.read_text(encoding="utf-8"))
            self.assertEqual(
                set(defs[schema.node_id]["outputs"]), {"0", "1", "2", "3", "4"}
            )


if __name__ == "__main__":
    unittest.main()
