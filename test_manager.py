import base64
import hashlib
import struct
import io
import os
import errno
import importlib.util
import json
import tempfile
import threading
import time
import unittest
import unicodedata
import zipfile
from pathlib import Path
from unittest.mock import patch
import sys
sys.dont_write_bytecode=True

root=Path(__file__).resolve().parent
p=root.parent/"Source"/"manager.py" if (root.parent/"Source").is_dir() else root/"manager.py"
spec=importlib.util.spec_from_file_location("manager",p)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
JPEG=base64.b64decode("/9j/4AAQSkZJRgABAQAAAQABAAD/2wBDAAgGBgcGBQgHBwcJCQgKDBQNDAsLDBkSEw8UHRofHh0aHBwgJC4nICIsIxwcKDcpLDAxNDQ0Hyc5PTgyPC4zNDL/2wBDAQkJCQwLDBgNDRgyIRwhMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjIyMjL/wAARCAAGAAQDASIAAhEBAxEB/8QAHwAAAQUBAQEBAQEAAAAAAAAAAAECAwQFBgcICQoL/8QAtRAAAgEDAwIEAwUFBAQAAAF9AQIDAAQRBRIhMUEGE1FhByJxFDKBkaEII0KxwRVS0fAkM2JyggkKFhcYGRolJicoKSo0NTY3ODk6Q0RFRkdISUpTVFVWV1hZWmNkZWZnaGlqc3R1dnd4eXqDhIWGh4iJipKTlJWWl5iZmqKjpKWmp6ipqrKztLW2t7i5usLDxMXGx8jJytLT1NXW19jZ2uHi4+Tl5ufo6erx8vP09fb3+Pn6/8QAHwEAAwEBAQEBAQEBAQAAAAAAAAECAwQFBgcICQoL/8QAtREAAgECBAQDBAcFBAQAAQJ3AAECAxEEBSExBhJBUQdhcRMiMoEIFEKRobHBCSMzUvAVYnLRChYkNOEl8RcYGRomJygpKjU2Nzg5OkNERUZHSElKU1RVVldYWVpjZGVmZ2hpanN0dXZ3eHl6goOEhYaHiImKkpOUlZaXmJmaoqOkpaanqKmqsrO0tba3uLm6wsPExcbHyMnK0tPU1dbX2Nna4uPk5ebn6Onq8vP09fb3+Pn6/9oADAMBAAIRAxEAPwDiqKKKyPDP/9k=")
PNG=base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jR1sAAAAASUVORK5CYII=")
CONTAINER=b'<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>'
CHAPTER=b'<html xmlns="http://www.w3.org/1999/xhtml"><head><title>Test</title></head><body><p>Original content.</p></body></html>'
NAV=b'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Contents</title></head><body><nav epub:type="toc"><ol><li><a href="chapter.xhtml">Chapter</a></li></ol></nav></body></html>'
def make_epub(path,cover=False, signed=False, version="3.0"):
    meta='<dc:title>Test book</dc:title><dc:creator>Test author</dc:creator><dc:language>en</dc:language><dc:identifier id="book-id">urn:uuid:11111111-1111-1111-1111-111111111111</dc:identifier>'
    if version.startswith("3"): meta+='<meta property="dcterms:modified">2026-12-19T00:00:00Z</meta>'
    if cover and not version.startswith("3"): meta+='<meta name="cover" content="cover"/>'
    manifest='<item id="text" href="chapter.xhtml" media-type="application/xhtml+xml"/>'
    if version.startswith("3"): manifest+='<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
    if cover: manifest+='<item id="cover" href="cover.jpg" media-type="image/jpeg"'+(' properties="cover-image"' if version.startswith("3") else '')+'/>'
    xml=('<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" xmlns:dc="http://purl.org/dc/elements/1.1/" version="'+version+'" unique-identifier="book-id"><metadata>'+meta+'</metadata><manifest>'+manifest+'</manifest><spine><itemref idref="text"/></spine></package>').encode()
    with zipfile.ZipFile(path,"w") as z:
        z.writestr("mimetype",b"application/epub+zip",compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml",CONTAINER)
        z.writestr("OEBPS/content.opf",xml)
        z.writestr("OEBPS/chapter.xhtml",CHAPTER)
        if version.startswith("3"): z.writestr("OEBPS/nav.xhtml",NAV)
        if cover: z.writestr("OEBPS/cover.jpg",JPEG)
        if signed: z.writestr("META-INF/signatures.xml",b"<signature/>")
def make_docx(path):
    with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml",'<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels",'<?xml version="1.0"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml",'<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Test book</w:t></w:r></w:p></w:body></w:document>')
def make_cfb(path,names=("WordDocument","1Table"),theme=False):
    header=bytearray(512);header[:8]=bytes.fromhex("D0CF11E0A1B11AE1")
    struct.pack_into("<H",header,30,9)
    for off,v in [(44,1),(48,1),(68,0xfffffffe),(72,0)]:
        struct.pack_into("<I",header,off,v)
    struct.pack_into("<109I",header,76,0,*([0xffffffff]*108))
    fat=struct.pack("<128I",0xfffffffd,0xfffffffe,*([0xffffffff]*126))
    directory=bytearray(512)
    for i,name in enumerate(names):
        data=(name+"\0").encode("utf-16le");off=i*128
        directory[off:off+len(data)]=data;struct.pack_into("<H",directory,off+64,len(data));directory[off+66]=2
    path.write_bytes(header+fat+directory)
    if theme:
        with zipfile.ZipFile(path,"a") as z:z.writestr("theme/theme.xml","<theme/>")

def make_pdf(path,streams=None):
    streams=streams if streams is not None else [b"BT /F1 18 Tf 50 750 Td (Test book) Tj ET"]
    kids=" ".join(str(4+2*i)+" 0 R" for i in range(len(streams)))
    objs=[b"<< /Type /Catalog /Pages 2 0 R >>",f"<< /Type /Pages /Kids [{kids}] /Count {len(streams)} >>".encode(),b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    for i,stream in enumerate(streams):
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 3 0 R >> >> /Contents {5+2*i} 0 R >>".encode())
        objs.append(b"<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"\nendstream")
    result=b"%PDF-1.4\n";offset=[0]
    for i,obj in enumerate(objs,1):
        offset.append(len(result));result+=str(i).encode()+b" 0 obj\n"+obj+b"\nendobj\n"
    xref=len(result);count=len(objs)+1
    result+=f"xref\n0 {count}\n0000000000 65535 f \n".encode()
    for v in offset[1:]:result+=("%010d 00000 n \n"%v).encode()
    result+=b"trailer\n<< /Size "+str(count).encode()+b" /Root 1 0 R >>\nstartxref\n"+str(xref).encode()+b"\n%%EOF\n";path.write_bytes(result)

def populate(folder,full=True):
    folder.mkdir(parents=True,exist_ok=True)
    name=folder.name
    make_pdf(folder/(name+".pdf"))
    make_docx(folder/(name+".docx"))
    make_epub(folder/(name+".epub"))
    (folder/(name+".jpg")).write_bytes(JPEG)
    if full:
        (folder/(name+".png")).write_bytes(PNG)
        (folder/(name+".txt")).write_text("Описание тестовой книги.",encoding="utf-8")
    (folder/(name+".opf")).write_text("ignored",encoding="utf-8")
    (folder/(name+"_KC")).mkdir(exist_ok=True)

def make_mockup_psd(path):
    # Minimal 8-bit RGB, 64x64, flat-front template, with actual layer records.
    records=[];pixels=[]
    def layer(name,box,rgba,blend=b"norm",clipped=False,rle=False):
        top,left,bottom,right=box;w=right-left;h=bottom-top
        channels=[]
        for cid,value in zip((0,1,2,-1),rgba):
            if rle:
                row=bytes([257-w,value])
                data=struct.pack(">H",1)+struct.pack(">"+str(h)+"H",*([len(row)]*h))+row*h
            else:
                data=struct.pack(">H",0)+bytes([value])*(w*h)
            channels.append((cid,len(data)));pixels.append(data)
        pname=bytes([len(name)])+name
        pname+=b"\0"*((-len(pname))%4)
        extra=struct.pack(">II",0,0)+pname
        records.append(struct.pack(">4iH",*box,len(channels))+b"".join(struct.pack(">hI",*c) for c in channels)+struct.pack(">4s4sBBBBI",b"8BIM",blend,255,int(clipped),0,0,len(extra))+extra)
    layer(b"Highlights",(0,0,64,64),(255,255,255,0),b"scrn",rle=True)
    layer(b"Cover",(10,12,54,52),(255,0,0,255),b"mul ",clipped=True)
    layer(b"Cover",(10,12,54,52),(255,255,255,255))
    layer(b"Shadows",(0,0,64,64),(0,0,0,10),b"lbrn")
    layer(b"Background",(0,0,64,64),(255,255,255,255),rle=True)
    data=struct.pack(">h",len(records))+b"".join(records)+b"".join(pixels)
    if len(data)%2:data+=b"\0"
    section=struct.pack(">I",len(data))+data+struct.pack(">I",0)
    path.write_bytes(struct.pack(">4sH6sHIIHH",b"8BPS",1,b"\0"*6,3,64,64,8,3)+struct.pack(">III",0,0,len(section))+section+struct.pack(">H",0)+bytes([255])*(3*64*64))

class FakeMega:
    def __init__(self):
        self.nodes={"/":dict(handle="H:00000000",dir=True,size=0)}
        self.next=1;self.puts=[];self.account_id="account";self.limit=10**9;self.fail_put=False
    def account(self):return self.account_id
    def idle(self):return True
    def quota(self):
        used=sum(v["size"] for v in self.nodes.values())
        return {"used":used,"total":self.limit,"free":max(0,self.limit-used)}
    def resolve(self,path):
        if path.startswith("H:"):
            return next(k for k,v in self.nodes.items() if v["handle"]==path)
        return path
    def listing(self,path):
        path=self.resolve(path);prefix=path.rstrip("/")+"/"
        return {k[len(prefix):]:{i:v[i] for i in ("handle","dir","size")} for k,v in self.nodes.items() if k.startswith(prefix) and k!=path and "/" not in k[len(prefix):]}
    def add(self,path,data=None):
        assert path not in self.nodes,path
        self.nodes[path]=dict(handle="H:"+str(self.next).zfill(8),dir=data is None,size=len(data) if data is not None else 0,data=data)
        self.next+=1
    def mkdir(self,path):
        assert str(Path(path).parent) in self.nodes,path
        self.add(path)
    def put(self,paths,handle):
        path=self.resolve(handle);self.puts.append([Path(p).name for p in paths])
        for p in paths:self.add(path+"/"+Path(p).name,Path(p).read_bytes())
        if self.fail_put:raise m.ManagerError(m.MEGA_ERROR)
    def move(self,handle,dest):
        src=self.resolve(handle)
        assert dest not in self.nodes and str(Path(dest).parent) in self.nodes
        for key in list(self.nodes):
            if key==src or key.startswith(src+"/"):self.nodes[dest+key[len(src):]]=self.nodes.pop(key)
    def get(self,handle,local):
        path=self.resolve(handle);target=Path(local)/Path(path).name;target.mkdir()
        for name,v in self.listing(path).items():(target/name).write_bytes(self.nodes[path+"/"+name]["data"])


class TestManager(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.base=Path(self.tmp.name);self.root=self.base/"Books"
        self.a=self.root/"Azərbaycan"/"Ailə və münasibətlər"/"Ailə nümunəsi - Nümunə Müəllif"
        self.b=self.root/"Русский"/"Литература"/"Тест - Автор"
        populate(self.a);populate(self.b,False)
        (self.root/"English"/"Literature").mkdir(parents=True)
        (self.root/"Türkçe"/"Kitaplar").mkdir(parents=True)
        self.db=m.catalog_state(self.base/"db")
        m.set_root(self.db,self.root)
    def mega_test_ready(self):
        make_epub(self.a/(self.a.name+".epub"),cover=True)
        cli=FakeMega();cfg=m.mega_connect(self.db,cli)
        self.assertTrue(cfg["connected"]);return cli
    def test_mega_ready_incremental_rename_archive_restore(self):
        cli=self.mega_test_ready()
        first=m.mega_run(self.db,cli=cli)
        self.assertEqual(first["confirmed"],1);self.assertEqual(len(cli.puts),1)
        self.assertEqual(len(cli.puts[0]),6)
        self.assertFalse(any(".opf" in n for n in cli.puts[0]))
        self.assertEqual(m.mega_run(self.db,cli=cli)["confirmed"],1)
        self.assertEqual(len(cli.puts),1)
        txt=self.a/(self.a.name+".txt");txt.write_text("changed description")
        second=m.mega_run(self.db,cli=cli);self.assertEqual(second["confirmed"],1)
        self.assertEqual(cli.puts[-1],[txt.name])
        self.assertTrue(any("/Previous versions/" in k and k.endswith(txt.name) for k in cli.nodes))
        dest=self.a.with_name("Renamed - Author")
        self.a.rename(dest)
        for f in dest.iterdir():
            if f.is_file() and f.name.startswith(self.a.name):f.rename(dest/(dest.name+f.suffix))
        third=m.mega_run(self.db,cli=cli)
        self.assertEqual(third["confirmed"],1,third)
        self.assertEqual(len(cli.puts),2)
        self.assertTrue(any(k.endswith("/Renamed - Author") for k in cli.nodes))
        import shutil
        shutil.rmtree(dest)
        m.mega_run(self.db,cli=cli)
        with self.db:self.db.execute("UPDATE mega_books SET missing=?",(int(time.time())-121,))
        archived=m.mega_run(self.db,cli=cli)
        self.assertEqual(archived["archived"],1,archived)
        self.assertTrue(any("/Deleted books/" in k for k in cli.nodes))
        m.mega_restore(self.db,archived["restore"][0]["key"],cli)
        self.assertEqual((dest/(dest.name+".txt")).read_text(),"changed description")
        with self.assertRaises(m.ManagerError):m.mega_restore(self.db,m.mega_status(self.db)["restore"][0]["key"],cli)
    def test_mega_quota_pause_and_account_guard(self):
        cli=self.mega_test_ready();cli.limit=10
        result=m.mega_run(self.db,cli=cli);self.assertEqual(result["runError"],m.MEGA_QUOTA)
        self.assertEqual(cli.puts,[])
        cli.limit=10**9;m.dispatch(self.db,{"action":"mega_pause"})
        self.assertEqual(m.mega_run(self.db,cli=cli)["confirmed"],0)
        m.mega_connect(self.db,cli);cli.account_id="different"
        with self.assertRaises(m.ManagerError):m.mega_run(self.db,cli=cli)
        self.assertEqual(cli.puts,[])
    def test_mega_unconfirmed_transfer_never_repeated(self):
        cli=self.mega_test_ready();cli.fail_put=True
        result=m.mega_run(self.db,cli=cli)
        self.assertEqual(result["confirmed"],0);self.assertEqual(len(result["errors"]),1)
        self.assertEqual(result["errors"][0]["error"],m.MEGA_REVIEW)
        cli.fail_put=False;m.mega_run(self.db,cli=cli)
        self.assertEqual(len(cli.puts),1)
    def test_mega_problem_names_preserve_local_and_restore(self):
        cli=self.mega_test_ready()
        folder=self.a.with_name("Is this a book?! - Müəllif\u00a0")
        self.a.rename(folder)
        for f in list(folder.iterdir()):
            if f.is_file():f.rename(folder/(folder.name+f.suffix))
        result=m.mega_run(self.db,cli=cli)
        self.assertEqual(result["confirmed"],1,result)
        self.assertFalse(result["errors"])
        self.assertTrue(folder.exists())
        remote=m.mega_cloud_name(folder.name)
        self.assertIn("%3F",remote);self.assertIn("%C2%A0",remote)
        self.assertTrue(any(k.endswith("/"+remote) for k in cli.nodes))
        self.assertTrue(all("?" not in n for n in cli.puts[-1]))
        originals={p.name:p.read_bytes() for p in folder.iterdir() if p.is_file() and p.suffix!=".opf"}
        import shutil
        shutil.rmtree(folder)
        m.mega_restore(self.db,result["restore"][0]["key"],cli)
        self.assertEqual({p.name:p.read_bytes() for p in folder.iterdir()},originals)
        self.assertEqual(m.mega_run(self.db,cli=cli)["confirmed"],1)
        self.assertEqual(len(cli.puts),1)
    def test_mega_retry_verifies_committed_and_missing_files(self):
        cli=self.mega_test_ready();cli.fail_put=True
        m.mega_run(self.db,cli=cli)
        cli.fail_put=False
        with patch.object(cli,"idle",return_value=False):
            pending=m.mega_run(self.db,cli=cli,retry=True)
            self.assertEqual(pending["confirmed"],0);self.assertEqual(len(cli.puts),1)
        first=m.mega_run(self.db,cli=cli,retry=True)
        self.assertEqual(first["confirmed"],1,first);self.assertFalse(first["errors"]);self.assertEqual(len(cli.puts),1)
        with self.db:self.db.execute("UPDATE mega_books SET state='blocked',error=?",(m.MEGA_REVIEW,))
        name=self.a.name+".txt";remote=next(k for k in cli.nodes if k.endswith("/"+name))
        del cli.nodes[remote]
        retry=m.mega_run(self.db,cli=cli,retry=True)
        self.assertEqual(retry["confirmed"],1,retry);self.assertFalse(retry["errors"])
        self.assertEqual(cli.puts[-1],[name]);self.assertEqual(len(cli.puts),2)
    def test_mega_retry_does_not_accept_remote_wrong_content(self):
        cli=self.mega_test_ready();cli.fail_put=True;m.mega_run(self.db,cli=cli);cli.fail_put=False
        remote=next(k for k in cli.nodes if k.endswith(".txt"))
        cli.nodes[remote]["data"]=b"x"*cli.nodes[remote]["size"]
        result=m.mega_run(self.db,cli=cli,retry=True)
        self.assertEqual(result["confirmed"],0);self.assertEqual(len(result["errors"]),1);self.assertEqual(len(cli.puts),1)
    def test_mega_locked_files_retry_and_preserve_verified_books(self):
        cli=self.mega_test_ready();lock=self.a/"~$edit.docx";lock.write_text("lock")
        result=m.mega_run(self.db,cli=cli);self.assertEqual(result["confirmed"],0);self.assertEqual(len(result["errors"]),1)
        lock.unlink()
        retry=m.mega_run(self.db,cli=cli,retry=True)
        self.assertEqual(retry["confirmed"],1);self.assertFalse(retry["errors"]);self.assertEqual(retry["pending"],0)
        self.assertEqual(m.mega_run(self.db,cli=cli,retry=True)["runTotal"],0)
        self.assertEqual(len(cli.puts),1)
    def test_mega_additional_word_retry_update_restore(self):
        cli=self.mega_test_ready()
        primary=self.a/(self.a.name+".docx")
        original=primary.read_bytes()
        aux=self.a/(self.a.name+" (ocr_sehvleri).docx");make_docx(aux)
        auxiliary=aux.read_bytes()
        lock=self.a/"~$open.docx";lock.write_text("lock")
        first=m.mega_run(self.db,cli=cli)
        self.assertEqual(first["confirmed"],0)
        self.assertIn(lock.name,first["errors"][0]["error"])
        lock.unlink()
        b=self.find()
        self.assertTrue(b["ready"])
        self.assertFalse(any(d["kind"]=="docx" for d in b["diagnostics"]))
        self.assertEqual(b["files"]["docx"]["name"],primary.name)
        self.assertEqual([x["name"] for x in b["additionalWordFiles"]],[aux.name])
        opened=Path(m.dispatch(self.db,{"action":"open_aux_word","path":b["path"],"name":aux.name})["openPath"])
        # macOS often spells temporary directories as /var/... or /private/var/....
        # Verify file identity rather than the lexical spelling of its path.
        self.assertTrue(opened.samefile(aux))
        alias=self.base/"test-library-alias"
        alias.symlink_to(self.root.resolve(),target_is_directory=True)
        self.assertTrue(opened.samefile(alias/b["path"]/aux.name))
        alias.unlink()
        self.assertEqual(m.publish_files(self.db,self.root,self.a,b)[1]["docx"],primary)
        self.assertEqual(m.word_audit_item(self.a)["name"],primary.name)
        self.assertIn(aux,m.archive_selection(self.root,[b["path"]],["docx"]))
        retry=m.mega_run(self.db,cli=cli,retry=True)
        self.assertEqual(retry["confirmed"],1,retry)
        self.assertFalse(retry["errors"])
        self.assertEqual(len(cli.puts[0]),7)
        self.assertIn(aux.name,cli.puts[0])
        self.assertEqual(primary.read_bytes(),original)
        self.assertEqual(aux.read_bytes(),auxiliary)
        self.assertEqual(m.mega_run(self.db,cli=cli)["confirmed"],1)
        self.assertEqual(len(cli.puts),1)
        aux.write_bytes(auxiliary+b"changed")
        self.assertEqual(m.mega_run(self.db,cli=cli)["confirmed"],1)
        self.assertEqual(cli.puts[-1],[aux.name])
        changed=aux.read_bytes()
        import shutil
        shutil.rmtree(self.a)
        m.mega_restore(self.db,m.mega_status(self.db)["restore"][0]["key"],cli)
        self.assertEqual(primary.read_bytes(),original)
        self.assertEqual(aux.read_bytes(),changed)

    def test_additional_word_preserved_by_renaming_and_autofix(self):
        primary=self.a/(self.a.name+".docx")
        aux=self.a/"OCR notes.docx";make_docx(aux)
        content=aux.read_bytes()
        self.assertEqual(m.correction_plan(self.root,[str(self.a.relative_to(self.root))],"name")[0],[])
        self.assertFalse(any(p["src"]==aux.name for p in (m.auto_fix_book_plan(self.a) or {}).get("moves",[])))
        dest=m.rename_book(self.a,"Updated","Author")
        self.assertEqual((dest/aux.name).read_bytes(),content)
        self.assertEqual(m.selected_file(dest,"docx").name,dest.name+".docx")
        self.assertEqual([p.name for p in m.additional_word_paths(dest)],[aux.name])
        (dest/(dest.name+".doc")).write_bytes(b"ambiguous")
        self.assertEqual(m.additional_word_paths(dest),[])
        self.assertEqual(m.word_audit_item(dest)["state"],"review")

    def test_mega_service_timeout_stops_batch_preserves_pending(self):
        cli=self.mega_test_ready();put=cli.put
        def hang(*args):
            put(*args);raise m.MegaUnavailable(m.MEGA_OFFLINE)
        cli.put=hang
        result=m.mega_run(self.db,cli=cli)
        self.assertEqual(result["runError"],m.MEGA_OFFLINE);self.assertEqual(result["pending"],1);self.assertFalse(result["lastSync"])
        cli.put=put
        self.assertEqual(m.mega_run(self.db,cli=cli,retry=True)["confirmed"],1);self.assertEqual(len(cli.puts),1)
    def test_mega_cli_retries_read_only_not_uncertain_put(self):
        cli=m.MegaCLI.__new__(m.MegaCLI);cli.directory=Path("/tmp")
        failed=m.subprocess.CompletedProcess([],1,b"",b"Server seems irresponsive")
        success=m.subprocess.CompletedProcess([],0,b"ok",b"")
        with patch.object(m.subprocess,"run",side_effect=[failed,success]) as run,patch.object(m.time,"sleep"):
            self.assertEqual(cli.call("ls","/"),"ok");self.assertEqual(run.call_count,2)
        with patch.object(m.subprocess,"run",return_value=failed) as run:
            with self.assertRaises(m.MegaUnavailable):cli.call("put","somefile","H:12345678")
            self.assertEqual(run.call_count,1)
    def test_mega_missing_root_and_external_cloud_change(self):
        cli=self.mega_test_ready();m.mega_run(self.db,cli=cli)
        cloud=m.mega_status(self.db)["remote"]
        cli.add(cloud+"/Library/"+str(self.a.relative_to(self.root))+"/unexpected.txt",b"other")
        (self.a/(self.a.name+".txt")).write_text("new")
        result=m.mega_run(self.db,cli=cli)
        self.assertEqual(result["confirmed"],0);self.assertEqual(len(cli.puts),1)
        self.root.rename(self.base/"Moved")
        with self.assertRaises(m.ManagerError):m.mega_run(self.db,cli=cli)
        self.assertTrue(any(k.endswith("unexpected.txt") for k in cli.nodes))
    def test_mega_cli_quota_and_listing_parsers(self):
        self.assertEqual(m.mega_quota("USED STORAGE: 100 0.5% of 20000")["free"],19900)
        raw="FLAGS VERS SIZE DATE NAME\nd--- - - 20261219120203 Folder <H:01234567>\n---- 1 42 20261219120203 Book.pdf <H:abcdefgh>\n"
        self.assertEqual(m.mega_parse_listing(raw)["Book.pdf"]["size"],42)
        current="FLAGS VERS SIZE DATE HANDLE NAME\nd--- - - 20261219120203 H:01234567 Folder\n---- 1 42 20261219120203 H:abcdefgh Book.pdf\n"
        self.assertEqual(m.mega_parse_listing(current),m.mega_parse_listing(raw))
        with self.assertRaises(m.ManagerError):m.mega_parse_listing(raw+raw)
        with self.assertRaises(m.ManagerError):m.mega_quota("unknown")
    def test_mega_listing_handle_path_heading_and_empty(self):
        # Real output structure from a macOS MEGAcmd handle listing.
        heading="/Book Workflow Manager-0123456789ab:"
        header="FLAGS VERS            SIZE              DATE          HANDLE NAME"
        empty=heading+"\n"+header+"\n"
        self.assertEqual(m.mega_parse_listing(empty),{})
        entries=header+"\n"+"d---    -               - 20270101083221 H:01234567 Library\n"+"----    1            1024 20270101083221 H:abcdefgh Sample book.pdf\n"
        self.assertEqual(m.mega_parse_listing(heading+"\n"+entries)["Library"]["handle"],"H:01234567")
        self.assertEqual(m.mega_parse_listing(header+"\n"+heading+"\n"),{})
        for invalid in ("",heading,empty+"unknown status\n",empty+empty,entries+"/other:\n", "not a listing\n"+header):
            with self.subTest(invalid=invalid):
                with self.assertRaises(m.ManagerError):m.mega_parse_listing(invalid)
        cli=m.MegaCLI.__new__(m.MegaCLI)
        with patch.object(cli,"call",return_value=empty) as call:
            self.assertEqual(cli.listing("H:01234567"),{})
            call.assert_called_once_with("ls","-l","--show-handles","--time-format=%Y%m%d%H%M%S","H:01234567")
    def tearDown(self):self.db.close();self.tmp.cleanup()
    def find(self,folder=None):
        folder=folder or self.a
        return next(b for b in m.scan(self.db)["books"] if unicodedata.normalize("NFC",b["path"])==unicodedata.normalize("NFC",str(folder.relative_to(self.root))))
    def test_setup_existing_readonly_and_partial(self):
        original=sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*"))
        before=dict(self.db.execute("SELECT key,value FROM settings"))
        result=m.dispatch(self.db,{"action":"setup_inspect","source":str(self.root)})
        sys.path.insert(0,str(p.parent))
        try:self.assertEqual(m.localized_result(result,"en")["recognizedBooks"],2)
        finally:sys.path.pop(0)
        self.assertTrue(result["compatible"]);self.assertEqual(result["recognizedBooks"],2)
        self.assertEqual(before,dict(self.db.execute("SELECT key,value FROM settings")))
        self.assertEqual(original,sorted(str(p.relative_to(self.root)) for p in self.root.rglob("*")))
        self.assertFalse(m.scan(self.db)["setupNeeded"])
        extra=self.root/"loose.pdf";extra.write_bytes(b"loose")
        result=m.setup_inspect(str(self.root));self.assertTrue(result["partial"])
        args={"mode":"existing","source":str(self.root),"formats":["pdf"]}
        with self.assertRaises(m.ManagerError):m.setup_apply(self.db,args)
        self.assertEqual(before,dict(self.db.execute("SELECT key,value FROM settings")))
        args["acceptPartial"]=True;m.setup_apply(self.db,args)
        self.assertEqual(extra.read_bytes(),b"loose")
        self.assertEqual(m.scan(self.db)["requiredFormats"],["pdf"])
    def test_setup_new_and_skip(self):
        db=m.catalog_state(self.base/"newdb");folder=self.base/"New Library";folder.mkdir()
        try:
            self.assertTrue(m.scan(db)["setupNeeded"])
            m.dispatch(db,{"action":"setup_skip"});self.assertFalse(m.scan(db)["setupNeeded"])
            self.assertFalse(m.scan(db)["root"])
            args={"mode":"new","source":str(folder),"formats":["pdf"],"language":"English","category":"General"}
            bad=folder/"my-file.pdf";bad.write_bytes(b"data")
            with self.assertRaises(m.ManagerError):m.setup_apply(db,args)
            self.assertFalse(m.scan(db)["root"]);self.assertEqual(bad.read_bytes(),b"data");bad.unlink()
            with self.assertRaises(m.ManagerError):m.setup_apply(db,{**args,"category":"../bad"})
            self.assertEqual(list(folder.iterdir()),[])
            m.setup_apply(db,args);self.assertTrue((folder/"English"/"General").is_dir())
            self.assertEqual(m.scan(db)["requiredFormats"],["pdf"])
            self.assertFalse(m.scan(db)["setupNeeded"])
        finally:db.close()
    def test_setup_wrong_depth_and_custom_formats(self):
        root=self.base/"Wrong";(root/"English"/"History"/"books"/"Book").mkdir(parents=True)
        (root/"English"/"History"/"books"/"Book"/"a.pdf").write_bytes(b"a")
        self.assertFalse(m.setup_inspect(str(root))["compatible"])
        p=root/"English"/"History"/"New Book";p.mkdir();(p/"a.mobi").write_bytes(b"mobi")
        r=m.setup_inspect(str(root),["mobi"]);self.assertTrue(r["compatible"]);self.assertEqual(r["recognizedBooks"],1)
        (root/"English"/"History"/"link").symlink_to(self.a,target_is_directory=True)
        self.assertEqual(m.setup_inspect(str(root),["mobi"])["recognizedBooks"],1)
    def test_setup_supabase_probe_is_readonly(self):
        import contextlib
        state=dict(self.db.execute("SELECT key,value FROM settings"))
        class Opener:
            def __init__(self,rows):self.rows=rows
            def open(self,req,timeout):
                self.req=req;return contextlib.closing(io.BytesIO(json.dumps(self.rows).encode()))
        args={"url":"https://project.supabase.co","key":"sb_publishable_example","view":"published_books"}
        op=Opener([{"id":"a","title":"Book","author":"","language":"en"}])
        with patch.object(m.urllib.request,"build_opener",return_value=op):
            self.assertTrue(m.sync_probe(self.db,args)["hasBooks"])
        self.assertEqual(op.req.method,"GET");self.assertIn("limit=1",op.req.full_url)
        self.assertEqual(state,dict(self.db.execute("SELECT key,value FROM settings")))
        with patch.object(m.urllib.request,"build_opener",return_value=Opener([])):
            self.assertFalse(m.sync_probe(self.db,args)["hasBooks"])
        with patch.object(m.urllib.request,"build_opener",return_value=Opener([{"id":"a"}])):
            with self.assertRaises(m.ManagerError):m.sync_probe(self.db,args)
        self.assertEqual(state,dict(self.db.execute("SELECT key,value FROM settings")))

    def test_mockup_template_and_safe_creation(self):
        template=self.base/"Template.psd";make_mockup_psd(template);original=template.read_bytes()
        self.assertFalse(m.mockup_settings(self.db)["configured"])
        config=m.import_mockup_template(self.db,str(template))
        self.assertEqual((config["width"],config["height"]),(64,64))
        self.assertEqual(template.read_bytes(),original)
        spec=json.loads(m.mockup_path(self.db).read_text())
        self.assertEqual(set(spec["layers"]),{"background","shadow","cover","highlights"})
        cover=spec["layers"]["cover"]
        self.assertEqual((cover["x"],cover["y"],cover["width"],cover["height"]),(12,10,40,44))
        self.assertEqual(spec["shadowBlend"],"lbrn")
        bad=self.base/"Invalid.psd";bad.write_bytes(b"not a PSD")
        with self.assertRaises(m.ManagerError):m.import_mockup_template(self.db,str(bad))
        self.assertEqual(json.loads(m.mockup_path(self.db).read_text()),spec)
        jpg=self.b/(self.b.name+".jpg");png=self.b/(self.b.name+".png")
        initial=jpg.read_bytes()
        with patch.object(m,"render_mockup",side_effect=lambda template,src,out:out.write_bytes(m.extracted_png(63,64,bytes([0,0,0,255])*(63*64)))):
            with self.assertRaises(m.ManagerError):m.create_mockup(self.db,self.b)
        self.assertFalse(png.exists())
        self.assertFalse(list(self.b.glob(".bookworkflow-mockup-*")))
        output=m.extracted_png(64,64,bytes([100,100,100,255])*(64*64))
        with patch.object(m,"render_mockup",side_effect=lambda template,src,out:out.write_bytes(output)):
            self.assertEqual(m.create_mockup(self.db,self.b)["name"],png.name)
            with self.assertRaises(m.ManagerError):m.create_mockup(self.db,self.b)
        self.assertEqual(png.read_bytes(),output);self.assertEqual(jpg.read_bytes(),initial)
        self.assertFalse(list(self.b.glob(".bookworkflow-mockup-*")))

    def test_mockup_edit_preview_and_replace(self):
        template=self.base/"Template.psd";make_mockup_psd(template);m.import_mockup_template(self.db,str(template))
        jpg=self.b/(self.b.name+".jpg");png=self.b/(self.b.name+".png")
        initial=jpg.read_bytes()
        old=m.extracted_png(64,64,bytes([100,100,100,255])*(64*64));png.write_bytes(old)
        new=m.extracted_png(64,64,bytes([110,120,130,255])*(64*64))
        state=m.mockup_edit_state(self.db,self.b)
        self.assertEqual(state["placement"],m.MOCKUP_PLACEMENT)
        self.assertAlmostEqual(state["face"]["width"],40/64)
        placement={"mode":"fit","width":95,"height":90,"x":5,"y":-4}
        args={"token":state["token"],"placement":placement}
        def renderer(template,src,out,params):
            self.assertEqual(params,placement);out.write_bytes(new)
        with patch.object(m,"render_mockup",side_effect=renderer):
            r=m.preview_mockup_edit(self.db,self.b,args)
            self.assertTrue(r["data"].startswith("data:image/png;base64,"))
            self.assertEqual(png.read_bytes(),old)
            self.assertFalse(list(self.b.glob(".bookworkflow-mockup-backup-*")))
            m.replace_mockup(self.db,self.b,args)
            with self.assertRaises(m.ManagerError):m.replace_mockup(self.db,self.b,args)
        self.assertEqual(jpg.read_bytes(),initial);self.assertEqual(png.read_bytes(),new)
        backups=list(self.b.glob(".bookworkflow-mockup-backup-*"))
        self.assertEqual(len(backups),1);self.assertEqual(backups[0].read_bytes(),old)
        self.assertEqual(m.mockup_edit_state(self.db,self.b)["placement"],placement)
        state=m.mockup_edit_state(self.db,self.b)
        args["token"]=state["token"]
        with patch.object(m,"render_mockup",side_effect=lambda t,s,o,p:o.write_bytes(m.extracted_png(63,64,bytes([0,0,0,255])*(63*64)))):
            with self.assertRaises(m.ManagerError):m.replace_mockup(self.db,self.b,args)
        self.assertEqual(png.read_bytes(),new);self.assertEqual(len(list(self.b.glob(".bookworkflow-mockup-backup-*"))),1)
        # A changed PNG after opening the editor must not be overwritten.
        png.write_bytes(old)
        with self.assertRaises(m.ManagerError):m.replace_mockup(self.db,self.b,args)
        self.assertEqual(png.read_bytes(),old)

    def test_mockup_placement_validation(self):
        for k,v in (("width",49),("height",201),("x",51),("y",-51),("mode","unknown"),("width",True),("height",100.5)):
            with self.assertRaises(m.ManagerError):m.mockup_placement(dict(m.MOCKUP_PLACEMENT,**{k:v}))

    @unittest.skipUnless(os.environ.get("BWM_TEST_NATIVE_MOCKUP")=="1","Native macOS rendering test")
    def test_native_mockup_render(self):
        template=self.base/"Template.psd";make_mockup_psd(template)
        m.import_mockup_template(self.db,str(template))
        m.create_mockup(self.db,self.b)
        png=self.b/(self.b.name+".png")
        self.assertEqual(struct.unpack(">II",png.read_bytes()[16:24]),(64,64))
        original=png.read_bytes()
        state=m.mockup_edit_state(self.db,self.b)
        args={"token":state["token"],"placement":{"mode":"fit","width":80,"height":82,"x":2,"y":-5}}
        self.assertTrue(m.preview_mockup_edit(self.db,self.b,args)["data"].startswith("data:image/png;base64,"))
        self.assertEqual(png.read_bytes(),original)
        m.replace_mockup(self.db,self.b,args)
        self.assertEqual(struct.unpack(">II",png.read_bytes()[16:24]),(64,64))
        self.assertEqual(m.mockup_edit_state(self.db,self.b)["placement"],args["placement"])
        self.assertEqual(next(self.b.glob(".bookworkflow-mockup-backup-*")).read_bytes(),original)

    def test_readiness_history_and_manual_publication(self):
        import os
        epub=self.a/(self.a.name+".epub");jpg=self.a/(self.a.name+".jpg")
        m.embed_cover(epub,jpg)
        # Existing completed books retain a historical estimate on first scan.
        for f in self.a.iterdir():
            if f.is_file():os.utime(f,(1600000000,1600000000))
        os.utime(self.a,(1600000000,1600000000))
        old=self.find()
        self.assertTrue(old["readyAtEstimated"]);self.assertTrue(old["readyAt"].startswith("2020-"))
        self.assertEqual(self.find()["readyAt"],old["readyAt"])
        path=str(self.b.relative_to(self.root))
        with self.assertRaises(m.ManagerError):m.dispatch(self.db,{"action":"manual_publication","path":path,"published":True})
        (self.b/(self.b.name+".png")).write_bytes(PNG)
        (self.b/(self.b.name+".txt")).write_text("Description")
        m.embed_cover(self.b/(self.b.name+".epub"),self.b/(self.b.name+".jpg"))
        with patch.object(m,"now",return_value="2026-12-24T12:00:00+00:00"):
            recent=self.find(self.b)
        self.assertTrue(recent["ready"]);self.assertFalse(recent["readyAtEstimated"])
        self.assertEqual(recent["readyAt"],"2026-12-24T12:00:00+00:00")
        m.dispatch(self.db,{"action":"manual_publication","path":path,"published":True})
        marked=self.find(self.b);self.assertTrue(marked["manualPublicationAt"])
        self.assertEqual(marked["online"]["status"],"unknown")
        new=self.b.with_name("Renamed - Author");self.b.rename(new)
        self.assertEqual(self.find(new)["readyAt"],recent["readyAt"])
        self.assertEqual(self.find(new)["manualPublicationAt"],marked["manualPublicationAt"])
        m.dispatch(self.db,{"action":"manual_publication","path":str(new.relative_to(self.root)),"published":False})
        self.assertFalse(self.find(new)["manualPublicationAt"])
        new_dir=self.root/"English"/"Literature"/"New - Author";populate(new_dir)
        m.embed_cover(new_dir/(new_dir.name+".epub"),new_dir/(new_dir.name+".jpg"))
        self.assertFalse(self.find(new_dir)["readyAtEstimated"])

    def test_pdf_text_cache_warning_and_revision(self):
        rel=str(self.a.relative_to(self.root));pdf=self.a/(self.a.name+".pdf")
        self.assertEqual(self.find()["files"]["pdf"]["pdfTextCheck"]["status"],"pending")
        with patch.object(m,"extract_pdf_text_counts",return_value={"status":"readable","pages":100,"textPages":5}) as check:
            self.assertEqual(m.dispatch(self.db,{"action":"pdf_text_check","path":rel})["checked"],1)
            b=self.find();self.assertEqual(b["files"]["pdf"]["pdfTextCheck"]["textPages"],5)
            self.assertNotIn("pdf_text",[d["code"] for d in b["diagnostics"]])
            self.assertEqual(b["files"]["pdf"]["pdfTextCheck"]["status"],"readable")
            # The same revision is not read again by a normal background pass.
            m.dispatch(self.db,{"action":"pdf_text_check"})
            count=check.call_count
            m.dispatch(self.db,{"action":"pdf_text_check"})
            self.assertEqual(check.call_count,count)
        make_pdf(pdf,[b"BT /F1 18 Tf 50 750 Td (Different text) Tj ET"])
        self.assertEqual(self.find()["files"]["pdf"]["pdfTextCheck"]["status"],"pending")
        with patch.object(m,"extract_pdf_text_counts",return_value={"status":"readable","pages":1,"textPages":1}):
            m.dispatch(self.db,{"action":"pdf_text_check","path":rel})
        self.assertNotIn("pdf_text",[d["code"] for d in self.find()["diagnostics"]])
        self.assertEqual(m.classify_pdf_text({"status":"ok","pages":3,"textPages":0})["status"],"no_text")
        self.assertEqual(m.classify_pdf_text({"status":"ok","pages":3,"textPages":3})["status"],"readable")
        self.assertEqual(m.classify_pdf_text({"status":"ok","pages":3,"textPages":2})["status"],"readable")
        with patch.object(m,"extract_pdf_text_counts",return_value={"status":"no_text","pages":1,"textPages":0}):
            m.dispatch(self.db,{"action":"pdf_text_check","path":rel})
        self.assertIn("pdf_text",[d["code"] for d in self.find()["diagnostics"]])
        self.assertEqual(m.classify_pdf_text({"status":"restricted","pages":2,"textPages":0})["status"],"restricted")
        with self.assertRaises(ValueError):m.classify_pdf_text({"status":"ok","pages":1,"textPages":2})

    def test_pdf_text_checker_does_not_cache_changed_file(self):
        rel=str(self.a.relative_to(self.root));pdf=self.a/(self.a.name+".pdf")
        def changing(path):
            path.write_bytes(path.read_bytes()+b"\n% edit")
            return {"status":"readable","pages":1,"textPages":1}
        with patch.object(m,"extract_pdf_text_counts",side_effect=changing):
            self.assertEqual(m.dispatch(self.db,{"action":"pdf_text_check","path":rel})["checked"],0)
        self.assertEqual(self.find()["files"]["pdf"]["pdfTextCheck"]["status"],"pending")

    def test_pdf_text_pause_persists_and_resumes(self):
        rel=str(self.a.relative_to(self.root))
        m.dispatch(self.db,{"action":"pdf_text_pause","paused":True})
        self.assertTrue(m.scan(self.db)["pdfTextPaused"])
        with patch.object(m,"extract_pdf_text_counts",return_value={"status":"readable","pages":1,"textPages":1}) as check:
            self.assertEqual(m.dispatch(self.db,{"action":"pdf_text_check"})["checked"],0)
            check.assert_not_called()
            m.dispatch(self.db,{"action":"pdf_text_pause","paused":False})
            self.assertFalse(m.scan(self.db)["pdfTextPaused"])
            self.assertGreater(m.dispatch(self.db,{"action":"pdf_text_check"})["checked"],0)
            count=check.call_count
            m.dispatch(self.db,{"action":"pdf_text_check"})
            self.assertEqual(check.call_count,count)

    @unittest.skipUnless(os.environ.get("BWM_TEST_NATIVE_MOCKUP")=="1","Native macOS PDFKit test")
    def test_native_pdf_text_counts(self):
        pdf=self.a/(self.a.name+".pdf")
        stream=b"BT /F1 18 Tf 50 750 Td (Readable test paragraph) Tj ET"
        for streams,status,count in [([stream],"readable",1),([b""],"no_text",0),([stream,b""],"readable",1)]:
            make_pdf(pdf,streams)
            result=m.extract_pdf_text_counts(pdf)
            self.assertEqual(result,{"status":status,"pages":len(streams),"textPages":count})

    def test_epub_branding_after_cover_and_no_duplicate(self):
        epub=self.a/(self.a.name+".epub");jpg=self.a/(self.a.name+".jpg")
        site={**m.validate_branding({"enabled":True,"text":"Library & Books","url":"https://www.example.org","placement":"after_cover"}),"language":"az"}
        for version in ("2.0","3.0"):
            for cover in (False,True):
                make_epub(epub,cover=cover,version=version)
                original=epub.read_bytes()
                m.embed_cover(epub,jpg if not cover else None,site)
                for _ in range(2):m.embed_cover(epub,jpg,site)
                with zipfile.ZipFile(epub) as z:
                    opf,package,meta,manifest,spine=m.epub_package(z)
                    ids=[x.get("idref") for x in spine]
                    self.assertTrue(ids[0].startswith("bwm-cover-page"));self.assertEqual(ids[1:],["bwm-site-credit","text"])
                    self.assertEqual(z.namelist().count("OEBPS/bwm-site-credit.xhtml"),1)
                    self.assertEqual(z.read("OEBPS/chapter.xhtml"),CHAPTER)
                    root=m.ET.fromstring(z.read("OEBPS/bwm-site-credit.xhtml"))
                    self.assertIn("Library & Books","".join(root.itertext()))
                    self.assertIn("https://www.example.org",[a.get("href") for a in root.iter() if a.tag.endswith("}a")])
                self.assertNotEqual(epub.read_bytes(),original)

    def test_epub_branding_placements_and_idempotence(self):
        epub=self.a/(self.a.name+".epub");jpg=self.a/(self.a.name+".jpg")
        make_epub(epub)
        # Multiple text sections; no changes to the reading content itself.
        with zipfile.ZipFile(epub) as z:entries=[(i,z.read(i)) for i in z.infolist()]
        with zipfile.ZipFile(epub,"w") as z:
            for i,raw in entries:
                if i.filename=="OEBPS/content.opf":
                    raw=raw.replace(b"</manifest>",b'<item id="text2" href="chapter2.xhtml" media-type="application/xhtml+xml"/></manifest>').replace(b"</spine>",b'<itemref idref="text2"/></spine>')
                z.writestr(i,raw)
            z.writestr("OEBPS/chapter2.xhtml",CHAPTER)
        settings={"enabled":True,"text":"A & B <text>","url":"https://example.org/our-library?q=a&b=2","placement":"every_section","section":1}
        site={**m.validate_branding(settings),"language":"en"}
        m.embed_cover(epub,jpg,site);m.embed_cover(epub,jpg,site)
        with zipfile.ZipFile(epub) as z:
            for path in ("OEBPS/chapter.xhtml","OEBPS/chapter2.xhtml"):
                raw=z.read(path);self.assertEqual(raw.count(m.BRAND_START.encode()),1)
                self.assertEqual(m.edit_credit_footer(raw),CHAPTER)
                self.assertIn(b"A &amp; B &lt;text&gt;",raw)
            _,_,_,_,spine=m.epub_package(z);self.assertEqual(len(spine),3)
            self.assertNotIn(m.BRAND_START.encode(),z.read("OEBPS/bwm-cover.xhtml"))
        for placement,index in (("after_section",2),("end",3),("after_cover",1),("every_section",None)):
            m.embed_cover(epub,jpg,{**site,"placement":placement})
            with zipfile.ZipFile(epub) as z:
                _,_,_,_,spine=m.epub_package(z)
                ids=[r.get("idref") for r in spine]
                if index is not None:
                    self.assertEqual(ids[index],"bwm-site-credit")
                    self.assertEqual(z.read("OEBPS/chapter.xhtml"),CHAPTER)
                else:
                    self.assertNotIn("bwm-site-credit",ids)
                    self.assertEqual(z.read("OEBPS/chapter.xhtml").count(m.BRAND_START.encode()),1)
        before=epub.read_bytes()
        with self.assertRaises(m.ManagerError):m.embed_cover(epub,jpg,{**site,"placement":"after_section","section":4})
        self.assertEqual(epub.read_bytes(),before)

    def test_epub_branding_after_title_and_missing_title_fallback(self):
        epub=self.a/(self.a.name+".epub");jpg=self.a/(self.a.name+".jpg")
        site={**m.validate_branding({"enabled":True,"text":"My Library","placement":"after_title"}),"language":"en"}
        # No independently identifiable title page: safe and deterministic fallback.
        make_epub(epub)
        m.embed_cover(epub,jpg,site)
        with zipfile.ZipFile(epub) as z:
            _,_,_,_,spine=m.epub_package(z)
            self.assertEqual([r.get("idref") for r in spine][1:],["bwm-site-credit","text"])
        for version,marked in (("2.0",False),("3.0",True),("3.0",False)):
            make_epub(epub,version=version)
            with zipfile.ZipFile(epub) as z:entries=[(i,z.read(i)) for i in z.infolist()]
            title=b'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Title</title></head><body'+(b' epub:type="titlepage"' if marked else b'')+b'><h1>Test book</h1><p>Test author</p></body></html>'
            with zipfile.ZipFile(epub,"w") as z:
                for i,raw in entries:
                    if i.filename=="OEBPS/content.opf":
                        raw=raw.replace(b"</manifest>",b'<item id="t" href="front.xhtml" media-type="application/xhtml+xml"/></manifest>').replace(b"<spine>",b'<spine><itemref idref="t"/>')
                        if version.startswith("2"):
                            raw=raw.replace(b"</package>",b'<guide><reference type="title-page" href="front.xhtml" title="Title"/></guide></package>')
                    z.writestr(i,raw)
                z.writestr("OEBPS/front.xhtml",title)
            m.embed_cover(epub,jpg,site);m.embed_cover(epub,jpg,site)
            with zipfile.ZipFile(epub) as z:
                _,_,_,_,spine=m.epub_package(z)
                self.assertEqual([r.get("idref") for r in spine][1:],["t","bwm-site-credit","text"])
                self.assertEqual(z.read("OEBPS/front.xhtml"),title)
                self.assertEqual(z.read("OEBPS/chapter.xhtml"),CHAPTER)
                self.assertEqual(z.namelist().count("OEBPS/bwm-site-credit.xhtml"),1)

    def test_epub_branding_is_opt_in_independent_and_no_retroactive_changes(self):
        epub=self.a/(self.a.name+".epub");jpg=self.a/(self.a.name+".jpg")
        rel=str(self.a.relative_to(self.root))
        m.site_config(self.db,{"url":"https://www.islamiclibrary.net","name":"Islamic Library"})
        self.assertFalse(m.dispatch(self.db,{"action":"epub_branding_get"})["enabled"])
        m.dispatch(self.db,{"action":"embed_cover","path":rel})
        with zipfile.ZipFile(epub) as z:self.assertFalse(any("site-credit" in n for n in z.namelist()))
        before=epub.read_bytes()
        # Custom settings do not depend on the publication connection.
        m.dispatch(self.db,{"action":"disconnect_site"})
        m.dispatch(self.db,{"action":"epub_branding_save","branding":{"enabled":True,"text":"My own library","url":"https://www.example.org","placement":"after_cover","section":1}})
        self.assertEqual(epub.read_bytes(),before)
        self.assertTrue(self.find()["epubCheck"]["cover"]);self.assertTrue(m.scan(self.db)["epubBranding"])
        self.assertFalse(any("отметк" in d["message"] for d in self.find()["diagnostics"]))
        m.dispatch(self.db,{"action":"embed_cover","path":rel})
        self.assertTrue(any(b.read_bytes()==before for b in self.a.glob(".bookworkflow-cover-*.epub")))
        with zipfile.ZipFile(epub) as z:
            raw=z.read("OEBPS/bwm-site-credit.xhtml")
            self.assertIn(b"My own library",raw);self.assertIn(b"https://www.example.org",raw)
            self.assertNotIn(b"islamiclibrary.net",raw)
        with self.assertRaises(m.ManagerError):m.save_branding(self.db,{"enabled":True,"text":"test","url":"javascript:alert(1)"})
        self.assertEqual(m.branding_settings(self.db)["text"],"My own library")
        make_epub(epub,signed=True);before=epub.read_bytes()
        with self.assertRaises(m.ManagerError):m.dispatch(self.db,{"action":"embed_cover","path":rel})
        self.assertEqual(epub.read_bytes(),before)

    def test_manual_cover_replacement_backup_and_no_duplicate(self):
        epub=self.a/(self.a.name+".epub");jpg=self.a/(self.a.name+".jpg")
        m.embed_cover(epub,jpg)
        original=epub.read_bytes()
        with zipfile.ZipFile(epub) as z:package=z.read("OEBPS/content.opf")
        replacement=JPEG[:-2]+bytes.fromhex("fffe0006")+b"test"+JPEG[-2:]
        jpg.write_bytes(replacement)
        m.dispatch(self.db,{"action":"embed_cover","path":str(self.a.relative_to(self.root))})
        self.assertEqual(next(self.a.glob(".bookworkflow-cover-*.epub")).read_bytes(),original)
        with zipfile.ZipFile(epub) as z:
            self.assertEqual(z.read("OEBPS/chapter.xhtml"),CHAPTER)
            self.assertEqual(z.read("OEBPS/bwm-cover.jpg"),replacement)
            self.assertEqual(z.read("OEBPS/content.opf"),package)
            self.assertEqual(z.namelist().count("OEBPS/bwm-cover.xhtml"),1)
        current=epub.read_bytes()
        (self.a/"other.jpg").write_bytes(JPEG)
        with self.assertRaises(m.ManagerError):m.dispatch(self.db,{"action":"embed_cover","path":str(self.a.relative_to(self.root))})
        self.assertEqual(epub.read_bytes(),current)

    def test_safe_batch_auto_fix_and_backup(self):
        rel=str(self.a.relative_to(self.root));doc=self.a/(self.a.name+".docx");original=doc.read_bytes()
        doc.rename(self.a/"wrong.doc")
        epub=self.a/(self.a.name+".epub");original_epub=epub.read_bytes()
        plan=m.dispatch(self.db,{"action":"auto_fix_plan","paths":[rel],"code":"all"})
        self.assertEqual((plan["names"],plan["extensions"],plan["covers"]),(1,1,1))
        self.assertTrue((self.a/"wrong.doc").exists());self.assertEqual(epub.read_bytes(),original_epub)
        done=m.dispatch(self.db,{"action":"auto_fix_apply","jobs":plan["jobs"],"code":"all"})
        self.assertEqual(done,{"count":3,"failures":[]})
        self.assertEqual(doc.read_bytes(),original)
        self.assertTrue(m.epub_info(epub)["cover"])
        self.assertEqual(next(self.a.glob(".bookworkflow-cover-*.epub")).read_bytes(),original_epub)
        self.assertEqual(m.dispatch(self.db,{"action":"auto_fix_plan","paths":[rel],"code":"all"})["jobs"],[])
    def test_safe_batch_skips_stale_ambiguous_and_locked(self):
        rel=str(self.a.relative_to(self.root));doc=self.a/(self.a.name+".docx")
        doc.rename(self.a/"wrong.docx")
        plan=m.dispatch(self.db,{"action":"auto_fix_plan","paths":[rel],"code":"name"})
        self.assertEqual(plan["names"],1)
        make_docx(self.a/"second.docx")
        done=m.dispatch(self.db,{"action":"auto_fix_apply","jobs":plan["jobs"],"code":"name"})
        self.assertEqual(done["count"],0);self.assertTrue(done["failures"])
        self.assertTrue((self.a/"wrong.docx").exists());self.assertTrue((self.a/"second.docx").exists())
        self.assertEqual(m.dispatch(self.db,{"action":"auto_fix_plan","paths":[rel],"code":"name"})["jobs"],[])
        (self.a/"second.docx").unlink();(self.a/"~$lock.docx").write_bytes(b"lock")
        self.assertEqual(m.dispatch(self.db,{"action":"auto_fix_plan","paths":[rel],"code":"all"})["jobs"],[])
    def test_safe_cover_skips_signed_or_ambiguous(self):
        rel=str(self.a.relative_to(self.root));epub=self.a/(self.a.name+".epub")
        make_epub(epub,signed=True)
        self.assertEqual(m.dispatch(self.db,{"action":"auto_fix_plan","paths":[rel],"code":"cover"})["jobs"],[])
        make_epub(epub,cover=True)
        self.assertEqual(m.dispatch(self.db,{"action":"auto_fix_plan","paths":[rel],"code":"cover"})["jobs"],[])
    def test_create_pdf_preserves_word_and_existing_pdf(self):
        pdf=self.a/(self.a.name+".pdf");pdf.unlink();doc=self.a/(self.a.name+".docx");before=doc.read_bytes()
        def fake_conversion(staged,out,work):
            self.assertEqual(staged.suffix,".docx");self.assertEqual(staged.read_bytes(),before)
            make_pdf(out);return "Word"
        # The converter and native PDFKit executable are unavailable when running tests on Linux.
        with patch.object(m,"run_word_pdf",side_effect=fake_conversion), patch.object(m,"verify_created_pdf") as validator:
            result=m.dispatch(self.db,{"action":"create_pdf","path":str(self.a.relative_to(self.root))})
            self.assertEqual(result["engine"],"Word");validator.assert_called_once()
        self.assertEqual(doc.read_bytes(),before);self.assertTrue(pdf.exists())
        with self.assertRaises(m.ManagerError):m.create_pdf(self.a)
        self.assertEqual(doc.read_bytes(),before)
    def test_word_pdf_uses_private_word_cache_and_cleans_up(self):
        home=self.base/"MockHome"
        cache=home/"Library"/"Containers"/"com.microsoft.Word"/"Data"/"Library"/"Caches"
        cache.mkdir(parents=True)
        pdf=self.a/(self.a.name+".pdf");pdf.unlink()
        doc=self.a/(self.a.name+".docx");original=doc.read_bytes()
        other_cache=cache/"existing.txt";other_cache.write_bytes(b"unrelated")
        paths=[]
        def fake_osascript(argv,**kwargs):
            self.assertEqual(argv[0],"/usr/bin/osascript")
            a,b=Path(argv[3]),Path(argv[4])
            self.assertEqual(a.parent,b.parent)
            self.assertEqual(a.parent.parent,cache)
            self.assertTrue(a.parent.name.startswith("BookWorkflowManager-PDF-"))
            self.assertEqual(a.read_bytes(),original)
            self.assertEqual(argv[5],a.name)
            self.assertEqual(argv[6],a.stem)
            self.assertEqual(argv[7],b.name)
            self.assertEqual(a.stem,b.stem)
            self.assertIn("close document currentName saving no",argv[2])
            self.assertIn("return my closeOwned(ownedNames)",argv[2])
            self.assertNotIn("active document",argv[2])
            self.assertFalse(b.exists())
            paths.append(a.parent)
            make_pdf(b)
            return m.subprocess.CompletedProcess(argv,0,stdout=b"BWM_CLOSED\n")
        with patch.object(m,"find_word_application",return_value=Path("/Applications/Microsoft Word.app")), patch.object(m.Path,"home",return_value=home), patch.object(m.subprocess,"run",side_effect=fake_osascript), patch.object(m,"verify_created_pdf"):
            result=m.create_pdf(self.a)
        self.assertEqual(result["engine"],"Word")
        self.assertTrue(pdf.is_file());self.assertEqual(doc.read_bytes(),original)
        self.assertEqual(len(paths),1);self.assertFalse(paths[0].exists())
        self.assertEqual(other_cache.read_bytes(),b"unrelated")
        self.assertEqual(list(self.a.glob(".bookworkflow-pdf-*")),[])

    def test_word_pdf_cleans_up_on_failed_conversion(self):
        home=self.base/"MockHome"
        cache=home/"Library"/"Containers"/"com.microsoft.Word"/"Data"/"Library"/"Caches"
        cache.mkdir(parents=True)
        pdf=self.a/(self.a.name+".pdf");pdf.unlink()
        doc=self.a/(self.a.name+".docx");original=doc.read_bytes()
        calls=[]
        def failed_osascript(argv,**kwargs):
            calls.append(argv)
            if len(calls)==1:
                Path(argv[4]).write_bytes(b"partial")
                raise m.subprocess.CalledProcessError(1,argv)
            self.assertEqual(argv[3:],calls[0][5:])
            self.assertIn("return my closeOwned(argv)",argv[2])
            return m.subprocess.CompletedProcess(argv,0,stdout=b"BWM_CLOSED\n")
        with patch.object(m,"find_word_application",return_value=Path("/Applications/Microsoft Word.app")), patch.object(m.Path,"home",return_value=home), patch.object(m.subprocess,"run",side_effect=failed_osascript):
            with self.assertRaises(m.WordBatchStop):m.create_pdf(self.a)
        self.assertEqual(len(calls),2)
        self.assertFalse(pdf.exists());self.assertEqual(doc.read_bytes(),original)
        self.assertEqual(list(cache.iterdir()),[])
        self.assertEqual(list(self.a.glob(".bookworkflow-pdf-*")),[])

    def test_word_docx_save_as_reacquires_document_and_requires_close(self):
        home=self.base/"MockHome"
        cache=home/"Library"/"Containers"/"com.microsoft.Word"/"Data"/"Library"/"Caches"
        cache.mkdir(parents=True)
        doc=self.a/(self.a.name+".docx");make_cfb(doc);before=doc.read_bytes()
        calls=[]
        def fake_osascript(argv,**kwargs):
            calls.append(argv)
            staged=Path(argv[3]);output=Path(argv[4])
            self.assertEqual(staged.suffix,".doc")
            self.assertEqual(output.suffix,".docx")
            self.assertEqual(staged.stem,output.stem)
            self.assertEqual(argv[5:],[staged.name,staged.stem,output.name])
            self.assertIn("save as document currentName",argv[2])
            self.assertIn("set currentName to my findOwned(ownedNames)",argv[2])
            self.assertIn("close document currentName saving no",argv[2])
            self.assertIn('if currentName is "" then return "BWM_CLOSED"',argv[2])
            self.assertNotIn("active document",argv[2])
            self.assertEqual(staged.read_bytes(),before);make_docx(output)
            return m.subprocess.CompletedProcess(argv,0,stdout=b"BWM_CLOSED\n")
        with patch.object(m,"find_word_application",return_value=Path("/Applications/Microsoft Word.app")), patch.object(m.Path,"home",return_value=home), patch.object(m.subprocess,"run",side_effect=fake_osascript):
            self.assertTrue(m.convert_word(self.a))
        self.assertEqual(len(calls),1)
        self.assertEqual(m.word_audit_item(self.a)["state"],"ok")
        self.assertEqual(list(cache.iterdir()),[])
        self.assertEqual(list(self.a.glob(".bookworkflow-converted-*.doc"))[0].read_bytes(),before)

    def test_word_unconfirmed_close_blocks_conversion_and_batch(self):
        home=self.base/"MockHome"
        cache=home/"Library"/"Containers"/"com.microsoft.Word"/"Data"/"Library"/"Caches"
        cache.mkdir(parents=True)
        doc=self.a/(self.a.name+".docx");make_cfb(doc);before=doc.read_bytes()
        calls=[]
        def fake_osascript(argv,**kwargs):
            calls.append(argv)
            if len(calls)==1:
                make_docx(Path(argv[4]))
                return m.subprocess.CompletedProcess(argv,0,stdout=b"")
            self.assertEqual(argv[3:],calls[0][5:])
            raise m.subprocess.TimeoutExpired(argv,70)
        with patch.object(m,"find_word_application",return_value=Path("/Applications/Microsoft Word.app")), patch.object(m.Path,"home",return_value=home), patch.object(m.subprocess,"run",side_effect=fake_osascript):
            with self.assertRaises(m.WordBatchStop):m.convert_word(self.a)
        self.assertEqual(len(calls),2)
        self.assertEqual(doc.read_bytes(),before)
        self.assertFalse(list(self.a.glob(".bookworkflow-converted-*")))
        self.assertEqual(list(cache.iterdir()),[])

    def test_word_cache_rejects_missing_container_and_symlink(self):
        home=self.base/"MockHome";home.mkdir()
        with self.assertRaises(m.ManagerError):m.word_cache_directory(home)
        self.assertFalse((home/"Library").exists())
        cache=home/"Library"/"Containers"/"com.microsoft.Word"/"Data"/"Library"/"Caches"
        cache.parent.mkdir(parents=True)
        outside=self.base/"outside";outside.mkdir()
        cache.symlink_to(outside,target_is_directory=True)
        with self.assertRaises(m.ManagerError):m.word_cache_directory(home)
        self.assertEqual(list(outside.iterdir()),[])
        cache.unlink()
        self.assertEqual(m.word_cache_directory(home),cache)
        self.assertTrue(cache.is_dir())
    def test_create_pdf_legacy_doc_and_race(self):
        pdf=self.a/(self.a.name+".pdf");pdf.unlink();doc=self.a/(self.a.name+".docx")
        make_cfb(doc);before=doc.read_bytes()
        def fake_conversion(staged,out,work):
            self.assertEqual(staged.suffix,".doc");self.assertEqual(staged.read_bytes(),before)
            make_pdf(out);pdf.write_bytes(b"existing");return "Word"
        with patch.object(m,"run_word_pdf",side_effect=fake_conversion),patch.object(m,"verify_created_pdf"):
            with self.assertRaises(m.ManagerError):m.create_pdf(self.a)
        self.assertEqual(pdf.read_bytes(),b"existing");self.assertEqual(doc.read_bytes(),before)
    def test_create_pdf_legacy_doc_success(self):
        pdf=self.a/(self.a.name+".pdf");pdf.unlink();doc=self.a/(self.a.name+".docx");doc.unlink()
        doc=self.a/(self.a.name+".doc");make_cfb(doc);before=doc.read_bytes()
        def fake_conversion(staged,out,work):
            self.assertEqual(staged.suffix,".doc");make_pdf(out);return "Word"
        with patch.object(m,"run_word_pdf",side_effect=fake_conversion),patch.object(m,"verify_created_pdf"):
            m.create_pdf(self.a)
        self.assertTrue(pdf.exists());self.assertEqual(doc.read_bytes(),before)
    def test_create_pdf_failed_or_invalid(self):
        pdf=self.a/(self.a.name+".pdf");pdf.unlink();doc=self.a/(self.a.name+".docx");before=doc.read_bytes()
        def fake_conversion(staged,out,work):
            out.write_bytes(b"invalid");return "Word"
        with patch.object(m,"run_word_pdf",side_effect=fake_conversion):
            with self.assertRaises(m.ManagerError):m.create_pdf(self.a)
        self.assertFalse(pdf.exists());self.assertEqual(doc.read_bytes(),before)
        (self.a/"another.docx").write_bytes(before)
        with self.assertRaises(m.ManagerError):m.create_pdf(self.a)
    def test_create_pdf_rejects_untrusted_links_and_locked_source(self):
        pdf=self.a/(self.a.name+".pdf");pdf.unlink();doc=self.a/(self.a.name+".docx")
        with zipfile.ZipFile(doc,"a") as z:
            z.writestr("word/_rels/document.xml.rels",'<Relationships><Relationship TargetMode="External" Type="image" Target="missing.png"/></Relationships>')
        with self.assertRaises(m.ManagerError):m.create_pdf(self.a)
        make_docx(doc);(self.a/"~$file.docx").write_bytes(b"lock")
        with self.assertRaises(m.ManagerError):m.create_pdf(self.a)
    def test_scan_and_progress(self):
        s=m.scan(self.db)
        self.assertEqual(len(s["languages"]),4);self.assertEqual(len(s["books"]),2)
        a=self.find();self.assertEqual(a["languageCode"],"az");self.assertEqual(a["title"],"Ailə nümunəsi");self.assertEqual(unicodedata.normalize("NFC",a["author"]),"Nümunə Müəllif")
        self.assertEqual(a["present"],6);self.assertEqual(a["progress"],88);self.assertFalse(a["ready"]);self.assertEqual(self.find(self.b)["progress"],63)
        self.assertEqual(set(a["files"]),set(m.FORMATS))
        self.assertEqual(a["warnings"],["EPUB: В EPUB не обнаружена обозначенная обложка"])
        (self.b/"Тест - Автор.png").write_bytes(b"");self.assertEqual(self.find(self.b)["progress"],63)
    def test_automatic_validation_and_cache(self):
        pdf=self.a/(self.a.name+".pdf")
        pdf.write_bytes(b"\t\n\n"+pdf.read_bytes())
        a=self.find()
        self.assertEqual(a["files"]["pdf"]["issue"],"")
        with patch.object(m,"inspect_file",wraps=m.inspect_file) as validation:
            self.find()
            self.assertEqual(validation.call_count,0)
            pdf.write_bytes(b"wrong file")
            self.assertIn("Не обнаружен заголовок PDF",self.find()["files"]["pdf"]["issue"])
            self.assertEqual(validation.call_count,1)
        txt=self.a/(self.a.name+".txt")
        txt.write_text("  \n")
        self.assertIn("Описание пустое",self.find()["files"]["txt"]["issue"])
        txt.rename(self.a/"Different title.txt")
        self.assertIn("TXT: имя отличается от папки",self.find()["warnings"])
        (self.a/"Different title.txt").unlink()
        self.assertIn("TXT: обязательный файл отсутствует",self.find()["warnings"])
        self.assertEqual(self.find()["progress"],75)
        jpg=self.a/(self.a.name+".jpg")
        m.embed_cover(self.a/(self.a.name+".epub"),jpg)
        self.assertTrue(self.find()["epubCheck"]["cover"])
        self.assertFalse(any(w.startswith("EPUB:") for w in self.find()["warnings"]))
    def test_pdf_end_and_filename_case(self):
        pdf=self.a/(self.a.name+".pdf")
        pdf.write_bytes(b"%PDF-1.4\ntruncated")
        self.assertIn("Не найден завершающий маркер PDF",self.find()["files"]["pdf"]["issue"])
        jpg=self.a/(self.a.name+".jpg")
        jpg.rename(self.a/"temporary-name.jpg")
        (self.a/"temporary-name.jpg").rename(self.a/(self.a.name.upper()+".jpg"))
        self.assertFalse(self.find()["files"]["jpg"]["canonical"])
        # Check NFC-normalized path comparison.
        self.assertTrue(m.same_name("é",unicodedata.normalize("NFD","é")))
    def test_custom_formats_and_disconnect(self):
        m.dispatch(self.db,{"action":"required_formats","formats":["pdf","doc","epub","fb2"]})
        self.assertEqual(self.find()["progress"],67)
        (self.a/(self.a.name+".fb2")).write_text("test")
        self.assertEqual(self.find()["progress"],83)
        self.assertEqual(self.find()["total"],4)
        with self.assertRaises(m.ManagerError):
            m.dispatch(self.db,{"action":"required_formats","formats":["opf"]})
        m.put_setting(self.db,"sync_url","https://example.supabase.co")
        m.put_setting(self.db,"site_name","Example")
        self.db.commit()
        self.assertTrue(m.scan(self.db)["integration"]["connected"])
        m.dispatch(self.db,{"action":"disconnect_site"})
        self.assertFalse(m.scan(self.db)["integration"]["connected"])
        m.dispatch(self.db,{"action":"required_formats","formats":list(m.BASE_FORMATS)})
    def test_description(self):
        self.assertEqual(m.read_description(self.a)[0],"Описание тестовой книги.")
        name=m.save_desc(self.b,"Yeni təsvir — описание")
        self.assertEqual(name,self.b.name+".txt")
        self.assertEqual(m.read_description(self.b)[0],"Yeni təsvir — описание")
        self.assertEqual(self.find(self.b)["progress"],75)
        m.save_desc(self.b,"Новое описание")
        self.assertEqual(m.read_description(self.b)[0],"Новое описание")
    def test_rename_and_priority(self):
        before=self.find()
        m.dispatch(self.db,{"action":"priority","path":before["path"],"priority":"high"})
        target,changes=m.rename_plan(self.a,"Yeni kitab","Yeni müəllif")
        self.assertEqual(len(changes),6)
        new=m.rename_book(self.a,"Yeni kitab","Yeni müəllif")
        self.assertEqual(new,target);self.assertFalse(self.a.exists())
        self.assertTrue((new/(self.a.name+"_KC")).exists())
        self.assertTrue((new/(self.a.name+".opf")).exists())
        a=self.find(new);self.assertEqual(a["id"],before["id"]);self.assertEqual(a["priority"],"high");self.assertEqual(a["progress"],88)
        (new.parent/"Taken").mkdir()
        with self.assertRaises(m.ManagerError):m.rename_plan(new,"Taken","")
    def test_duplicates_and_ambiguity(self):
        clone=self.root/"Azərbaycan"/"Other"/self.a.name
        populate(clone)
        self.assertTrue(self.find()["duplicate"])
        (self.a/"copy.jpg").write_bytes(JPEG)
        b=self.find();self.assertTrue(b["warnings"]);self.assertEqual(b["progress"],88)
        with self.assertRaises(m.ManagerError):m.copy_ready(self.a,"jpg",self.a/"copy.jpg",True)
    def test_attach_and_create(self):
        p=self.base/"ready.png";p.write_bytes(PNG)
        m.copy_ready(self.b,"png",p)
        self.assertTrue(p.exists());self.assertTrue((self.b/(self.b.name+".png")).exists())
        with self.assertRaises(m.ManagerError):m.copy_ready(self.b,"png",p)
        r=m.dispatch(self.db,{"action":"create","language":"English","category":"Literature","title":"New","author":"Example"})
        self.assertEqual(self.find(self.root/r["path"])["progress"],13)
        with self.assertRaises(m.ManagerError):m.locate(self.root,"../bad/thing")
        with self.assertRaises(m.ManagerError):m.dispatch(self.db,{"action":"create","language":"English","category":"Literature","title":"bad/name"})
    def test_word_audit_convert_and_backup(self):
        word=self.a/(self.a.name+".docx")
        make_cfb(word)
        original=word.read_bytes()
        rel=str(self.a.relative_to(self.root))
        audit=m.word_audit(self.root,[rel])["items"][0]
        self.assertEqual((audit["state"],audit["actual"]),("convert","doc"))
        def fake_convert(staged,output,work):
            self.assertEqual(staged.suffix,".doc")
            self.assertEqual(staged.read_bytes(),original)
            make_docx(output)
        with patch.object(m,"run_word_docx",side_effect=fake_convert):
            self.assertTrue(m.convert_word(self.a,audit["stamp"]))
        self.assertEqual(m.word_audit_item(self.a)["state"],"ok")
        backups=list(self.a.glob(".bookworkflow-converted-*.doc"))
        self.assertEqual(len(backups),1)
        self.assertEqual(backups[0].read_bytes(),original)
        with self.assertRaises(m.ManagerError):m.convert_word(self.a,audit["stamp"])
        make_cfb(word)
        with patch.object(m,"run_word_docx",side_effect=lambda src,dst,work:dst.write_bytes(b"bad")):
            with self.assertRaises(m.ManagerError):m.convert_word(self.a)
        self.assertEqual(word.read_bytes(),original)
        (self.a/"~$open.docx").write_bytes(b"locked")
        self.assertEqual(m.word_audit_item(self.a)["state"],"review")
        with self.assertRaises(m.ManagerError):m.convert_word(self.a)

    def test_placeholder_authors_and_doc_equivalence(self):
        folder=self.a.parent/"Anonymous study";populate(folder)
        m.site_config(self.db,{"url":"https://www.example.org"})
        b=m.book_record(self.root,folder)
        class Site:
            def books(self,language):
                return [{"id":"anonymous","title":"Anonymous study","language":"az","authors":["Unknown author"],"category":folder.parent.name,"formats":{"pdf":"/book.pdf","doc":"/book.doc","epub":"/book.epub"},"coverImage":"/cover.png"}] if language=="az" else []
        m.api_sync(self.db,Site())
        row=self.find(folder)
        self.assertEqual(row["online"]["status"],"published")
        self.assertEqual(row["online"]["differences"],[])
        self.assertEqual(self.db.execute("SELECT online_id FROM book_state WHERE id=?",(b["id"],)).fetchone()[0],"anonymous")
        plan=m.online_reconcile(self.db,self.root,folder,row,{"onlineId":"anonymous"})
        self.assertEqual(plan["old"],plan["new"])
        self.assertEqual(m.effective_authors(["Unknown author","Author"]),["Unknown author","Author"])
        self.assertFalse(m.publication_verified(m.remote_details(Site().books("az")[0])))

    def test_similarity_and_ambiguous_remote_duplicates(self):
        self.assertTrue(m.possible_duplicate("İmam Musa Sədr","Imam Musa Sedr"))
        self.assertTrue(m.possible_duplicate("İmam Musa Sədr","İmam Musa Səd","Əbazəri",["Əbazəri"]))
        self.assertFalse(m.possible_duplicate("İmam Musa Sədr 1","İmam Musa Sədr 2","Əbazəri",["Əbazəri"]))
        with self.db:
            m.put_setting(self.db,"last_sync",m.now())
            self.db.execute("INSERT INTO online_books VALUES(?,?,?,?)",("a","Aile numunesi","Nümunə Müəllif","az"))
        self.assertEqual(self.find()["online"]["status"],"review")
        with self.db:self.db.execute("INSERT INTO online_books VALUES(?,?,?,?)",("b","Ailə nümunəsi","Nümunə Müəllif","az"))
        self.assertEqual(self.find()["online"]["status"],"review")
        self.assertEqual(len(self.find()["online"]["candidates"]),2)

    def test_publication_rejects_similar_title_in_fresh_catalog(self):
        fake,args,rid=self.publication_fixture()
        with patch.object(m,"SiteAPI",return_value=fake),patch.object(fake,"books",return_value=[{"id":"existing","title":"Aile numunesi","language":"az","authors":["Nümunə Müəllif"]}]):
            with self.assertRaises(m.ManagerError):m.publication_run(self.db,args)
        self.assertFalse(any(path=="/api/books" for path,_ in fake.calls))
        self.assertFalse(self.db.execute("SELECT * FROM publication").fetchall())

    def test_site_word_read_only_inspects_actual_format(self):
        m.site_config(self.db,{"url":"https://www.example.org"})
        b=self.find()
        url="/api/storage/r2/books/id/book.docx"
        class Site:
            def books(self,language):
                return [{"id":"book","title":b["title"],"language":"az","authors":[b["author"]],"formats":{"doc":url}}] if language=="az" else []
        m.api_sync(self.db,Site())
        path=self.base/"example.doc";make_cfb(path)
        class Response(io.BytesIO):pass
        class Opener:
            def open(self,request,timeout):
                self_request=request
                assert self_request.get_method()=="GET"
                assert not self_request.get_header("Cookie")
                return Response(path.read_bytes())
        with patch.object(m.urllib.request,"build_opener",return_value=Opener()):
            result=m.check_site_word(self.db,self.find())
        self.assertEqual((result["actual"],result["extension"]),("doc",".docx"))
        url="https://untrusted.example/book.docx"
        m.api_sync(self.db,Site())
        with self.assertRaises(m.ManagerError):m.check_site_word(self.db,self.find())

    def test_word_detection_and_bulk_extension(self):
        p=self.a/(self.a.name+".docx")
        make_cfb(p,theme=True)
        self.assertTrue(zipfile.is_zipfile(p))
        r=self.find()
        self.assertEqual(r["files"]["docx"]["actualFormat"],"doc")
        self.assertEqual(r["files"]["docx"]["severity"],"warning")
        self.assertTrue(any(d["code"]=="extension" for d in r["diagnostics"]))
        before=p.read_bytes()
        plan=m.dispatch(self.db,{"action":"correction_plan","paths":[r["path"]],"code":"extension"})
        self.assertEqual(plan["count"],1)
        m.dispatch(self.db,{"action":"correct_files","paths":[r["path"]],"code":"extension"})
        self.assertFalse(p.exists());self.assertEqual(p.with_suffix(".doc").read_bytes(),before)
        self.assertEqual(self.find()["files"]["docx"]["issue"],"")
        make_cfb(p.with_suffix(".doc"),("EncryptionInfo","EncryptedPackage"))
        self.assertEqual(self.find()["files"]["docx"]["actualFormat"],"encrypted")
        p.with_suffix(".doc").write_bytes(b"{\\rtf1 test}")
        self.assertEqual(self.find()["files"]["docx"]["actualFormat"],"rtf")
    def test_uncategorized_create_move_and_readiness(self):
        src=self.base/"download-123.pdf";make_pdf(src)
        r=m.dispatch(self.db,{"action":"create","language":"English","category":"","title":"Anonymous","author":"","sources":[str(src)]})
        folder=self.root/r["path"];self.assertFalse(src.exists());self.assertTrue((folder/"Anonymous.pdf").exists())
        record=self.find(folder);self.assertFalse(record["ready"]);self.assertNotIn("Автор не указан в названии папки",record["warnings"])
        self.assertTrue(any(d["code"]=="category" for d in record["diagnostics"]))
        args={"path":r["path"],"language":"Русский","category":"Литература","title":"New title","author":"Writer"}
        m.dispatch(self.db,{"action":"rename_plan",**args})
        moved=m.dispatch(self.db,{"action":"rename",**args})
        self.assertFalse(folder.exists());self.assertTrue((self.root/moved["path"]/"New title - Writer.pdf").exists())
        self.assertFalse(any(d["code"]=="category" for d in self.find(self.root/moved["path"])["diagnostics"]))
        m.embed_cover(self.a/(self.a.name+".epub"),self.a/(self.a.name+".jpg"))
        self.assertTrue(self.find()["ready"]);self.assertEqual(self.find()["progress"],100)
    def test_attach_move_replacement_and_cross_device(self):
        p=self.base/"123.png";p.write_bytes(PNG)
        rel=str(self.b.relative_to(self.root))
        args={"action":"attach","path":rel,"kind":"png","source":str(p)}
        m.dispatch(self.db,args)
        self.assertFalse(p.exists());dest=self.b/(self.b.name+".png");self.assertEqual(dest.read_bytes(),PNG)
        p.write_bytes(PNG+b"new")
        with self.assertRaises(m.ManagerError):m.dispatch(self.db,args)
        self.assertTrue(p.exists());self.assertEqual(dest.read_bytes(),PNG)
        original=Path.rename
        def exdev_once(src,dst):
            if src==p:raise OSError(errno.EXDEV,"cross-device")
            return original(src,dst)
        with patch.object(Path,"rename",exdev_once):
            m.dispatch(self.db,{**args,"replace":True})
        self.assertFalse(p.exists());self.assertEqual(dest.read_bytes(),PNG+b"new")
        self.assertEqual(next(self.b.glob(".bookworkflow-replaced-*")).read_bytes(),PNG)
    def test_ignore_revision_and_names(self):
        p=self.a/(self.a.name+".docx");make_cfb(p)
        rel=str(self.a.relative_to(self.root))
        m.dispatch(self.db,{"action":"ignore_warning","path":rel,"kind":"docx"})
        self.assertTrue(self.find()["files"]["docx"]["ignored"])
        p.write_bytes(p.read_bytes()+b"more")
        self.assertFalse(self.find()["files"]["docx"]["ignored"])
        jpg=self.a/(self.a.name+".jpg");jpg.rename(self.a/"123.jpg")
        plan=m.dispatch(self.db,{"action":"correction_plan","paths":[rel],"code":"name"})
        self.assertEqual(plan["count"],1)
        m.dispatch(self.db,{"action":"correct_files","paths":[rel],"code":"name"})
        self.assertTrue(jpg.exists())
    def test_zip_archive(self):
        rel=str(self.a.relative_to(self.root));target=self.base/"export.zip"
        args={"paths":[rel],"kinds":["pdf","txt"],"allFiles":False}
        self.assertEqual(m.dispatch(self.db,{"action":"archive_plan",**args})["count"],2)
        m.dispatch(self.db,{"action":"archive_export",**args,"target":str(target)})
        with zipfile.ZipFile(target) as z:
            self.assertEqual(set(z.namelist()),{rel+"/"+self.a.name+".pdf",rel+"/"+self.a.name+".txt"})
            self.assertEqual(z.read(rel+"/"+self.a.name+".pdf"),(self.a/(self.a.name+".pdf")).read_bytes())
        with self.assertRaises(m.ManagerError):m.dispatch(self.db,{"action":"archive_export",**args,"target":str(self.a/"bad.zip")})
    def test_embed_epub3(self):
        epub=self.a/(self.a.name+".epub");jpg=self.a/(self.a.name+".jpg")
        self.assertFalse(m.epub_info(epub)["cover"])
        m.embed_cover(epub,jpg);self.assertTrue(m.epub_info(epub)["cover"])
        with zipfile.ZipFile(epub) as z:
            self.assertIsNone(z.testzip());self.assertEqual(z.infolist()[0].filename,"mimetype");self.assertEqual(z.infolist()[0].compress_type,zipfile.ZIP_STORED)
            self.assertEqual(z.read("OEBPS/chapter.xhtml"),CHAPTER)
            self.assertEqual(z.read("OEBPS/nav.xhtml"),NAV)
            self.assertEqual(z.read("OEBPS/bwm-cover.jpg"),JPEG)
            name,p,meta,manifest,spine=m.epub_package(z)
            self.assertEqual(spine[0].get("idref"),"bwm-cover-page")
        m.embed_cover(epub,jpg)
        with zipfile.ZipFile(epub) as z:self.assertEqual(z.namelist().count("OEBPS/bwm-cover.xhtml"),1)
    def test_epub2_and_preserve_on_failure(self):
        epub=self.a/(self.a.name+".epub");jpg=self.a/(self.a.name+".jpg")
        make_epub(epub,version="2.0")
        m.embed_cover(epub,jpg)
        self.assertTrue(m.epub_info(epub)["cover"])
        with zipfile.ZipFile(epub) as z:
            _,p,meta,manifest,spine=m.epub_package(z);self.assertIsNotNone(p.find(m.xml_q("guide")))
        make_epub(epub,signed=True);digest=hashlib.sha256(epub.read_bytes()).digest()
        with self.assertRaises(m.ManagerError):m.embed_cover(epub,jpg)
        self.assertEqual(hashlib.sha256(epub.read_bytes()).digest(),digest)
        self.assertFalse(list(epub.parent.glob(".bookworkflow-epub-*")))
    def test_online(self):
        self.assertEqual(self.find()["online"]["status"],"unknown")
        with self.db:
            self.db.execute("INSERT INTO online_books VALUES(?,?,?,?)",("42","Ailə nümunəsi","Nümunə Müəllif","az"))
            m.put_setting(self.db,"last_sync",m.now())
        self.assertEqual(self.find()["online"]["status"],"published")
        self.assertEqual(self.find(self.b)["online"]["status"],"not-found")
        with self.db:self.db.execute("UPDATE online_books SET author='Other'")
        self.assertEqual(self.find()["online"]["status"],"review")
        m.dispatch(self.db,{"action":"link_online","path":self.find()["path"],"online_id":"42"})
        self.assertEqual(self.find()["online"]["status"],"published")
        with self.assertRaises(m.ManagerError):m.sync_config(self.db,{"url":"https://test.supabase.co","key":"sb_secret_test","view":"published_books"})
        with self.assertRaises(m.ManagerError):m.sync_config(self.db,{"url":"https://example.org","key":"sb_publishable_test","view":"published_books"})
    def test_category_separator_equivalence_and_actual_difference(self):
        b=self.find()
        b["category"]="Этика:Нравственность"
        remote={"title":b["title"],"author":b["author"],"language":"az","metadata":{"category":"Этика / Нравственность"}}
        self.assertEqual(m.online_differences(b,remote),[])
        remote["metadata"]["category"]="Этика/Философия"
        self.assertEqual([d["field"] for d in m.online_differences(b,remote)],["category"])
        self.assertNotEqual(m.category_key("A-B"),m.category_key("A:B"))
        # A remote rename must still be allowed without moving an equivalent category folder.
        m.site_config(self.db,{"url":"https://www.example.org"})
        cat=self.a.parent.parent/"Этика:Нравственность";cat.mkdir()
        folder=cat/self.a.name;self.a.rename(folder)
        book=self.find(folder)
        class Site:
            def books(self,language):
                return [{"id":"alias-cat","title":book["title"],"language":"az","authors":[book["author"]],
                         "category":"Этика/Нравственность"}] if language=="az" else []
        m.api_sync(self.db,Site())
        self.assertEqual(self.find(folder)["online"]["differences"],[])
        args={"path":self.find(folder)["path"],"onlineId":"alias-cat"}
        plan=m.dispatch(self.db,dict(args,action="online_reconcile_plan"))
        self.assertEqual(plan["old"],plan["new"])

    def test_site_reconcile_after_remote_rename_and_category_change(self):
        m.site_config(self.db,{"url":"https://www.example.org"})
        initial=self.find()
        class Site:
            book={"id":"111","title":initial["title"],"language":"az","authors":[initial["author"]],"category":initial["category"],"formats":{"pdf":"url","docx":"url","epub":"url"},"coverImage":"/cover.png"}
            def books(self,language):return [self.book] if language=="az" else []
        site=Site();m.api_sync(self.db,site)
        b=self.find();self.assertEqual(b["online"]["differences"],[])
        self.assertEqual(self.db.execute("SELECT online_id FROM book_state WHERE id=?",(b["id"],)).fetchone()[0],"111")
        newcat=self.a.parent.parent/"Another category";newcat.mkdir()
        site.book=dict(site.book,title="New title",authors=["First","Second","Third"],category=newcat.name)
        m.api_sync(self.db,site);b=self.find()
        self.assertEqual(b["online"]["status"],"published")
        self.assertEqual({d["field"] for d in b["online"]["differences"]},{"title","author","category"})
        before={p.suffix:p.read_bytes() for p in self.a.iterdir() if p.is_file() and p.suffix in (".pdf",".docx",".epub",".jpg",".png",".txt")}
        args={"path":b["path"],"onlineId":"111"}
        plan=m.dispatch(self.db,dict(args,action="online_reconcile_plan"))
        self.assertTrue(self.a.exists());self.assertEqual(len(plan["changes"]),6)
        # A changed catalog snapshot invalidates a previously approved plan.
        site.book=dict(site.book,title="Corrected title");m.api_sync(self.db,site)
        with self.assertRaises(m.ManagerError):m.dispatch(self.db,dict(args,action="online_reconcile",token=plan["token"]))
        plan=m.dispatch(self.db,dict(args,action="online_reconcile_plan"))
        result=m.dispatch(self.db,dict(args,action="online_reconcile",token=plan["token"]))
        target=self.root/result["path"];self.assertEqual(target.name,"Corrected title - First & Second & Third")
        self.assertEqual(target.parent,newcat);self.assertFalse(self.a.exists())
        self.assertEqual(before,{ext:(target/(target.name+ext)).read_bytes() for ext in before})
        self.assertEqual(self.find(target)["online"]["differences"],[])
        self.assertEqual(self.find(target)["online"]["id"],"111")

    def test_authorless_and_multi_author_merge(self):
        noauthor=self.a.parent/"Anonymous book";populate(noauthor)
        multi=self.a.parent/"Joint book - First & Variant & Second";populate(multi)
        m.site_config(self.db,{"url":"https://www.example.org"})
        class Site:
            def books(self,language):
                return [{"id":"no-author","title":"Anonymous book","language":"az","authors":[],"category":noauthor.parent.name}] if language=="az" else []
        m.api_sync(self.db,Site())
        self.assertEqual(self.find(noauthor)["online"]["status"],"published")
        self.assertEqual(self.find(noauthor)["online"]["differences"],[])
        self.assertEqual(m.split_authors("First and Second & Third"),["First","Second","Third"])
        args={"language":"Azərbaycan","authors":["Variant"],"canonical":"Correct"}
        plan=m.author_merge(self.db,args)
        m.author_merge(self.db,dict(args,token=plan["token"]),True)
        dest=multi.parent/"Joint book - First & Correct & Second"
        self.assertTrue(dest.is_dir())
        self.assertTrue((dest/(dest.name+".docx")).exists())
        self.assertFalse(multi.exists())

    def test_site_fields_unknown_are_not_empty(self):
        b=self.find()
        remote={"id":"x","title":b["title"],"author":b["author"],"language":"az","metadata":m.remote_details({"authors":None,"formats":None})}
        self.assertEqual(m.online_differences(b,remote),[])
        remote["metadata"]={"formats":["pdf"],"cover":False}
        self.assertEqual({d["field"] for d in m.online_differences(b,remote)},{"docx","epub","png"})

    def test_sync_paged_and_cache(self):
        m.sync_config(self.db,{"url":"https://test.supabase.co","key":"sb_publishable_example","view":"published_books"})
        class Response:
            def __init__(self,rows): self.rows=rows
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self,size):return json.dumps(self.rows).encode()
        class Opener:
            def __init__(self,rows): self.rows=iter(rows)
            def open(self,req,timeout):
                assert req.get_method()=="GET"
                return Response(next(self.rows))
        rows=[[{"id":"42","title":"Ailə nümunəsi","author":"Nümunə Müəllif","language":"az"}],[]]
        with patch.object(m.urllib.request,"build_opener",return_value=Opener(rows)):
            self.assertEqual(m.sync_remote(self.db)["count"],1)
        self.assertEqual(self.find()["online"]["status"],"published")
        with patch.object(m.urllib.request,"build_opener",return_value=Opener([[]])):
            with self.assertRaises(m.ManagerError):m.sync_remote(self.db)
        self.assertEqual(self.find()["online"]["status"],"published")
        old=dict(self.db.execute("SELECT key,value FROM settings"))
        args={"url":"https://other.supabase.co","key":"sb_publishable_other","view":"books"}
        with patch.object(m.urllib.request,"build_opener",return_value=Opener([rows[0],[{"id":"bad"}]])):
            with self.assertRaises(m.ManagerError):m.sync_connect(self.db,args)
        self.assertEqual(old,dict(self.db.execute("SELECT key,value FROM settings")))
        self.assertEqual(self.find()["online"]["status"],"published")
        with patch.object(m.urllib.request,"build_opener",return_value=Opener(rows)):
            self.assertEqual(m.sync_connect(self.db,args)["count"],1)
        self.assertEqual(m.get_setting(self.db,"sync_url"),args["url"])

    def test_journal_undo_and_revision_guard(self):
        old=self.find()["path"]
        r=m.dispatch(self.db,{"action":"rename","path":old,"title":"Changed","author":"Author"})
        self.assertTrue((self.root/r["path"]).is_dir())
        self.assertEqual(m.dispatch(self.db,{"action":"history"})["rows"][0]["label"],"rename")
        self.assertEqual(m.dispatch(self.db,{"action":"undo_rename"})["path"],old)
        r=m.dispatch(self.db,{"action":"rename","path":old,"title":"Again","author":"Author"})
        (self.root/r["path"]/"note.txt").write_text("changed")
        with self.assertRaises(m.ManagerError):m.undo_rename(self.db)
        self.assertTrue((self.root/r["path"]).is_dir())

    def test_true_docx_extension_conversion(self):
        old=self.a/(self.a.name+".docx");new=old.with_suffix(".doc");old.rename(new)
        before=new.read_bytes()
        self.assertTrue(m.convert_word(self.a))
        self.assertEqual(old.read_bytes(),before);self.assertFalse(new.exists())
        self.assertFalse(m.convert_word(self.a))
        old.write_bytes(b"invalid")
        with self.assertRaises(m.ManagerError):m.convert_word(self.a)
        self.assertEqual(old.read_bytes(),b"invalid")

    def test_site_session_scope_and_pagination(self):
        m.site_config(self.db,{"url":"https://www.example.org","name":"Test"})
        with self.assertRaises(m.ManagerError):m.SiteAPI(self.db,{"sessionOrigin":"https://other.example","sessionCookies":[{}]})
        cookies=[{"name":"session","value":"placeholder","domain":".example.org","path":"/"},
                 {"name":"bad","value":"x","domain":"evil.example","path":"/"},
                 {"name":"admin","value":"y","domain":"www.example.org","path":"/admin"}]
        self.assertEqual(m.cookie_header(cookies,"https://www.example.org","/api/books"),"session=placeholder")
        api=m.SiteAPI(self.db,{"sessionOrigin":"https://www.example.org","sessionCookies":cookies})
        b={"id":"1","title":"Book","language":"en"}
        with patch.object(api,"json",side_effect=[{"books":[b],"total":2,"hasMore":True},{"books":[dict(b,id="2")],"total":2,"hasMore":False}]):self.assertEqual(len(api.books("en")),2)
        with patch.object(api,"json",side_effect=[{"books":[b],"total":2,"hasMore":True},{"books":[b],"total":2,"hasMore":False}]):
            with self.assertRaises(m.ManagerError):api.books("en")
        with self.assertRaises(m.ManagerError):api.upload("https://example.org/anything",self.a/"not-a-file")

    def test_parallel_catalog_and_target_verification(self):
        m.site_config(self.db,{"url":"https://www.example.org"})
        api=m.SiteAPI(self.db,{"sessionOrigin":"https://www.example.org","sessionCookies":[{"name":"session","value":"placeholder","domain":".example.org","path":"/"}]})
        books=[{"id":str(i),"title":"Book "+str(i),"language":"en"} for i in range(105)]
        barrier=threading.Barrier(4,timeout=3);calls=[];events=[]
        def fetch(path):
            page=int(m.urllib.parse.parse_qs(m.urllib.parse.urlparse(path).query)["page"][0])
            calls.append(page)
            if 1<=page<=4:barrier.wait()
            return {"books":books[page*20:(page+1)*20],"total":len(books),"hasMore":page<5}
        with patch.object(api,"json",side_effect=fetch):
            self.assertEqual(api.books("en",parallel=True,progress=lambda n,t:events.append((n,t))),books)
            self.assertCountEqual(calls,range(6))
            self.assertEqual(events[-1],(105,105))
            calls.clear()
            self.assertEqual(api.books("en",parallel=True,target_id="1"),books[:20])
            self.assertEqual(calls,[0])
            calls.clear()
            self.assertEqual(api.books("en",parallel=True,target_id="missing"),books)
            self.assertCountEqual(calls,range(6))
        def duplicate(path):
            result=fetch(path)
            if "page=2&" in path:result["books"][0]=books[0]
            return result
        with patch.object(api,"json",side_effect=duplicate):
            with self.assertRaises(m.ManagerError):api.books("en",parallel=True)

    def publication_fixture(self):
        # All network operations are mocked: do not contact the production site.
        m.embed_cover(self.a/(self.a.name+".epub"),self.a/(self.a.name+".jpg"))
        b=self.find();rid="11111111-1111-4111-8111-111111111111"
        m.site_config(self.db,{"url":"https://www.example.org"})
        class Fake:
            origin="https://www.example.org"
            def __init__(self):
                self.created=False;self.sent=[];self.calls=[];self.book_calls=[]
                self.uploads=[];self.completers=[];self.fail=set()
                self.lose_complete=False;self.barrier=None;self.legacy_doc_key=False
            def entities(self,kind,language):return [{"id":kind,"name":"Example"}]
            def books(self,language,**kwargs):
                self.book_calls.append(kwargs)
                formats={k:"url" for k in self.sent}
                if self.legacy_doc_key and "docx" in formats:
                    del formats["docx"];formats["doc"]="/api/storage/r2/books/"+rid+"/"+rid+".docx"
                rows=[{"id":rid,"title":b["title"],"language":"az","formats":formats,"coverImage":"/cover.webp" if "png" in self.sent else "/placeholder.svg"}] if self.created and language=="az" else []
                if kwargs.get("progress"):kwargs["progress"](len(rows),len(rows))
                return rows
            def json(self,path,payload):
                self.calls.append((path,payload))
                if path=="/api/books":self.created=True;return {"book":{"id":rid}}
                if path.endswith("/presign"):
                    kind=payload.get("format","png")
                    return {"uploadUrl":"https://fake.r2.cloudflarestorage.com/"+kind,"filePath":"mock/"+kind,"publicUrl":"/mock/"+kind}
                self.completers.append(threading.get_ident())
                if self.lose_complete:raise m.ManagerError("Lost response")
                self.sent.append(payload.get("format","png"));return {"ok":True}
            def upload(self,url,file):
                assert file.is_file()
                kind=url.rsplit("/",1)[-1];self.uploads.append(kind)
                if self.barrier:self.barrier.wait()
                if kind in self.fail:raise m.ManagerError("Upload failed")
        return Fake(),{"path":b["path"],"pages":1,"authorIds":["authors"],"categoryId":"categories"},rid

    def test_publish_flow_and_no_repeat(self):
        fake,args,rid=self.publication_fixture()
        fake.barrier=threading.Barrier(4,timeout=3);events=[]
        with patch.object(m,"SiteAPI",return_value=fake):
            m.publication_prepare(self.db,args)
            self.assertEqual(fake.book_calls,[])
            self.assertEqual(m.publication_run(self.db,args,progress=events.append)["id"],rid)
            self.assertCountEqual(fake.sent,["png","pdf","docx","epub"])
            self.assertEqual(fake.completers,[threading.get_ident()]*4)
            self.assertEqual(self.find()["online"]["status"],"published")
            with self.assertRaises(m.ManagerError):m.publication_run(self.db,args)
        self.assertEqual(sum(p=="/api/books" for p,_ in fake.calls),1)
        self.assertEqual(len(fake.book_calls),2)
        self.assertTrue(fake.book_calls[0]["parallel"])
        self.assertEqual(fake.book_calls[1]["target_id"],rid)
        self.assertTrue(any(e["stage"]=="files" and e["completed"]==4 for e in events))
        self.assertEqual(events[-1]["stage"],"verify")

    def test_site_legacy_doc_key_requires_docx_url(self):
        base={"formats":{"pdf":"/book.pdf","doc":"/book.docx?download=1","epub":"/book.epub"},"coverImage":"/cover.webp"}
        self.assertEqual(m.remote_details(base)["formats"],["pdf","docx","epub"])
        self.assertTrue(m.publication_verified(m.remote_details(base)))
        for url in ("","/book.doc","/book.pdf",None,{},False):
            formats=dict(base["formats"],doc=url)
            self.assertFalse(m.publication_verified(m.remote_details(dict(base,formats=formats))))
        self.assertFalse(m.publication_verified(m.remote_details(dict(base,formats=dict(base["formats"],pdf="")))))
        self.assertFalse(m.publication_verified(m.remote_details(dict(base,coverImage="/placeholder.svg"))))
        self.assertTrue(m.publication_verified(m.remote_details(dict(base,formats=["pdf","docx","epub"]))))

    def test_publish_confirmed_with_site_doc_alias(self):
        fake,args,rid=self.publication_fixture();fake.legacy_doc_key=True
        with patch.object(m,"SiteAPI",return_value=fake):
            self.assertEqual(m.publication_run(self.db,args)["id"],rid)
        self.assertEqual(self.find()["online"]["status"],"published")
        self.assertEqual(json.loads(self.db.execute("SELECT details FROM online_metadata WHERE id=?",(rid,)).fetchone()[0])["formats"],["pdf","docx","epub"])
        self.assertEqual(sum(p=="/api/books" for p,_ in fake.calls),1)

    def test_sync_recovers_previously_uploaded_book_without_writes(self):
        fake,args,rid=self.publication_fixture();fake.legacy_doc_key=True
        with patch.object(m,"SiteAPI",return_value=fake),patch.object(m,"publication_verified",return_value=False):
            with self.assertRaises(m.ManagerError):m.publication_run(self.db,args)
        self.assertEqual(self.find()["publication"],"verifying")
        self.assertEqual(self.find()["online"]["status"],"publish-error")
        sent=list(fake.calls);uploads=list(fake.uploads)
        # A partial response cannot recover the book, nor can a different
        # record with the same title. Keep the journal retry protection intact.
        fake.sent.remove("epub")
        self.assertEqual(m.api_sync(self.db,fake)["recovered"],0)
        self.assertEqual(self.find()["publication"],"verifying")
        fake.sent.append("epub")
        real_books=fake.books
        def other_book(language,**kwargs):
            return [dict(row,id="different-id") for row in real_books(language,**kwargs)]
        with patch.object(fake,"books",side_effect=other_book):
            self.assertEqual(m.api_sync(self.db,fake)["recovered"],0)
        self.assertEqual(self.find()["publication"],"verifying")
        self.assertEqual(m.api_sync(self.db,fake)["recovered"],1)
        self.assertEqual(self.find()["publication"],"published")
        self.assertEqual(self.find()["online"]["id"],rid)
        self.assertEqual(m.api_sync(self.db,fake)["recovered"],0)
        self.assertEqual(fake.calls,sent);self.assertEqual(fake.uploads,uploads)
        with patch.object(m,"SiteAPI",return_value=fake):
            with self.assertRaises(m.ManagerError):m.publication_run(self.db,args)
        self.assertEqual(fake.calls,sent)

    def test_parallel_publish_resume_only_failed_transfer(self):
        fake,args,rid=self.publication_fixture()
        fake.fail={"pdf"}
        with patch.object(m,"SiteAPI",return_value=fake):
            with self.assertRaises(m.ManagerError):m.publication_run(self.db,args)
            row=self.db.execute("SELECT * FROM publication").fetchone()
            self.assertEqual(row["status"],"partial")
            self.assertCountEqual(json.loads(row["completed"]),["png","docx","epub"])
            fake.fail.clear();fake.uploads.clear()
            self.assertEqual(m.publication_run(self.db,args)["id"],rid)
            self.assertEqual(fake.uploads,["pdf"])
            self.assertCountEqual(fake.sent,["png","pdf","docx","epub"])
        self.assertEqual(sum(p=="/api/books" for p,_ in fake.calls),1)

    def test_parallel_publish_lost_completion_blocks_retry(self):
        fake,args,_=self.publication_fixture()
        fake.lose_complete=True
        with patch.object(m,"SiteAPI",return_value=fake):
            with self.assertRaises(m.ManagerError):m.publication_run(self.db,args)
            row=self.db.execute("SELECT * FROM publication").fetchone()
            self.assertEqual(row["status"],"completing")
            before=list(fake.calls)
            with self.assertRaises(m.ManagerError):m.publication_run(self.db,args)
            with self.assertRaises(m.ManagerError):m.publication_prepare(self.db,args)
            self.assertEqual(fake.calls,before)
            self.assertEqual(len(fake.completers),1)

    def test_batch_preparation_and_parallel_books(self):
        folders=[self.a,self.a.parent/"Second - Nümunə Müəllif",self.a.parent/"Third - Nümunə Müəllif"]
        for f in folders[1:]:populate(f)
        for f in folders:m.embed_cover(f/(f.name+".epub"),f/(f.name+".jpg"))
        paths=[str(f.relative_to(self.root)) for f in folders]
        m.site_config(self.db,{"url":"https://www.example.org"})
        class MultiSite:
            origin="https://www.example.org"
            def __init__(self):
                self.lock=threading.Lock()
                self.rows={};self.entity_calls=[];self.book_calls=[];self.created=[];self.uploads=[]
                self.active=0;self.peak=0;self.active_books={};self.peak_books=0
                self.fail=True;self.complete_calls=[]
            def entities(self,kind,language):
                with self.lock:self.entity_calls.append((kind,language))
                return [{"name":"Example","id":kind}]
            def books(self,language,**kwargs):
                with self.lock:
                    self.book_calls.append(kwargs.get("target_id"))
                    rows=[dict(b,formats=dict(b["formats"])) for b in self.rows.values()]
                if kwargs.get("progress"):kwargs["progress"](len(rows),len(rows))
                return rows
            def json(self,path,payload):
                with self.lock:
                    if path=="/api/books":
                        rid="11111111-1111-4111-8111-%012d"%(len(self.created)+1)
                        self.created.append(rid)
                        self.rows[rid]={"id":rid,"title":payload["title"],"language":payload["language"],"formats":{},"coverImage":"/placeholder.svg"}
                        return {"book":{"id":rid}}
                    rid=path.split("/")[3];kind=payload.get("format","png")
                    if path.endswith("/presign"):
                        url="https://fake.r2.cloudflarestorage.com/"+rid+"/"+kind
                        return {"uploadUrl":url,"filePath":rid+"/"+kind,"publicUrl":"/"+rid+"/"+kind}
                    self.complete_calls.append((rid,kind))
                    if kind=="png":self.rows[rid]["coverImage"]="/cover.png"
                    else:self.rows[rid]["formats"][kind]="url"
                    return {"ok":True}
            def upload(self,url,file):
                rid,kind=url.split("/")[-2:]
                with self.lock:
                    self.uploads.append((rid,kind));self.active+=1;self.peak=max(self.peak,self.active)
                    self.active_books[rid]=self.active_books.get(rid,0)+1
                    self.peak_books=max(self.peak_books,len(self.active_books))
                try:
                    # Enough time for independent uploads from other books to overlap.
                    time.sleep(0.025)
                    if self.fail and self.rows[rid]["title"]=="Second" and kind=="pdf":raise m.ManagerError("Upload failed")
                finally:
                    with self.lock:
                        self.active-=1;self.active_books[rid]-=1
                        if not self.active_books[rid]:del self.active_books[rid]
        site=MultiSite();jobs=[{"path":path,"pages":1,"authorIds":["authors"],"categoryId":"categories"} for path in paths]
        events=[]
        with patch.object(m,"SiteAPI",return_value=site):
            prepared=m.publication_prepare_batch(self.db,{"paths":paths})
            self.assertEqual(len(prepared["items"]),3)
            self.assertTrue(all("error" not in item for item in prepared["items"]))
            self.assertCountEqual(site.entity_calls,[("authors","az"),("categories","az")])
            self.assertEqual(site.book_calls,[])
            site.entity_calls.clear()
            result=m.publication_batch(self.db,{"jobs":jobs},events.append)
            self.assertEqual(result["published"],2);self.assertEqual(result["failed"],1)
            self.assertFalse(result["results"][1]["ok"])
            self.assertEqual(len(site.created),3)
            self.assertEqual(site.book_calls.count(None),3)  # Each creation uses a new catalog.
            self.assertCountEqual(site.entity_calls,[("authors","az"),("categories","az")])
            self.assertGreaterEqual(site.peak_books,2)
            self.assertLessEqual(site.peak,6)
            self.assertTrue(all(e["batch"] for e in events))
            self.assertEqual({e["index"] for e in events if e["stage"]=="published"},{0,2})
            # Resume only failed file. Previously successful books stay published.
            site.fail=False;site.uploads.clear()
            retry=m.publication_batch(self.db,{"jobs":[jobs[1],jobs[0]]})
            self.assertEqual(retry["published"],1);self.assertEqual(retry["failed"],1)
            self.assertEqual(len(site.created),3)
            self.assertEqual([kind for _,kind in site.uploads],["pdf"])
        self.assertEqual(self.db.execute("SELECT count(*) FROM publication WHERE status='published'").fetchone()[0],3)

    def test_batch_duplicate_paths_and_titles(self):
        same=self.a.parent/"Ailə nümunəsi - Other"
        populate(same)
        paths=[str(f.relative_to(self.root)) for f in (self.a,self.a,same)]
        jobs=[{"path":path,"pages":1,"authorIds":["authors"],"categoryId":"categories"} for path in paths]
        with patch.object(m,"publication_run",return_value={"id":"fake"}) as run:
            result=m.publication_batch(self.db,{"jobs":jobs})
            self.assertEqual(result["published"],1);self.assertEqual(result["failed"],2)
            self.assertEqual(run.call_count,1)
        with self.assertRaises(m.ManagerError):m.publication_prepare_batch(self.db,{"paths":paths})

    def test_batch_three_active_books_limit(self):
        # macOS temporary directories can be reached through /var and
        # /private/var. Exercise that same path-alias case on every platform.
        alias=self.base/"Library alias"
        alias.symlink_to(self.root,target_is_directory=True)
        m.set_root(self.db,alias)
        expected=self.root.resolve(strict=True)
        paths=[]
        for i in range(5):
            f=self.a.parent/("Batch %d - Author"%i);populate(f)
            paths.append(str(f.relative_to(self.root)))
        jobs=[{"path":path,"pages":1,"authorIds":["authors"],"categoryId":"categories"} for path in paths]
        lock=threading.Lock();barrier=threading.Barrier(3,timeout=15);active=0;peak=0;began=0;seen=[]
        def run(local,request,progress,scope):
            nonlocal active,peak,began
            with lock:
                began+=1;first=began<=3;active+=1;peak=max(peak,active)
            try:
                if first:barrier.wait()
                stored=local.execute("SELECT value FROM settings WHERE key='root'").fetchone()[0]
                with lock:seen.append((request["path"],stored))
                return {"id":"fake"}
            finally:
                with lock:active-=1
        with patch.object(m,"publication_run",side_effect=run):
            result=m.publication_batch(self.db,{"jobs":jobs})
        # Keep assertions outside workers: publication_batch intentionally
        # catches worker exceptions to keep the other books in the queue.
        self.assertEqual(result["published"],5,result["results"])
        self.assertEqual(result["failed"],0,result["results"])
        self.assertEqual(peak,3)
        self.assertEqual(active,0)
        self.assertCountEqual([path for path,_ in seen],paths)
        for _,stored in seen:
            self.assertEqual(Path(stored),expected)
            self.assertTrue(Path(stored).samefile(alias))

    def test_publish_unknown_create_never_retries(self):
        m.embed_cover(self.a/(self.a.name+".epub"),self.a/(self.a.name+".jpg"))
        b=self.find();m.site_config(self.db,{"url":"https://www.example.org"})
        class Fake:
            origin="https://www.example.org"
            calls=0
            def books(self,language,**kwargs):return []
            def entities(self,kind,language):return [{"id":kind,"name":"Example"}]
            def json(self,path,payload):
                self.calls+=1;raise m.ManagerError("Lost response")
        api=Fake();args={"path":b["path"],"pages":1,"authorIds":["authors"],"categoryId":"categories"}
        with patch.object(m,"SiteAPI",return_value=api):
            for _ in range(2):
                with self.assertRaises(m.ManagerError):m.publication_run(self.db,args)
        self.assertEqual(api.calls,1);self.assertEqual(self.find()["online"]["status"],"publish-error")

    def test_word_temporary_files_ignored(self):
        lock=self.a/("~$"+self.a.name+".docx");lock.write_bytes(b"word lock")
        b=self.find()
        self.assertEqual(len(b["alternatives"]["docx"]),1)
        self.assertFalse(any(d["code"]=="multiple" for d in b["diagnostics"]))
        items=m.archive_selection(self.root,[b["path"]],list(m.FORMATS),True)
        self.assertNotIn(lock,items)
        with self.assertRaises(m.ManagerError):m.rename_plan(self.a,b["title"],"Other")
        self.assertTrue(lock.exists())
        lock.unlink();other=self.a/"Other.docx";other.write_bytes(b"test")
        b=self.find()
        self.assertEqual(len(b["alternatives"]["docx"]),1)
        self.assertEqual([f["name"] for f in b["additionalWordFiles"]],[other.name])
        # Same-stem DOC and DOCX remain genuinely ambiguous.
        duplicate=self.a/(self.a.name+".doc");make_cfb(duplicate)
        self.assertEqual(len(self.find()["alternatives"]["docx"]),3)
        self.assertEqual(self.find()["additionalWordFiles"],[])

    def test_author_merge_all_files_and_alias(self):
        folder=self.a.parent/"Another - Nümunə Müəlliff"
        populate(folder)
        args={"language":"Azərbaycan","authors":["Nümunə Müəllif","Nümunə Müəlliff"],"canonical":"Nümunə Müəllif"}
        plan=m.author_merge(self.db,args)
        self.assertEqual(plan["count"],1);self.assertFalse(plan["conflicts"])
        self.assertEqual(len(plan["entries"][0]["files"]),6)
        self.assertTrue(folder.exists())
        result=m.author_merge(self.db,dict(args,token=plan["token"]),True)
        self.assertEqual(result["count"],1);target=folder.parent/"Another - Nümunə Müəllif"
        self.assertFalse(folder.exists());self.assertTrue(target.is_dir())
        self.assertTrue(all((target/(target.name+"."+x)).exists() for x in ("pdf","docx","epub","jpg","png","txt")))
        self.assertTrue((target/(folder.name+".opf")).exists())
        self.assertTrue((target/(folder.name+"_KC")).is_dir())
        self.assertEqual(m.scan(self.db)["authorAliases"],[{"language":"Azərbaycan","alias":"Nümunə Müəlliff","canonical":"Nümunə Müəllif"}])
        with self.db:
            self.db.execute("INSERT INTO online_books VALUES(?,?,?,?)",("alias-id","Another","Nümunə Müəlliff","az"))
            m.put_setting(self.db,"last_sync",m.now())
        self.assertEqual(self.find(target)["online"]["status"],"published")

    def test_author_merge_collision_and_revalidation(self):
        f=self.a.parent/"Ailə nümunəsi - Nümunə Müəlliff";populate(f)
        args={"language":"Azərbaycan","authors":["Nümunə Müəllif","Nümunə Müəlliff"],"canonical":"Nümunə Müəllif"}
        p=m.author_merge(self.db,args)
        self.assertTrue(p["conflicts"])
        with self.assertRaises(m.ManagerError):m.author_merge(self.db,dict(args,token=p["token"]),True)
        self.assertTrue(self.a.exists());self.assertTrue(f.exists())
        args["canonical"]="New Author";p=m.author_merge(self.db,args)
        # Both books would collide under a third canonical spelling.
        self.assertTrue(p["conflicts"])
        args["authors"]=["Nümunə Müəlliff"];p=m.author_merge(self.db,args)
        (f/(f.name+".txt")).write_text("updated",encoding="utf-8")
        with self.assertRaises(m.ManagerError):m.author_merge(self.db,dict(args,token=p["token"]),True)
        self.assertTrue(f.exists());self.assertEqual(m.scan(self.db)["authorAliases"],[])

    def test_author_merge_cross_language_and_rollback(self):
        a=self.a.parent/"Second - Variant";populate(a)
        b=self.a.parent/"Third - Variant";populate(b)
        foreign=self.root/"English"/"Literature"/"Foreign - Variant";populate(foreign)
        args={"language":"Azərbaycan","authors":["Variant"],"canonical":"Correct"}
        p=m.author_merge(self.db,args);self.assertEqual(p["count"],2)
        actual=m.move_safe;calls=0
        def fail_once(src,dst):
            nonlocal calls
            calls+=1
            if calls==9:raise OSError("simulated")
            return actual(src,dst)
        with patch.object(m,"move_safe",side_effect=fail_once):
            with self.assertRaises(m.ManagerError):m.author_merge(self.db,dict(args,token=p["token"]),True)
        self.assertTrue(a.exists());self.assertTrue(b.exists())
        self.assertTrue((a/(a.name+".docx")).exists())
        self.assertTrue(foreign.exists());self.assertEqual(m.scan(self.db)["authorAliases"],[])

    def test_exact_site_pagination_and_progress(self):
        m.site_config(self.db,{"url":"https://www.example.org"})
        api=m.SiteAPI(self.db,{"sessionOrigin":"https://www.example.org","sessionCookies":[{"name":"x","value":"test","domain":"www.example.org","path":"/"}]})
        rows=[{"id":str(i),"title":"Book "+str(i),"language":"tr"} for i in range(55)]
        calls=[];progress=[]
        def reply(path):
            q=m.urllib.parse.parse_qs(m.urllib.parse.urlparse(path).query)
            calls.append(q);page=int(q["page"][0])
            return {"books":rows[page*20:(page+1)*20],"total":55,"hasMore":(page+1)*20<55}
        with patch.object(api,"json",side_effect=reply):
            self.assertEqual(api.books("tr",progress=lambda n,t:progress.append((n,t))),rows)
        self.assertEqual([x["page"][0] for x in calls],["0","1","2"])
        self.assertTrue(all(x["limit"]==["20"] and x["withTotal"]==["1"] for x in calls))
        self.assertEqual(progress,[(20,55),(40,55),(55,55)])
        with patch.object(api,"json",return_value={"books":[],"total":0,"hasMore":False}):
            self.assertEqual(api.books("tr"),[])
        with patch.object(api,"json",return_value={"books":rows[:20],"total":55,"hasMore":False}):
            with self.assertRaises(m.ManagerError):api.books("tr")

if __name__=="__main__": unittest.main(verbosity=2)
