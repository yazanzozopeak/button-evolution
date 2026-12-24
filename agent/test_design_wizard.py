import sys
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / "scripts"))
import design_wizard as dw


class WizardTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.tmp = Path(temp.name).resolve()

    def build(self, out, brand="متجري", **kw):
        return dw.apply_customizations("07-ecommerce-cta", out, {"brand_name": brand}, **kw)

    def test_arabic_names_stay_distinct(self):
        self.assertNotEqual(dw.slugify("متجري"), dw.slugify("مقهى الشام"))
        self.assertEqual(dw.slugify("My Shop!"), "my-shop")
        self.assertEqual(dw.slugify("../.."), "my-website")

    def test_keeps_user_files(self):
        out = self.tmp / "keep"
        out.mkdir()
        (out / "notes.txt").write_text("important")
        for force in (False, True):
            with self.assertRaises(SystemExit):
                self.build(out, force=force)
        self.assertEqual((out / "notes.txt").read_text(), "important")

    def test_force_replaces_generated_site(self):
        out = self.tmp / "site"
        self.build(out)
        with self.assertRaises(SystemExit):
            self.build(out)
        old_config = (out / "site-config.json").read_bytes()
        self.build(out, brand="Replacement", force=True)
        backups = list(self.tmp.glob(".site-backup-*/site"))
        self.assertEqual(len(backups), 1)
        self.assertEqual((backups[0] / "site-config.json").read_bytes(), old_config)
        self.assertEqual(json.loads((out / "site-config.json").read_text())["brandName"], "Replacement")

    def test_generic_site_config_is_not_proof(self):
        out = self.tmp / "unrelated"
        out.mkdir()
        (out / "site-config.json").write_text("{}")
        (out / "important.txt").write_text("keep this")
        with self.assertRaises(SystemExit):
            self.build(out, force=True)
        self.assertEqual((out / "important.txt").read_text(), "keep this")

    def test_modified_generated_site_is_preserved(self):
        out = self.tmp / "site"
        self.build(out)
        index = out / "index.html"
        index.write_text("edited")
        with self.assertRaises(SystemExit):
            self.build(out, force=True)
        self.assertEqual(index.read_text(), "edited")

    def test_new_file_in_generated_site_is_preserved(self):
        out = self.tmp / "site"
        self.build(out)
        (out / "notes.txt").write_text("important")
        with self.assertRaises(SystemExit):
            self.build(out, force=True)
        self.assertEqual((out / "notes.txt").read_text(), "important")

    def test_corrupt_manifest_is_rejected(self):
        out = self.tmp / "site"
        self.build(out)
        (out / dw.MANIFEST_NAME).write_text("not json")
        with self.assertRaises(SystemExit):
            self.build(out, force=True)
        self.assertTrue((out / "index.html").is_file())

    def test_symlink_output_and_parent_are_rejected(self):
        target = self.tmp / "target"
        self.build(target)
        link = self.tmp / "link"
        try:
            link.symlink_to(target, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symbolic links unavailable")
        for dest in (link, link / "new"):
            with self.assertRaises(SystemExit):
                self.build(dest, force=True)
        self.assertTrue((target / "index.html").is_file())
        self.assertFalse((target / "new").exists())

    def test_symlink_in_site_is_rejected(self):
        out = self.tmp / "site"
        self.build(out)
        target = self.tmp / "important"
        target.write_text("keep")
        try:
            (out / "link").symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("Symbolic links unavailable")
        with self.assertRaises(SystemExit):
            self.build(out, force=True)
        self.assertEqual(target.read_text(), "keep")

    def test_staging_failure_keeps_old_site(self):
        out = self.tmp / "site"
        self.build(out)
        previous = dw.output_inventory(out)
        with patch.object(dw, "customize_site", side_effect=RuntimeError("test failure")):
            with self.assertRaises(RuntimeError):
                self.build(out, force=True)
        self.assertEqual(dw.output_inventory(out), previous)
        self.assertEqual(list(self.tmp.glob(".site-staging-*")), [])

    def test_failed_publish_restores_old_site(self):
        out = self.tmp / "site"
        self.build(out)
        previous = dw.output_inventory(out)
        real_rename = Path.rename

        def rename(path, target):
            if "-staging-" in str(path):
                raise OSError("test publish failure")
            return real_rename(path, target)

        with patch.object(Path, "rename", rename):
            with self.assertRaises(OSError):
                self.build(out, force=True)
        self.assertEqual(dw.output_inventory(out), previous)

    def test_empty_directory_supported(self):
        out = self.tmp / "empty"
        out.mkdir()
        self.build(out)
        self.assertTrue((out / dw.MANIFEST_NAME).is_file())

    def test_missing_image_keeps_old_site(self):
        out = self.tmp / "site"
        self.build(out)
        with self.assertRaises(SystemExit):
            self.build(out, force=True, hero_image=self.tmp / "absent.png")
        self.assertTrue((out / "index.html").is_file())

    def test_protected_paths(self):
        # Checks the guard alone, so a regression cannot delete real folders.
        for out in (dw.REPO_ROOT, Path.home().resolve(), dw.TEMPLATES_DIR / "07-ecommerce-cta"):
            with self.assertRaises(SystemExit):
                dw.check_output_dir(out, force=True)

    def test_title_keeps_suffix_and_escapes(self):
        out, _ = self.build(self.tmp / "t", brand="A <b> & B")
        page = (out / "index.html").read_text(encoding="utf-8")
        title = page.split("<title>")[1].split("</title>")[0]
        self.assertIn("A &lt;b&gt; &amp; B", title)
        self.assertIn("Template", title)

    def test_every_template_builds(self):
        for slug in dw.ALL_TEMPLATES:
            out, _ = dw.apply_customizations(slug, self.tmp / slug, {"brand_name": "X", "direction": "rtl"})
            self.assertTrue((out / dw.MANIFEST_NAME).is_file())
            for page in out.glob("*.html"):
                self.assertNotRegex(page.read_text(encoding="utf-8"), r'href="../index\.html">All (?:10|30) Templates</a>')


if __name__ == "__main__":
    unittest.main()
