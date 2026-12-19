"""Use ComfyUI's Python environment. No network, photos or weights are required."""

import asyncio
import base64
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
motion = importlib.import_module(PLUGIN.name + ".engine.pose.motion")


def brush_pair(a, b):
    return base64.urlsafe_b64encode(((a << 12) | b).to_bytes(3, "big")).decode()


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

    def test_joint_drag_preview_save_and_restore(self):
        demo = projects.local("demo")
        edit = plugin.pose_edit
        request = dict(joint="right_wrist", dx=-0.08, dy=-0.16, commit=False)

        def drag(**changes):
            return asyncio.run(
                edit.joint_edit(demo, request | changes, projects.camera)
            )

        preview = drag()
        nv, ni = map(int, np.frombuffer(preview, dtype="<u4", count=2))
        marks = json.loads(preview[8 + 12 * nv + 4 * ni :])
        self.assertLess(len(preview), (demo / "mesh.bin").stat().st_size)
        self.assertEqual(list(projects.PROJECTS.iterdir()), [demo])
        self.assertFalse((demo / "edits").exists())
        rec = drag(commit=True)
        self.assertEqual(rec["summary"], "拖动右手腕")
        title = plugin.routes.localized_record(rec)["summary_en"]
        self.assertEqual(title, "Drag right wrist")
        self.assertFalse((demo / "edits").exists())
        folder, _, _, snapshot = projects.resolve(f"?rev={rec['rev']}#{rec['id']}")
        self.assertEqual(json.loads((folder / "joints.json").read_text()), marks)
        self.assertNotEqual(marks["right_wrist"], projects.demo()["right_wrist"])
        # A following text edit remains on the same branch.
        project = projects.local(rec["id"])
        next_edit = edit.edit_sync(project, rec["rev"], "左手叉腰", rec["camera"])
        entries = edit.history(project, next_edit["rev"])
        self.assertEqual([e["rev"] for e in entries], [rec["rev"], next_edit["rev"]])
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(projects, "PROJECTS", Path(tmp)),
        ):
            restored = projects.resolve(snapshot)[0]
            self.assertEqual(json.loads((restored / "joints.json").read_text()), marks)
            self.assertEqual(
                (restored / "mesh.bin").read_bytes(), (folder / "mesh.bin").read_bytes()
            )

    def test_joint_drag_validation(self):
        demo = projects.local("demo")
        request = dict(joint="neck", dx=0.05, dy=0)
        for invalid in (
            {},
            {"joint": "left_eye"},
            {"joint": []},
            {"dx": True},
            {"dy": -9},
            {"dx": float("nan")},
            {"depth": 1},
            {"commit": "false"},
            {"rev": "../"},
            {"pitch": 91},
            {"extra": "data"},
        ):
            msg = request | ({"commit": False} if invalid else {}) | invalid
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                asyncio.run(plugin.pose_edit.joint_edit(demo, msg, projects.camera))
        self.assertFalse((demo / "edits").exists())

    def test_joint_drag_projection(self):
        points = projects.demo()
        wrist = np.array(points["right_wrist"])
        for pitch, fov in [(-90, 65), (-60, 0), (0, 40), (35, 65), (90, 0)]:
            with self.subTest(pitch=pitch, fov=fov):
                scene = projects.camera(
                    dict(roll=-19, yaw=47, pitch=pitch, fov=fov, pan=-12.5, panY=7.6)
                )
                scene["format"] = "landscape"
                project, eye = plugin.engine.pose.from_points.camera(scene)
                # Move partway towards the shoulder, keeping the wrist at its depth.
                shift = (points["right_shoulder"] - wrist) * 0.23
                target = wrist + shift - eye * (shift @ eye)
                delta = (project(target) - project(wrist)) * [2048 / 1562, 1]
                moved, _ = motion.drag_joint(points, scene, "right_wrist", *delta)
                np.testing.assert_allclose(moved["right_wrist"], target, atol=1e-10)
        scene = projects.camera(dict(fov=0))
        for dy in (-0.01, 0.01):
            moved, _ = motion.drag_joint(points, scene, "right_wrist", 0, dy, True)
            np.testing.assert_allclose(
                moved["right_wrist"] - wrist, [0, dy * scene["span"], 0], atol=1e-10
            )

    def test_joint_drag_preserves_bone_lengths(self):
        points = projects.demo()
        scene = projects.camera({})

        def lengths(p):
            def dist(a, b):
                return np.linalg.norm(np.subtract(p[a], p[b]), axis=-1)

            yield dist("neck", "nose")
            yield dist("left_shoulder", "right_shoulder")
            yield dist("left_hip", "right_hip")
            for side in ("left_", "right_"):
                for chain in (
                    ("shoulder", "elbow", "wrist"),
                    ("hip", "knee", "ankle", "toe"),
                ):
                    for a, b in zip(chain, chain[1:]):
                        yield dist(side + a, side + b)
                yield from dist(side + "hand", side + "wrist")

        original = list(lengths(points))
        for name in plugin.pose_edit.JOINTS:
            with self.subTest(joint=name):
                moved, _ = motion.drag_joint(points, scene, name, 0.06, -0.05)
                self.assertFalse(np.allclose(points[name], moved[name]))
                np.testing.assert_allclose(list(lengths(moved)), original, atol=1e-10)
        self.assertEqual(points, projects.demo())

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

    def _brush_result(self, frame, mask):
        query = f"?format={frame}&softness=25&lang=zh&yaw=8&roll=3"
        folder, scene, soft, snapshot = projects.resolve(
            query + "&mask=" + mask + "#demo"
        )
        self.assertEqual(projects.resolve(snapshot)[3], snapshot)
        self.assertEqual(projects.parse(snapshot)[1]["mask"], mask)
        before = plugin.PoseDepthEditor.execute(query + "#demo").args
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch.object(projects, "PROJECTS", Path(tmp)),
        ):
            after = plugin.PoseDepthEditor.execute(snapshot).args
        self.assertTrue(before[1].equal(after[1]))
        self.assertTrue(before[2].vertices.equal(after[2].vertices))
        self.assertEqual(before[4], after[4])
        original = (before[0][0] * 255).byte().numpy()
        result = (after[0][0] * 255).byte().numpy()
        for kind in ("mask", "depth"):
            png = plugin.routes.render_png(folder, scene, soft, kind)
            with Image.open(io.BytesIO(png)) as preview:
                if kind == "mask":
                    composite = Image.fromarray(original).convert("RGBA")
                    composite.alpha_composite(preview.convert("RGBA"))
                    preview = composite.convert("RGB")
                np.testing.assert_array_equal(result, np.asarray(preview))
        return original, result

    def test_depth_brush_matches_overlay_png_and_portable_node(self):
        for frame, (w, h) in projects.EDITOR_SIZES.items():
            with self.subTest(frame=frame):
                x, y = w // 2, round(h * 0.36)
                erase = (
                    brush_pair(168, 80) + brush_pair(x - 52, y) + brush_pair(x + 52, y)
                )
                restore = brush_pair(36, 128) + brush_pair(x, y)
                mask = f"1.{erase}.{restore}"
                original, result = self._brush_result(frame, mask)
                self.assertGreater(original[y, x, 0], 0)
                self.assertEqual(result[y, x, 0], original[y, x, 0])
                self.assertGreater(original[y, x + 35, 0], 0)
                self.assertEqual(result[y, x + 35, 0], 0)
                self.assertTrue(np.all(result <= original))
                self.assertTrue(np.array_equal(result[: y - 90], original[: y - 90]))
                self.assertGreater(
                    np.count_nonzero((result > 0) & (result < original)), 500
                )

    def test_painted_depth_matches_preview_and_portable_output(self):
        for frame, (w, h) in projects.EDITOR_SIZES.items():
            with self.subTest(frame=frame):
                x, y = w // 12, h // 12
                white = brush_pair(120, 256 + 65) + brush_pair(255, 0)
                gray = brush_pair(58, 256) + brush_pair(136, 0)
                mask = ".".join(
                    [
                        "1",
                        white + brush_pair(x, y) + brush_pair(x + 250, y),
                        gray + brush_pair(x + 110, y),
                        brush_pair(22, 0) + brush_pair(x + 200, y),
                        brush_pair(22, 128) + brush_pair(x + 110, y),
                    ]
                )
                original, result = self._brush_result(frame, mask)
                self.assertEqual(original[y, x, 0], 0)
                self.assertEqual(result[y, x, 0], 255)
                self.assertEqual(result[y, x + 90, 0], 136)
                self.assertEqual(result[y, x + 110, 0], original[y, x + 110, 0])
                self.assertEqual(result[y, x + 200, 0], 0)
                np.testing.assert_array_equal(result[y + 65 :], original[y + 65 :])

    def test_depth_paint_keeps_soft_edges_white_during_restore(self):
        # New white stroke over an old eraser, then restore through the middle.
        mask = projects.depth_mask
        layer = mask.overlay(
            (200, 200),
            [
                (20, 0, 0, [(0, 0)]),
                (170, 70, 255, [(0, 0)]),
                (52, 80, None, [(0, 0)]),
            ],
        )
        gray, alpha = np.asarray(layer).transpose(2, 0, 1)
        self.assertEqual(alpha[0, 0], 0)
        self.assertEqual(alpha[0, 35], 255)
        self.assertTrue(np.all(gray[alpha > 0] == 255))
        self.assertTrue(np.any((alpha[:, :25] > 0) & (alpha[:, :25] < 255)))
        self.assertTrue(np.any((alpha[:, 40:] > 0) & (alpha[:, 40:] < 255)))

    def test_depth_brush_limits_and_edges(self):
        point = brush_pair(0, 0)
        header = brush_pair(20, 0)
        stroke = header + point
        mask = projects.depth_mask
        size = (1536, 2048)
        solid = mask.overlay(size, mask.decode("1." + stroke, size)).getchannel("A")
        self.assertEqual(solid.getpixel((0, 0)), 255)
        self.assertEqual(solid.getpixel((12, 0)), 0)
        self.assertEqual(len(solid.getcolors()), 2)
        for value in (
            "2." + stroke,
            "1.",
            "1." + header,
            "1." + stroke + "x",
            "1." + stroke + ".",
            "1." + header + "!!!!",
            "1." + header + brush_pair(1536, 0),
            "1." + header + brush_pair(0, 2048),
            "1." + brush_pair(0, 50) + point,
            "1." + brush_pair(641, 50) + point,
            "1." + brush_pair(50, 101) + point,
            "1." + brush_pair(50, 256) + point,
            "1." + brush_pair(50, 256) + brush_pair(255, 0),
            "1." + brush_pair(50, 256) + brush_pair(256, 0) + point,
            "1." + brush_pair(50, 256) + brush_pair(0, 0) + point,
            "1." + brush_pair(50, 256) + brush_pair(255, 1) + point,
            "1." + brush_pair(50, 357) + brush_pair(255, 0) + point,
            "1." + brush_pair(50, 384) + brush_pair(255, 0) + point,
            "1" + ("." + stroke) * 129,
            "1." + header + point * 1400,
        ):
            with self.subTest(mask=value[:24]), self.assertRaises(ValueError):
                projects.params({"mask": value}, "portrait")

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

    def test_pitch_extremes_and_snapshot(self):
        for pitch in (-90, -89, -60, 60, 89, 90):
            for fov in (0, 40, 80):
                with self.subTest(pitch=pitch, fov=fov):
                    query = f"?pitch={pitch}&yaw=47&roll=-23&fov={fov}#demo"
                    folder, scene, _, snapshot = projects.resolve(query)
                    self.assertEqual(scene["pitch"], pitch)
                    self.assertEqual(projects.resolve(snapshot)[1], scene)
                    xyz, _ = projects._mesh(folder / "mesh.bin")
                    project, eye = plugin.engine.pose.from_points.camera(scene)
                    uv, z = project(xyz, with_depth=True)
                    self.assertTrue(np.all((uv >= 0) & (uv <= 1)))
                    self.assertGreater(z.min(), 0.08)
                    if abs(pitch) == 90:
                        self.assertEqual(scene["aim"], projects.CAMERA["aim"][0])
                        np.testing.assert_allclose(eye, [0, 0, pitch / 90], atol=1e-12)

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
            "?pitch=-91#demo",
            "?pitch=91#demo",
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
