import sys
from pathlib import Path
import unittest
import tempfile
from unittest.mock import patch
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
    def fixture(self,root):
        root.mkdir()
        old={}
        for name in release.FILES:
            p=root/name
            p.parent.mkdir(parents=True,exist_ok=True)
            if name in release.HTML:
                data=b'<form>unchanged</form>'+ (release.FRAGMENTS/"original-footer.html").read_bytes()+b'<script>ym()</script>'
            else:
                data=(release.FRAGMENTS/"original-footer.css").read_bytes().rstrip(b"\\n")+b"\\n"+release.MEDIA_OLD
            p.write_bytes(data)
            old[name]=data
        new={n:release.patch(n,d) for n,d in old.items()}
        pairs={n:dict(before=release.digest(old[n]),after=release.digest(new[n])) for n in old}
        return old,new,pairs
    def test_prepare_publish_rollback_all_18(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); root=base/"root"; state=base/"private"; state.mkdir()
            old,new,pairs=self.fixture(root)
            release.prepare(root,pairs,"manifest",state)
            self.assertEqual(release.read_backup(state,"manifest",pairs),(old,new))
            release.apply_transaction(root,old,new)
            release.verify(root,{n:release.digest(v) for n,v in new.items()})
            release.apply_transaction(root,new,old)
            release.verify(root,{n:release.digest(v) for n,v in old.items()})
    def test_manifest_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); root=base/"root"; state=base/"private"; state.mkdir()
            old,new,pairs=self.fixture(root)
            pairs["index.html"]["before"]="0"*64
            with self.assertRaises(ValueError): release.prepare(root,pairs,"manifest",state)
            self.assertEqual(list(state.iterdir()),[])
    def test_write_failure_rolls_back(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"root"; old,new,pairs=self.fixture(root)
            write=release.atomic_write
            count=[0]
            def fail_second(p,data):
                count[0]+=1
                if count[0]==2: raise OSError("synthetic write failure")
                write(p,data)
            with patch.object(release,"atomic_write",side_effect=fail_second):
                with self.assertRaises(OSError): release.apply_transaction(root,old,new)
            release.verify(root,{n:release.digest(v) for n,v in old.items()})
if __name__=="__main__": unittest.main()
