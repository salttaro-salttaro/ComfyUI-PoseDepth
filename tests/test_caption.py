"""Pure NumPy pose and camera tests. Run using python tests/test_caption.py."""

from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine.pose.caption import describe
from engine.pose.from_points import camera, landmarks, toward_camera
from engine.pose.language import parse
from engine.pose.messages import localized_record, translate
from engine.pose.motion import MOVES, apply
from engine.pose.recipe import EDITOR_SIZES


def standing():
    points = {"nose": [0, -0.09, 1.64], "neck": [0, 0, 1.52]}
    for side, sign in (("left", 1), ("right", -1)):
        for part, x, z in [
            ("ear", 0.07, 1.64),
            ("eye", 0.03, 1.66),
            ("shoulder", 0.17, 1.47),
            ("elbow", 0.22, 1.2),
            ("wrist", 0.25, 0.92),
            ("hip", 0.1, 0.92),
            ("knee", 0.11, 0.49),
            ("ankle", 0.11, 0.08),
        ]:
            points[f"{side}_{part}"] = [sign * x, -0.07 if part == "eye" else 0, z]
    return points


class CaptionTest(unittest.TestCase):
    def setUp(self):
        self.scene = dict(
            yaw=0, pitch=0, aim=0.9, span=2.1, fov=40, format="portrait", lang="zh"
        )

    def test_action_changes(self):
        p = standing()
        self.assertIn("站姿", describe(p, self.scene))
        for part, move, expected in [
            ("arm", "up", "右手举过头顶"),
            ("arm", "hip", "右手叉腰"),
            ("body", "sit", "坐姿"),
            ("body", "squat", "蹲姿"),
            ("head", "right", "自身右侧"),
        ]:
            with self.subTest(part=part, move=move):
                edited, _ = apply(
                    p, [dict(part=part, move=move, side="right", amount=0)], self.scene
                )
                self.assertIn(expected, describe(edited, self.scene))

    def test_rotation_keeps_anatomical_sides(self):
        p = standing()
        p.update(
            right_ankle=[-0.1, -0.81, 0.87],
            right_knee=[-0.1, -0.42, 0.91],
            left_knee=[0.31, -0.25, 1.26],
            left_ankle=[0.22, -0.26, 0.84],
        )
        scene = dict(self.scene, fov=65, format="landscape")
        front = describe(p, scene)
        back = describe(p, dict(scene, yaw=180))
        self.assertIn("左腿屈膝", front)
        self.assertIn("左腿屈膝", back)
        self.assertIn("右腿伸向镜头", front)
        self.assertIn("右脚靠近镜头", front)
        self.assertIn("背面", back)
        self.assertNotIn("伸向镜头", back)
        self.assertNotIn("面朝镜头", back)
        self.assertNotIn("显得较大", describe(p, dict(scene, fov=0)))
        en = describe(p, dict(scene, lang="en"))
        self.assertIn("right leg extended toward the camera", en)
        self.assertIn("right foot is close to the camera", en)
        self.assertIn("left knee bent", en)
        self.assertIn("wide-angle perspective", en)
        rear = describe(p, dict(scene, yaw=180, lang="en"))
        self.assertIn("Back view", rear)
        self.assertNotIn("toward the camera", rear)

    def test_roll_rotates_pixels_around_gate_center(self):
        points = standing()
        xyz = list(points.values())
        for frame, size in EDITOR_SIZES.items():
            for fov in (0, 65):
                scene = dict(self.scene, format=frame, fov=fov, yaw=-29, pitch=17)
                project, eye = camera(scene)
                uv, depth = project(xyz, with_depth=True)
                for angle in (-90, 0, 27, 90, 180):
                    with self.subTest(frame=frame, fov=fov, roll=angle):
                        rolled = dict(scene, roll=angle)
                        rotate, new_eye = camera(rolled)
                        rotated, new_depth = rotate(xyz, with_depth=True)
                        c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
                        expected = ((uv - 0.5) * size) @ [[c, s], [-s, c]]
                        np.testing.assert_allclose(
                            (rotated - 0.5) * size, expected, atol=1e-9
                        )
                        np.testing.assert_array_equal(new_eye, eye)
                        np.testing.assert_array_equal(new_depth, depth)
                        np.testing.assert_array_equal(
                            toward_camera(scene, xyz[0]), toward_camera(rolled, xyz[0])
                        )

    def test_roll_moves_nose_with_the_frame(self):
        points = standing()
        for roll, label, sign in ((90, "顺时针", 1), (-90, "逆时针", -1)):
            scene = dict(self.scene, roll=roll)
            nose = landmarks(points, scene)[0]
            self.assertGreater(sign * (nose[0] - 0.5), 0)
            self.assertIn(f"画面{label}旋转90°", describe(points, scene))
            self.assertIn("站姿", describe(points, scene))
            scene.pop("lang")
            direction = "clockwise" if sign > 0 else "counterclockwise"
            self.assertIn(f"rotated 90° {direction}", describe(points, scene))

    def test_english_and_chinese_command_examples_match_offline(self):
        for english, chinese in [
            ("Raise right hand", "举起右手"),
            ("Left hand on hip", "左手叉腰"),
            ("Raise right hand, left hand on hip", "举起右手，左手叉腰"),
            ("Extend arms to sides", "双臂平举"),
            ("Hands on knees", "双手搭在膝盖上"),
            ("Lean forward 15°", "身体前倾15度"),
            ("Turn head to the left by 40 degrees", "头向左转四十度"),
            ("Put the right hand on the right knee", "右手搭在膝盖上"),
            ("Sit down", "坐下"),
        ]:
            with self.subTest(english=english):
                actions, source = parse(english)
                self.assertEqual(source, "rules")
                self.assertEqual(parse(chinese), (actions, source))
        with self.assertRaises(ValueError) as error:
            parse("Do not raise the right hand")
        self.assertIn("No movement", translate(str(error.exception)))
        self.assertEqual(translate(str(error.exception), "zh"), str(error.exception))

    def test_english_descriptions_and_history(self):
        scene = dict(self.scene)
        scene.pop("lang")
        self.assertEqual(
            describe(standing(), scene), describe(standing(), dict(scene, lang="en"))
        )
        self.assertIn("both arms hanging naturally", describe(standing(), scene))
        actions, _ = parse("raise right hand and left hand on hip, turn head left 100°")
        points, warnings = apply(standing(), actions, scene)
        caption = describe(points, scene)
        self.assertIn("Standing", caption)
        self.assertIn("right hand raised overhead", caption)
        self.assertIn("left hand on hip", caption)
        self.assertIn("head turned to the subject’s left", caption)
        record = {"actions": actions, "warnings": warnings, "summary": "原始描述"}
        result = localized_record(record)
        self.assertIn("Left hand on hip", result["summary_en"])
        self.assertIn("Head rotation limited to 82°.", result["warnings_en"])
        self.assertEqual(result["summary"], record["summary"])
        self.assertNotIn("summary_en", record)

    def test_all_actions_have_english_labels(self):
        for part, moves in MOVES.items():
            for move in moves:
                action = dict(part=part, move=move, side="both", amount=0)
                record = localized_record({"actions": [action]})
                self.assertTrue(record["summary_en"])
                self.assertNotRegex(record["summary_en"], r"[\u4e00-\u9fff]")


if __name__ == "__main__":
    unittest.main()
