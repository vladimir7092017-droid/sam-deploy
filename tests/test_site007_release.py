import sys
from pathlib import Path
import unittest
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"server/site007"))
import release,guard
class Tests(unittest.TestCase):
    def test_exact_html(self):
        old=(release.FRAGMENTS/"original-footer.html").read_bytes()
        new=(release.FRAGMENTS/"compact-footer.html").read_bytes()
        prefix=b'<form>unchanged</form>'
        suffix=b'<script>ym()</script>'
        self.assertEqual(release.patch("index.html",prefix+old+suffix),prefix+new+suffix)
    def test_duplicate(self):
        old=(release.FRAGMENTS/"original-footer.html").read_bytes()
        with self.assertRaises(ValueError): release.patch("index.html",old+old)
    def test_no_match(self):
        with self.assertRaises(ValueError): release.patch("index.html",b"<footer>other</footer>")
    def test_css(self):
        old=(release.FRAGMENTS/"original-footer.css").read_bytes().rstrip(b"\n")
        new=(release.FRAGMENTS/"compact-footer.css").read_bytes().rstrip(b"\n")
        self.assertEqual(release.patch("assets/site.css",old+b"\n"+release.MEDIA_OLD),new+b"\n"+release.MEDIA_NEW)
    def test_file_allowlist(self):
        with self.assertRaises(ValueError): release.patch("api/lead.php",b"data")
    def test_roles(self):
        self.assertEqual(guard.command("release","site007-publish"),"publish")
        for role,cmd in [("canary","site007-publish"),("prepare","site007-rollback"),("release","site004-publish"),("release","site007-publish x")]:
            with self.assertRaises(ValueError): guard.command(role,cmd)
    def test_canary_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            release.canary(Path(d))
            self.assertEqual(list(Path(d).iterdir()),[])
    def test_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/"target").write_bytes(b"x"); (p/"index.html").symlink_to(p/"target")
            with self.assertRaises(ValueError): release.safe_file(p,"index.html")
if __name__=="__main__": unittest.main()
