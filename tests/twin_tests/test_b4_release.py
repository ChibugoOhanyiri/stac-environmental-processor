"""B4: the public-safety scan refuses secrets, user paths, unknown file types and broken links. SYNTHETIC files."""
import importlib.util
import shutil
import tempfile
import unittest
from pathlib import Path

from twin_tests.helpers import ROOT

spec = importlib.util.spec_from_file_location("twin_cli", ROOT / "scripts/twin.py")
cli = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cli)


class Scan(unittest.TestCase):
    def setUp(self):
        self.web = Path(tempfile.mkdtemp())
        (self.web / "index.html").write_text('<a href="twin/">t</a><script src="data.js"></script>')
        (self.web / "data.js").write_text("window.X=1;")
        (self.web / "twin").mkdir()
        (self.web / "twin/index.html").write_text("<p>ok</p>")

    def tearDown(self):
        shutil.rmtree(self.web)

    def test_clean_site_passes(self):
        self.assertEqual(cli.scan_web(self.web, []), [])

    def test_problems_detected(self):
        (self.web / "leak.js").write_text('const p="/Users/someone/x"; const k="project-abcdef12-0000";')
        (self.web / "run.sh").write_text("echo")
        (self.web / "bad.html").write_text('<img src="missing.png">')
        problems = "\n".join(cli.scan_web(self.web, ["s3cr3t-value"]))
        for needle in ("/Users/", "project-", "not allowlisted: run.sh", "broken local link in bad.html"):
            self.assertIn(needle, problems)

    def test_real_web_folder_is_clean(self):
        self.assertEqual(cli.scan_web(ROOT / "web", []), [])


if __name__ == "__main__":
    unittest.main()
