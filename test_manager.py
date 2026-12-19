import base64
import hashlib
import importlib.util
import json
import tempfile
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
def make_pdf(path):
    stream=b"BT /F1 18 Tf 50 750 Td (Test book) Tj ET"
    objs=[b"<< /Type /Catalog /Pages 2 0 R >>",b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",b"<< /Length "+str(len(stream)).encode()+b" >>\nstream\n"+stream+b"\nendstream"]
    result=b"%PDF-1.4\n";offset=[0]
    for i,obj in enumerate(objs,1):
        offset.append(len(result));result+=str(i).encode()+b" 0 obj\n"+obj+b"\nendobj\n"
    xref=len(result);result+=b"xref\n0 6\n0000000000 65535 f \n"
    for v in offset[1:]:result+=("%010d 00000 n \n"%v).encode()
    result+=b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n"+str(xref).encode()+b"\n%%EOF\n";path.write_bytes(result)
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
    def tearDown(self):self.db.close();self.tmp.cleanup()
    def find(self,folder=None):
        folder=folder or self.a
        return next(b for b in m.scan(self.db)["books"] if unicodedata.normalize("NFC",b["path"])==unicodedata.normalize("NFC",str(folder.relative_to(self.root))))
    def test_scan_and_progress(self):
        s=m.scan(self.db)
        self.assertEqual(len(s["languages"]),4);self.assertEqual(len(s["books"]),2)
        a=self.find();self.assertEqual(a["languageCode"],"az");self.assertEqual(a["title"],"Ailə nümunəsi");self.assertEqual(unicodedata.normalize("NFC",a["author"]),"Nümunə Müəllif")
        self.assertEqual(a["present"],6);self.assertEqual(a["progress"],100);self.assertEqual(self.find(self.b)["progress"],67)
        self.assertEqual(set(a["files"]),set(m.FORMATS))
        self.assertEqual(a["warnings"],["EPUB: В EPUB не обнаружена обозначенная обложка"])
        (self.b/"Тест - Автор.png").write_bytes(b"");self.assertEqual(self.find(self.b)["progress"],67)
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
        self.assertEqual(self.find()["progress"],83)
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
        self.assertEqual(self.find()["progress"],75)
        (self.a/(self.a.name+".fb2")).write_text("test")
        self.assertEqual(self.find()["progress"],100)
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
        self.assertEqual(self.find(self.b)["progress"],83)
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
        a=self.find(new);self.assertEqual(a["id"],before["id"]);self.assertEqual(a["priority"],"high");self.assertEqual(a["progress"],100)
        (new.parent/"Taken").mkdir()
        with self.assertRaises(m.ManagerError):m.rename_plan(new,"Taken","")
    def test_duplicates_and_ambiguity(self):
        clone=self.root/"Azərbaycan"/"Other"/self.a.name
        populate(clone)
        self.assertTrue(self.find()["duplicate"])
        (self.a/"copy.jpg").write_bytes(JPEG)
        b=self.find();self.assertTrue(b["warnings"]);self.assertEqual(b["progress"],100)
        with self.assertRaises(m.ManagerError):m.copy_ready(self.a,"jpg",self.a/"copy.jpg",True)
    def test_attach_and_create(self):
        p=self.base/"ready.png";p.write_bytes(PNG)
        m.copy_ready(self.b,"png",p)
        self.assertTrue(p.exists());self.assertTrue((self.b/(self.b.name+".png")).exists())
        with self.assertRaises(m.ManagerError):m.copy_ready(self.b,"png",p)
        r=m.dispatch(self.db,{"action":"create","language":"English","category":"Literature","title":"New","author":"Example"})
        self.assertEqual(self.find(self.root/r["path"])["progress"],0)
        with self.assertRaises(m.ManagerError):m.locate(self.root,"../bad/thing")
        with self.assertRaises(m.ManagerError):m.dispatch(self.db,{"action":"create","language":"English","category":"Literature","title":"bad/name"})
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

if __name__=="__main__": unittest.main(verbosity=2)
