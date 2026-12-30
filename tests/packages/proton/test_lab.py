"""Protect experiment attribution, unavailable-feature handling and report honesty."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "packages/proton"))

from lab import execution, manifest as lab_manifest, telemetry  # noqa: E402

FEATURES = json.loads((REPO / "packages/proton/features.json").read_text())
MANIFEST = {"features": FEATURES}


class ProtonLabTests(unittest.TestCase):
    def test_manifest_rejects_colliding_tools_and_unmeasured_claims(self):
        data = {
            "tools": {
                key: {"id": key, "displayName": key, "path": "/nix/store/" + key}
                for key in ["cachyos", "cachyosV3", "ge", "em"]
            },
            "features": {"wayland": {"runtime_status": "NOT_TESTED"}},
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "manifest.json"
            path.write_text(json.dumps(data))
            self.assertEqual(
                set(lab_manifest.load_manifest(path)["tools"]), set(data["tools"])
            )
            data["tools"]["cachyosV3"]["path"] = data["tools"]["cachyos"]["path"]
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                lab_manifest.load_manifest(path)
            data["tools"]["cachyosV3"]["path"] = "/nix/store/distinct-v3"
            data["features"]["wayland"]["runtime_status"] = "PASS"
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError):
                lab_manifest.load_manifest(path)

    def test_fixture_completion_is_required_even_when_umu_exits_zero(self):
        self.assertEqual(
            telemetry.classify_fixture(0, False, "PROTON_LAB bits=32 mode=d3d11\n"),
            ("INCONCLUSIVE", None),
        )
        self.assertEqual(
            telemetry.classify_fixture(0, False, "PROTON_LAB result=11\n"), ("FAIL", 11)
        )
        self.assertEqual(
            telemetry.classify_fixture(0, False, "PROTON_LAB result=0\n"), ("PASS", 0)
        )
        self.assertEqual(
            telemetry.classify_fixture(0, True, "PROTON_LAB result=0\n"),
            ("INCONCLUSIVE", 0),
        )
        self.assertEqual(
            telemetry.classify_fixture(1, False, "PROTON_LAB result=0\n"), ("FAIL", 0)
        )
        self.assertEqual(
            telemetry.classify_fixture(
                0, False, "PROTON_LAB result=0\nPROTON_LAB result=11\n"
            ),
            ("INCONCLUSIVE", None),
        )

    def test_mangohud_metadata_and_invalid_values_are_not_frame_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "game.csv").write_text(
                "os,cpu,gpu\nLinux,CPU,GPU\nfps,frametime,elapsed\n100,10,1\n90,nan,2\n90,inf,3\n90,-1,4\n90,0,5\n90,missing,6\n50,20,7\n"
            )
            (root / "game_summary.csv").write_text("fps,frametime,elapsed\n1,999,1\n")
            frames, identity = telemetry.telemetry_frames(root)
            self.assertEqual(frames, [10, 20])
            self.assertEqual(identity, {"status": "MEASURED", "files": ["game.csv"]})

    def test_ambiguous_or_missing_telemetry_does_not_invent_a_distribution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(
                telemetry.telemetry_frames(root)[1]["status"], "NOT_TESTED"
            )
            for name in ["one.csv", "two.csv"]:
                (root / name).write_text("fps,frametime\n100,10\n")
            frames, identity = telemetry.telemetry_frames(root)
            self.assertEqual(frames, [])
            self.assertEqual(identity["status"], "INCONCLUSIVE")

    def test_swapchain_initialization_interval_cannot_exceed_process_lifetime(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "game.csv").write_text(
                "fps,frametime\n155,6.45\n0.00002,40817000\n2,500\n"
            )
            frames, identity = telemetry.telemetry_frames(root, duration_seconds=20)
            self.assertEqual(frames, [6.45, 500])
            self.assertEqual(identity["rejected_beyond_run_lifetime"], {"game.csv": 1})
            (root / "game.csv").write_text("fps,frametime\n0.00002,40817000\n")
            frames, identity = telemetry.telemetry_frames(root, duration_seconds=20)
            self.assertEqual(frames, [])
            self.assertEqual(identity["status"], "NOT_TESTED")
            self.assertEqual(identity["rejected_beyond_run_lifetime"], {"game.csv": 1})

    def test_isolated_latency_cases(self):
        dxvk = lab_manifest.select_case(MANIFEST, "cachyos", "dxvk-lowlatency")
        vkd3d = lab_manifest.select_case(MANIFEST, "cachyos", "vkd3d-lowlatency")
        self.assertEqual(dxvk, {"PROTON_DXVK_LOWLATENCY": "1"})
        self.assertNotIn("PROTON_DXVK_LOWLATENCY", vkd3d)
        self.assertNotEqual(lab_manifest.select_case(MANIFEST, "cachyos", "dxvk"), dxvk)

    def test_wrong_fork_and_unavailable_features_rejected(self):
        for fork, case in [
            ("ge", "dxvk-lowlatency"),
            ("em", "hdr-force"),
            ("em", "nvidia"),
            ("cachyos", "zluda"),
            ("cachyos", "mlfg-cachyos"),
        ]:
            with self.assertRaises(ValueError):
                lab_manifest.select_case(MANIFEST, fork, case)

    def test_inherited_experiments_do_not_contaminate_baseline(self):
        env = {
            "PATH": "/bin",
            "WAYLAND_DISPLAY": "wayland-1",
            "DISPLAY": ":0",
            "PROTON_ENABLE_WAYLAND": "1",
            "DXVK_HDR": "1",
            "MLFG_UPGRADE": "1",
            "WINE_FULLSCREEN_FSR": "1",
            "DXIL_SPIRV_CONFIG": "wmma_rdna3_workaround",
            "LD_PRELOAD": "overlay.so",
            "VK_INSTANCE_LAYERS": "VK_LAYER_x",
            "RADV_PERFTEST": "rt",
            "MESA_VK_DEVICE_SELECT": "1002:1",
            "OBS_VKCAPTURE": "1",
            "ENABLE_VKBASALT": "1",
            "vblank_mode": "0",
            "mesa_glthread": "true",
            "radv_zero_vram": "true",
        }
        self.assertEqual(
            execution.clean_environment(env),
            {"PATH": "/bin", "WAYLAND_DISPLAY": "wayland-1", "DISPLAY": ":0"},
        )
        recorded = execution.overrides(env)
        self.assertEqual(
            {name for name in env if name not in recorded},
            {"PATH", "WAYLAND_DISPLAY", "DISPLAY"},
        )

    def test_runtime_copy_preserves_steam_and_freezes_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / ".local/share/Steam/steamapps/common/SteamLinuxRuntime_4"
            source.mkdir(parents=True)
            (source / "toolmanifest.vdf").write_text("runtime")
            (source / "VERSIONS.txt").write_text("runtime-version-123")
            tool = root / "proton"
            tool.mkdir()
            (tool / "toolmanifest.vdf").write_text('"require_tool_appid" "4183110"')
            with (
                mock.patch.object(execution.Path, "home", return_value=root),
                mock.patch.object(execution, "ROOT", root / "workspace"),
            ):
                env, identity = execution.prepare_runtime({"path": str(tool)})
            self.assertEqual(env["UMU_RUNTIME_UPDATE"], "0")
            self.assertEqual(identity["versions"], "runtime-version-123")
            self.assertFalse((source / "umu").exists())
            dest = Path(identity["path"])
            self.assertTrue((dest / "umu").is_symlink())
            (dest / "VERSIONS.txt").write_text("changed private copy")
            self.assertEqual(
                (source / "VERSIONS.txt").read_text(), "runtime-version-123"
            )

    def test_first_runtime_copy_is_adopted_or_leaves_nothing_partial(self):
        copytree = execution.shutil.copytree

        def lose_the_race(source, temporary, **options):
            copytree(source, temporary, **options)
            copytree(source, temporary.with_name("steamrt4"), **options)

        def fail_midway(source, temporary, **options):
            temporary.mkdir()
            raise OSError("copy failed")

        for copy, succeeds in [(lose_the_race, True), (fail_midway, False)]:
            with tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                source = (
                    root / ".local/share/Steam/steamapps/common/SteamLinuxRuntime_4"
                )
                source.mkdir(parents=True)
                (source / "toolmanifest.vdf").write_text("runtime")
                (source / "VERSIONS.txt").write_text("runtime-version-123")
                (root / "toolmanifest.vdf").write_text('"require_tool_appid" "4183110"')
                with (
                    mock.patch.object(execution.Path, "home", return_value=root),
                    mock.patch.object(execution, "ROOT", root / "workspace"),
                    mock.patch.object(execution.shutil, "copytree", copy),
                ):
                    if succeeds:
                        _, identity = execution.prepare_runtime({"path": str(root)})
                        self.assertEqual(identity["status"], "DETECTED")
                    else:
                        with self.assertRaises(OSError):
                            execution.prepare_runtime({"path": str(root)})
                left = (root / "workspace/runtime/umu").glob("steamrt4-copy-*")
                self.assertEqual(list(left), [])

    def test_frame_percentiles_use_the_nearest_rank(self):
        ordered = [10.0] * 8 + [50.0] * 2
        self.assertEqual(execution.nearest_rank(ordered, 95), 50.0)
        self.assertEqual(execution.nearest_rank(ordered, 80), 10.0)
        self.assertEqual(execution.nearest_rank([7.0], 99), 7.0)

    def test_launch_results_do_not_imply_feature_success(self):
        self.assertEqual(telemetry.classify(0, False), "PASS")
        self.assertEqual(telemetry.classify(0, True), "INCONCLUSIVE")
        self.assertEqual(telemetry.classify(None, False), "FAIL")
        self.assertTrue(
            all(f["runtime_status"] == "NOT_TESTED" for f in FEATURES.values())
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "sample").mkdir()
            record = {
                "id": "sample",
                "fork": "em",
                "case": "hdr",
                "launch_status": "PASS",
                "feature_status": "NOT_TESTED",
                "exit_code": 0,
                "duration_seconds": 1,
            }
            (root / "sample/run.json").write_text(json.dumps(record))
            execution.report(root)
            self.assertIn("| PASS | NOT_TESTED |", (root / "summary.md").read_text())


class EntryPointTests(unittest.TestCase):
    """The thin script and the packaged module invocation expose the same CLI."""

    def invoke(self, *command):
        return subprocess.run(command, capture_output=True, text=True, cwd=REPO)

    def test_script_and_module_help_are_identical(self):
        script = self.invoke(sys.executable, "-B", "scripts/proton-lab", "--help")
        module = subprocess.run(
            [sys.executable, "-B", "-m", "lab", "--help"],
            capture_output=True,
            text=True,
            cwd=REPO,
            env={"PYTHONPATH": str(REPO / "packages/proton"), "PATH": "/usr/bin"},
        )
        self.assertEqual((script.returncode, module.returncode), (0, 0))
        self.assertEqual(script.stdout, module.stdout)
        self.assertIn("usage: proton-lab", script.stdout)

    def test_missing_manifest_exits_with_message_through_both_entry_points(self):
        for command in (
            [sys.executable, "-B", "scripts/proton-lab"],
            [sys.executable, "-B", "-m", "lab"],
        ):
            result = subprocess.run(
                [*command, "--manifest", "/nonexistent/manifest.json", "inventory"],
                capture_output=True,
                text=True,
                cwd=REPO,
                env={"PYTHONPATH": str(REPO / "packages/proton"), "PATH": "/usr/bin"},
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("manifest.json", result.stderr)


if __name__ == "__main__":
    unittest.main()
