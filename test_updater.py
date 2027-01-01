import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
root=Path(__file__).resolve().parent
sys.path.insert(0,str(root.parent/"Source" if (root.parent/"Source").is_dir() else root))
import updater

class UpdateTests(unittest.TestCase):
    def setUp(self):
        self.commit="a"*40
        self.files={name:name.encode() for name in updater.FILES}
        major,minor,patchno=updater.version_key(updater.VERSION)
        self.m={"version":f"{major}.{minor}.{patchno+1}","commit":self.commit,"files":{k:hashlib.sha256(v).hexdigest() for k,v in self.files.items()}}
    def download(self,path,limit):
        if path=="main/release.json":return json.dumps(self.m).encode()
        return next(v for k,v in self.files.items() if Path(k).name==path.split("/",1)[1])
    def test_new_version_and_stage(self):
        with patch.object(updater,"download",self.download), tempfile.TemporaryDirectory() as d:
            r=updater.check_update();self.assertTrue(r["available"])
            dest=Path(updater.prepare_update(r,Path(d))["installPath"])
            self.assertTrue(dest.is_file())
            self.assertEqual(dest.read_bytes(),self.files["Install.command"])
            self.assertEqual(dest.stat().st_mode&0o777,0o700)
    def test_no_downgrade(self):
        self.m["version"]="1.1.0"
        with patch.object(updater,"download",self.download),tempfile.TemporaryDirectory() as d:
            self.assertFalse(updater.check_update()["available"])
            with self.assertRaises(ValueError):updater.prepare_update(self.m,Path(d))
    def test_reject_modified_file(self):
        self.files["Source/main.swift"]=b"altered"
        with patch.object(updater,"download",self.download),tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError): updater.prepare_update(self.m,Path(d))
            self.assertEqual(list((Path(d)/"updates").iterdir()),[])
    def test_no_unknown_paths(self):
        self.m["files"]["../escape"]="0"*64
        with patch.object(updater,"download",self.download):
            with self.assertRaises(ValueError):updater.check_update()

if __name__=="__main__":unittest.main(verbosity=2)
