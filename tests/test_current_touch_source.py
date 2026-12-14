"""Current pinned source compatibility remains exact and transactional."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from scripts import prepare_touch_upstream


@unittest.skipUnless(os.environ.get("BOTW_CI_STAGE"), "requires current prepared touch source")
class CurrentTouchSourceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = Path(os.environ["BOTW_CI_STAGE"])
        if not (cls.source / "build-provenance/current-touch-compat.json").is_file():
            raise unittest.SkipTest("requires the current touch compatibility stage")
        cls.patch = prepare_touch_upstream.source.PATCH_ROOT / "current-touch-compat.patch"
        cls.manifest = json.loads(cls.patch.with_suffix(".json").read_text())
        spec = importlib.util.spec_from_file_location("current_source_diff", cls.source / "build-provenance/diffapply.py")
        cls.engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.engine)
        cls.performance_patch = prepare_touch_upstream.source.PATCH_ROOT / "touch-performance-backport.patch"
        cls.performance_manifest = json.loads(cls.performance_patch.with_suffix(".json").read_text())

        cls.runtime_patch = prepare_touch_upstream.source.PATCH_ROOT / "touch-runtime-update.patch"
        cls.runtime = json.loads(cls.runtime_patch.with_suffix(".json").read_text())
        cls.runtime_after = {r["path"]: r["after_sha256"] for r in cls.runtime["files"]}

    def fixture(self, root):
        for record in self.runtime["files"]:
            original = self.source / record["path"]
            self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(), record["after_sha256"])
            path = root / record["path"]
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(original, path)
        subprocess.run(["git", "apply", "--reverse", str(self.runtime_patch)], cwd=root, capture_output=True, check=True)
        for record in self.runtime["files"]:
            self.assertEqual(hashlib.sha256((root / record["path"]).read_bytes()).hexdigest(), record["before_sha256"])
        performance_after = {r["path"]: r["after_sha256"] for r in self.performance_manifest["files"]}
        for record in self.manifest["files"]:
            original = (root if record["path"] in self.runtime_after else self.source) / record["path"]
            expected = performance_after.get(record["path"], record["after_sha256"])
            self.assertEqual(hashlib.sha256(original.read_bytes()).hexdigest(), expected)
            path = root / record["path"]; path.parent.mkdir(parents=True, exist_ok=True)
            if original != path:
                shutil.copyfile(original, path)
        subprocess.run(["git", "apply", "--reverse", str(self.performance_patch)], cwd=root, capture_output=True, check=True)
        for record in self.performance_manifest["files"]:
            self.assertEqual(hashlib.sha256((root / record["path"]).read_bytes()).hexdigest(), record["before_sha256"])
        subprocess.run(["git", "apply", "--reverse", str(self.patch)], cwd=root, capture_output=True, check=True)
        (root / "build-provenance").mkdir()

    def test_current_patch_replays_against_the_actual_pinned_sources(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.fixture(root)
            result = prepare_touch_upstream.apply_compatibility(root, self.engine)
            performance = prepare_touch_upstream.apply_performance_backport(root, self.engine)
            self.assertTrue(result["strict_replay_verified"])
            self.assertTrue(performance["strict_replay_verified"])
            runtime = prepare_touch_upstream.apply_runtime_update(root, self.engine)
            self.assertTrue(runtime["strict_replay_verified"])
            for record in self.runtime["files"] + self.runtime["runtime_library"]:
                self.assertEqual((root / record["path"]).read_bytes(), (self.source / record["path"]).read_bytes())
            for record in self.manifest["files"]:
                self.assertEqual((root / record["path"]).read_bytes(), (self.source / record["path"]).read_bytes())

    def test_performance_backport_replays_against_the_compatibility_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.fixture(root)
            prepare_touch_upstream.apply_compatibility(root, self.engine)
            result = prepare_touch_upstream.apply_performance_backport(root, self.engine)
            self.assertTrue(result["strict_replay_verified"])
            for record in self.performance_manifest["files"]:
                self.assertEqual(hashlib.sha256((root / record["path"]).read_bytes()).hexdigest(), record["after_sha256"])
            prepare_touch_upstream.apply_runtime_update(root, self.engine)
            for record in self.performance_manifest["files"]:
                self.assertEqual((root / record["path"]).read_bytes(), (self.source / record["path"]).read_bytes())

    def test_performance_backport_guards_run_before_resource_setup(self):
        text = (self.source / "dm/gfx/nvn/nvn_mtl.m").read_text()
        copy_start = text.index("void mtl_sub_copy(uint64_t src, uint64_t dst, uint64_t n)")
        copy_guard = text.index("if (!n) return;", copy_start)
        copy_setup = text.index("pend_add(dst, n, 2);", copy_start)
        self.assertLess(copy_guard, copy_setup)
        draw_start = text.index("static void draw_(const p_draw *dw, const p_draw_idx *di)")
        draw_guard = text.index("// An empty direct draw", draw_start)
        draw_setup = text.index("if (!g_geo_program && S.prog)", draw_guard)
        self.assertLess(draw_guard, draw_setup)

    def test_mixed_source_is_rejected_before_any_patch_file_is_changed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); self.fixture(root)
            path = root / "dm/ios/tools/build_ipa.sh"
            path.write_bytes(path.read_bytes() + b"\n# unrelated source\n")
            before = {r["path"]: (root / r["path"]).read_bytes() for r in self.manifest["files"]}
            with self.assertRaisesRegex(prepare_touch_upstream.source.PreparationError, "input differs"):
                prepare_touch_upstream.apply_compatibility(root, self.engine)
            self.assertEqual(before, {name: (root / name).read_bytes() for name in before})

    def test_legacy_importer_restoration_uses_only_the_reviewed_original_bytes(self):
        for record in self.manifest["legacy_files"]:
            self.assertEqual(hashlib.sha256((self.source / record["path"]).read_bytes()).hexdigest(), self.runtime_after.get(record["path"], record["sha256"]))

    def test_save_library_uses_the_reviewed_snapshot(self):
        library = self.manifest["save_library"]
        recorded = json.loads((self.source / "provenance.json").read_text())["save_library"]
        self.assertEqual(recorded, library)
        for record in library["files"]:
            self.assertEqual(hashlib.sha256((self.source / record["path"]).read_bytes()).hexdigest(), self.runtime_after.get(record["path"], record["sha256"]))


    def test_touch_update_retains_exact_bundled_sources_and_original_graphics_chain(self):
        library = self.manifest["touch_library"]
        recorded = json.loads((self.source / "provenance.json").read_text())["touch_library"]
        self.assertEqual(recorded, library)
        self.assertEqual(library["source_commit"], "ae275e9e054fa90258295a70fed732c6f54fddca")
        for record in library["files"]:
            self.assertEqual(hashlib.sha256((self.source / record["path"]).read_bytes()).hexdigest(), self.runtime_after.get(record["path"], record["sha256"]))
        self.assertIn('#define DMSH_CHAIN "ca8b9c5b4e34"', (self.source / "dm/gfx/nvn/dmsh_chain.h").read_text())


if __name__ == "__main__":
    unittest.main()
