"""Fetch only the project's allowlisted, commit-pinned files from GitHub."""
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import urllib.request

VERSION = "1.3.10"
RAW = "https://raw.githubusercontent.com/thematsur/book-workflow-manager/"
FILES = ("Install.command", "Source/Info.plist", "Source/index.html", "Source/main.swift",
         "Source/manager.py", "Source/updater.py", "Source/translations.py", "Tests/test_manager.py",
         "Tests/test_updater.py")

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("Unexpected GitHub redirect")

def download(relative,limit):
    req=urllib.request.Request(RAW+relative,headers={"User-Agent":"BookWorkflowManager/"+VERSION,"Cache-Control":"no-cache"})
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=25) as response:
        data=response.read(limit+1)
    if len(data)>limit: raise ValueError("Update file is too large")
    return data

def version_key(v):
    if not isinstance(v,str) or not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}",v):
        raise ValueError("Invalid release version")
    return tuple(map(int,v.split(".")))

def manifest():
    m=json.loads(download("main/release.json",65536))
    version_key(m["version"])
    if not re.fullmatch(r"[a-f0-9]{40}",m["commit"]): raise ValueError("Invalid release commit")
    if set(m["files"])!=set(FILES) or any(not re.fullmatch(r"[a-f0-9]{64}",v) for v in m["files"].values()):
        raise ValueError("Invalid release file list")
    return m

def check_update():
    m=manifest()
    return {"available":version_key(m["version"])>version_key(VERSION),"version":m["version"],"commit":m["commit"],"current":VERSION}

def prepare_update(args,data_dir):
    m=manifest()
    if m["version"]!=args.get("version") or m["commit"]!=args.get("commit") or version_key(m["version"])<=version_key(VERSION):
        raise ValueError("Release changed. Check for updates again.")
    base=data_dir/"updates";base.mkdir(exist_ok=True)
    staging=Path(tempfile.mkdtemp(prefix=m["version"]+"-",dir=str(base)))
    try:
        for name in FILES:
            data=download(m["commit"]+"/"+Path(name).name,4*1024*1024)
            if hashlib.sha256(data).hexdigest()!=m["files"][name]:
                raise ValueError("Update checksum mismatch: "+name)
            path=staging/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
        installer=staging/"Install.command";installer.chmod(0o700)
        return {"installPath":str(installer)}
    except Exception:
        shutil.rmtree(staging,ignore_errors=True)
        raise
