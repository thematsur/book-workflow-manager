"""Local catalog backend for Book Workflow Manager. No external packages."""
import base64
import contextlib
from concurrent.futures import ThreadPoolExecutor, as_completed
import copy
import csv
import datetime as dt
import hashlib
import html
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat
import struct
import errno
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
import urllib.error
import xml.etree.ElementTree as ET
import zipfile
import zlib

BASE_FORMATS = {"pdf": (".pdf",), "docx": (".docx", ".doc"), "epub": (".epub",),
           "jpg": (".jpg", ".jpeg"), "png": (".png",), "txt": (".txt",)}
FORMATS = dict(BASE_FORMATS)
REQUIRED = tuple(BASE_FORMATS)
APP_VERSION = "1.6.3"
UNCATEGORIZED = "_Uncategorized"
LANGS = {
 "az": ("az", "aze", "azərbaycan", "azərbaycan dili", "azərbaycanca", "azerbaijani", "azerbaijan", "азербайджанский", "азербайджанские", "azeri", "azərb"),
 "ru": ("ru", "rus", "русский", "русские", "русский язык", "russian", "рус", "rusca", "rus dili"),
 "tr": ("tr", "tur", "türkçe", "türk", "türk dili", "turkish", "турецкий", "турецкие", "turkish language"),
 "en": ("en", "eng", "english", "английский", "английские", "ingilis", "ingilis dili", "англ", "ingilizce"),
}
LANG_NAMES = {"az":"Azərbaycan", "ru":"Русский", "tr":"Türkçe", "en":"English"}
OPF = "http://www.idpf.org/2007/opf"
XHTML = "http://www.w3.org/1999/xhtml"
CONTAINER = "urn:oasis:names:tc:opendocument:xmlns:container"
MAX_TEXT = 1024 * 1024

class ManagerError(Exception):
    pass

class WordBatchStop(ManagerError):
    """The next document must not open until the user has checked Word."""
    pass

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def norm(s):
    s = unicodedata.normalize("NFC", str(s or "")).replace("İ", "i").replace("ı", "i").casefold()
    s = re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)
    return " ".join(s.split())

# Only use loose comparisons to flag candidates, never to silently merge titles.
def loose_title(s):
    n=unicodedata.normalize("NFKD",norm(s)).translate(str.maketrans({"ə":"e","ё":"е"}))
    return "".join(c for c in n if c.isalnum())

UNKNOWN_AUTHORS={norm(x) for x in (
    "Unknown author","Author unknown","No author","Anonymous",
    "Naməlum müəllif","Müəllif naməlum","Müəllifi naməlum","Müəllif naməlumdur","Müəllif məlum deyil","Müəllif göstərilməyib","Müəllif qeyd edilməyib",
    "Bilinmeyen yazar","Bilinmeyen müellif","Yazar bilinmiyor","Yazarı bilinmiyor","Yazar belirtilmemiş",
    "Автор неизвестен","Неизвестный автор","Автор не указан","Без автора")}

def effective_authors(names):
    # The placeholder is equivalent to no author ONLY when it is the sole entry.
    names=list(names)
    return [] if len(names)==1 and norm(names[0]) in UNKNOWN_AUTHORS else names

def comparable_author(names):
    return norm(join_authors(effective_authors(names)))

def remote_author_names(r):
    meta=r.get("metadata",{})
    if "authors" in meta:return meta["authors"]
    if isinstance(r.get("authors"),list) and all(isinstance(x,str) for x in r["authors"]):return r["authors"]
    return split_authors(r.get("author",""))

def possible_duplicate(local_title,site_title,local_author="",site_authors=()):
    a,b=loose_title(local_title),loose_title(site_title)
    if not a or not b:return False
    if a==b:return True
    if min(len(a),len(b))<10 or abs(len(a)-len(b))>1:return False
    # Different numbered volumes must not be considered variants.
    if re.findall(r"\d+",a)!=re.findall(r"\d+",b):return False
    author=loose_title(comparable_author(split_authors(local_author)))
    if not author or author!=loose_title(comparable_author(site_authors)):return False
    # At most one insertion, deletion or substitution.
    if len(a)==len(b):return sum(x!=y for x,y in zip(a,b))<=1
    if len(a)>len(b):a,b=b,a
    i=next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),len(a))
    return a[i:]==b[i+1:]

def lang_code(s):
    n = norm(s)
    for code, aliases in LANGS.items():
        if n in {norm(a) for a in aliases}:
            return code
    return n

def split_name(s):
    parts = re.split(r"\s+[-–—]\s+", s)
    return (" - ".join(parts[:-1]), parts[-1]) if len(parts)>1 else (s, "")

def split_authors(value):
    # Only explicit spaced ampersands or English "and" are separators.
    # Names with no separator remain a single author; preserve author order.
    return list(dict.fromkeys(author_name(x) for x in re.split(r"\s+(?:&|and)\s+",str(value or ""),flags=re.I) if author_name(x)))

def join_authors(names):
    return " & ".join(names)

def clean_name(s, field):
    s = str(s or "").strip()
    if not s or s.startswith(".") or any(c in s for c in "/\\:\x00") or any(ord(c)<32 for c in s):
        raise ManagerError("Недопустимое имя: " + field)
    if len(s.encode("utf-8")) > 200:
        raise ManagerError("Слишком длинное имя: " + field)
    return s

def book_name(title, author):
    title = clean_name(title, "название")
    if author and str(author).strip():
        return clean_name(title + " - " + clean_name(author, "автор"), "папка книги")
    return title

def children(path):
    try:
        return sorted((p for p in path.iterdir() if not p.name.startswith(".") and not temporary_name(p.name) and not p.is_symlink()), key=lambda x:norm(x.name))
    except OSError as e:
        raise ManagerError("Не удалось прочитать папку: " + str(path) + " — " + str(e))

def subdirs(path):
    return [p for p in children(path) if p.is_dir()]

def word_roles(folder,paths):
    """A uniquely exact book-name stem is primary; distinctly named Word files are auxiliary.
    Never guess between DOC/DOCX variants of the same stem or case-only equivalents."""
    canonical=[p for p in paths if filename_key(p.stem)==filename_key(folder.name)]
    if len(canonical)==1 and same_name(canonical[0].stem,folder.name) and all(is_regular(p) for p in paths):
        return canonical,[p for p in paths if p!=canonical[0]]
    return paths,[]

def additional_word_paths(folder):
    paths=[p for p in children(folder) if p.is_file() and p.suffix.lower() in BASE_FORMATS["docx"]]
    return word_roles(folder,paths)[1]

def file_matches(folder,include_auxiliary=False):
    groups = {k:[] for k in FORMATS}
    for p in children(folder):
        if p.is_file():
            for typ, ext in FORMATS.items():
                if p.suffix.lower() in ext:
                    groups[typ].append(p)
                    break
    if not include_auxiliary:groups["docx"]=word_roles(folder,groups["docx"])[0]
    return groups

def same_name(a,b):
    return unicodedata.normalize("NFC",a)==unicodedata.normalize("NFC",b)

def choose_file(folder, paths):
    if not paths: return None
    exact = [p for p in paths if same_name(p.stem,folder.name)]
    if len(exact)==1: return exact[0]
    similar = [p for p in paths if norm(p.stem)==norm(folder.name)]
    return similar[0] if len(similar)==1 else (paths[0] if len(paths)==1 else None)

VALIDATION_VERSION=3
class ValidationCache:
    """Only diagnostics, never book content, are kept in the local catalog."""
    def __init__(self,db):
        self.db=db
        self.entries={r["path"]:(r["stamp"],r["result"]) for r in db.execute("SELECT path,stamp,result FROM validation_cache")}
        self.changes=[]
        self.seen=set()
        self.pdf_text={r["path"]:(r["stamp"],r["result"]) for r in db.execute("SELECT path,stamp,result FROM pdf_text_cache")}
    def check(self,p,st):
        key=str(p)
        stamp=":".join(map(str,(VALIDATION_VERSION,st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)))
        self.seen.add(key)
        prior=self.entries.get(key)
        if prior and prior[0]==stamp:
            try: return json.loads(prior[1])
            except (ValueError,TypeError): pass
        result=inspect_file(p,st.st_size)
        value=json.dumps(result,ensure_ascii=False)
        self.entries[key]=(stamp,value)
        self.changes.append((key,stamp,value))
        return result
    def text_check(self,p,st):
        stamp=pdf_text_stamp(st)
        prior=self.pdf_text.get(str(p))
        if prior and prior[0]==stamp:
            try:return json.loads(prior[1])
            except (ValueError,TypeError):pass
        return {"status":"pending","pages":0,"textPages":0}
    def finish(self,prune=False):
        if not self.changes and not prune:return
        with self.db:
            self.db.executemany("INSERT INTO validation_cache(path,stamp,result) VALUES(?,?,?) ON CONFLICT(path) DO UPDATE SET stamp=excluded.stamp,result=excluded.result",self.changes)
            if prune:
                self.db.executemany("DELETE FROM validation_cache WHERE path=?",((key,) for key in self.entries.keys()-self.seen))

def compound_streams(p):
    """Bounded CFB directory walk. Check real Word streams before ZIP detection."""
    with p.open("rb") as f:
        h=f.read(512)
        if len(h)!=512 or h[:8]!=bytes.fromhex("D0CF11E0A1B11AE1"): return set()
        u=lambda v,i:struct.unpack_from("<I",v,i)[0]
        shift=struct.unpack_from("<H",h,30)[0]
        if shift not in (9,12): raise ValueError("Неверная структура DOC")
        sector=1<<shift; count=p.stat().st_size//sector-1
        def read_sector(i):
            if i>=count: raise ValueError("Неверная структура DOC")
            f.seek((i+1)*sector); block=f.read(sector)
            if len(block)!=sector: raise ValueError("Неверная структура DOC")
            return block
        fat_count=u(h,44)
        if fat_count>16384: raise ValueError("Слишком большая структура DOC")
        difat=[x for x in struct.unpack_from("<109I",h,76) if x<0xfffffffa]
        nxt=u(h,68); seen=set()
        while len(difat)<fat_count and nxt<0xfffffffa and len(seen)<1024:
            if nxt in seen: raise ValueError("Неверная структура DOC")
            seen.add(nxt); vals=struct.unpack("<%dI"%(sector//4),read_sector(nxt))
            difat.extend(x for x in vals[:-1] if x<0xfffffffa); nxt=vals[-1]
        if len(difat)<fat_count: raise ValueError("Неверная структура DOC")
        fat=[]
        for i in difat[:fat_count]: fat.extend(struct.unpack("<%dI"%(sector//4),read_sector(i)))
        names=set(); i=u(h,48); seen=set()
        while i<0xfffffffa:
            if i in seen or i>=len(fat) or len(seen)>=4096: raise ValueError("Неверная структура DOC")
            seen.add(i); block=read_sector(i)
            for off in range(0,sector,128):
                n=struct.unpack_from("<H",block,off+64)[0]
                if block[off+66]==2 and 2<=n<=64 and n%2==0:
                    names.add(block[off:off+n-2].decode("utf-16le",errors="replace"))
            i=fat[i]
        return names

def inspect_word(p,sig):
    ext=p.suffix.lower()
    if sig.startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
        streams=compound_streams(p)
        if {"EncryptionInfo","EncryptedPackage"} <= streams:
            return "Документ защищён паролем", "encrypted", "", "warning"
        if "WordDocument" in streams and ("0Table" in streams or "1Table" in streams):
            return ("Несовпадение расширения: настоящий формат DOC" if ext!=".doc" else ""), "doc", ".doc", "warning"
        return "Не распознана структура Word", "unknown", "", "error"
    if sig.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(b"{\\rtf"):
        return "Несовпадение расширения: настоящий формат RTF", "rtf", "", "warning"
    if re.search(rb"(?i)<(?:!doctype\s+html|html\b)",sig):
        return "Документ Word в формате HTML", "html", "", "warning"
    if not sig.startswith(b"PK"):
        return "Не распознан формат Word", "unknown", "", "error"
    with zipfile.ZipFile(p) as z:
        names=set(z.namelist())
        if "mimetype" in names and z.getinfo("mimetype").file_size<256 and z.read("mimetype")==b"application/vnd.oasis.opendocument.text":
            return "Документ Word в формате ODT", "odt", "", "warning"
        main="word/document.xml"
        if "_rels/.rels" in names and z.getinfo("_rels/.rels").file_size<1024*1024:
            rels=ET.fromstring(z.read("_rels/.rels"))
            rel=next((x for x in rels if x.get("Type","").endswith("/officeDocument") and x.get("TargetMode")!="External"),None)
            if rel is not None: main=rel.get("Target","").lstrip("/")
        if main not in names: return "Не найден основной XML документа Word", "unknown", "", "error"
        if z.getinfo(main).flag_bits&1: return "Документ защищён паролем", "encrypted", "", "warning"
        if z.getinfo(main).file_size<=2*1024*1024:
            node=ET.fromstring(z.read(main))
            if node.tag.rsplit("}",1)[-1]!="document": return "Не найден основной XML документа Word", "unknown", "", "error"
        return ("Несовпадение расширения: настоящий формат DOCX" if ext!=".docx" else ""), "docx", ".docx", "warning"

def inspect_file(p,size):
    issue=""; epub_check=None; actual=""; extension=""; severity="error"
    ext=p.suffix.lower()
    if not size: issue="Пустой файл"
    else:
        try:
            with p.open("rb") as f:
                sig=f.read(2048)
                if ext==".pdf":
                    if not re.search(rb"%PDF-[0-9]+\.[0-9]+",sig[:1024]): issue="Не обнаружен заголовок PDF"
                    else:
                        f.seek(max(0,size-65536))
                        if b"%%EOF" not in f.read(65536): issue="Не найден завершающий маркер PDF"
                elif ext in (".doc",".docx"):
                    issue,actual,extension,severity=inspect_word(p,sig)
                elif ext in (".jpg",".jpeg"):
                    if not sig.startswith(b"\xff\xd8\xff"): issue="Не обнаружена сигнатура JPEG"
                elif ext==".png" and (not sig.startswith(b"\x89PNG\r\n\x1a\n") or sig[12:16]!=b"IHDR"):
                    issue="Не обнаружена сигнатура PNG"
            if ext==".epub":
                epub_check=epub_info(p)
                if epub_check.get("error"): issue="Не удалось прочитать структуру EPUB"
                elif not epub_check.get("cover"): issue="В EPUB не обнаружена обозначенная обложка";severity="warning"
            elif ext==".txt":
                if size>MAX_TEXT: issue="TXT слишком большой для встроенного редактора.";severity="warning"
                elif not p.read_text(encoding="utf-8-sig").strip(): issue="Описание пустое"
        except UnicodeDecodeError:
            issue="TXT не в UTF-8. Откройте исходный файл в редакторе.";severity="warning"
        except (OSError,ValueError,zipfile.BadZipFile,ET.ParseError,RuntimeError,KeyError,struct.error):
            issue="Не удалось прочитать структуру файла"; severity="error"
    return {"issue":issue,"epubCheck":epub_check,"actualFormat":actual,"correctExtension":extension,"severity":severity}

def file_stamp(p):
    st=p.stat()
    return ":".join(map(str,(VALIDATION_VERSION,st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)))

def file_info(folder,p,deep=False,cache=None):
    st=p.stat()
    result=cache.check(p,st) if cache is not None else inspect_file(p,st.st_size) if deep else {"issue":"" if st.st_size else "Пустой файл","epubCheck":None}
    # The dismissal is bound to a file revision and warning; a changed file is checked again.
    ignored=False
    if cache and result["issue"] and result.get("severity")=="warning" and not (result.get("epubCheck") and not result["epubCheck"].get("cover")):
        ignored=bool(cache.db.execute("SELECT 1 FROM ignored_warnings WHERE path=? AND stamp=? AND issue=?",(str(p),file_stamp(p),result["issue"])).fetchone())
    if cache and p.suffix.lower()==".pdf" and not result["issue"]:
        result={**result,"pdfTextCheck":cache.text_check(p,st)}
    return {"name":p.name,"size":st.st_size,"modified":st.st_mtime_ns,
            **result,"ignored":ignored,"canonical":same_name(p.stem,folder.name),
            "expected":folder.name+p.suffix}

def book_record(root, folder, deep=False,cache=None):
    rel=folder.relative_to(root)
    lang,cat,folder_name=rel.parts
    title,author=split_name(folder_name)
    groups=file_matches(folder,include_auxiliary=True); files,alternatives,diagnostics={},{},[]
    groups["docx"],auxiliary=word_roles(folder,groups["docx"])
    additional=[]
    for p in auxiliary:
        st=p.stat()
        additional.append({"name":p.name,"size":st.st_size,"modified":st.st_mtime_ns})
    def warn(code,message,kind="",name="",expected=""):
        diagnostics.append({"code":code,"message":message,"kind":kind,"name":name,"expected":expected})
    if cat==UNCATEGORIZED: warn("category","Категория не выбрана")
    for k,paths in groups.items():
        chosen=choose_file(folder,paths)
        files[k]=file_info(folder,chosen,deep,cache) if chosen else None
        alternatives[k]=[p.name for p in paths]
        if len(paths)>1: warn("multiple",k.upper()+": несколько файлов",k)
        if not paths and k in REQUIRED: warn("missing",k.upper()+": обязательный файл отсутствует",k)
        f=files[k]
        if f and f["issue"] and not f.get("ignored"):
            ext=f.get("correctExtension")
            code="extension" if ext and ext!=chosen.suffix.lower() else "empty" if not f["size"] else "cover" if k=="epub" and f.get("epubCheck") and not f["epubCheck"].get("error") else k if k in ("pdf","docx","epub") else "other"
            warn(code,k.upper()+": "+f["issue"],k,f["name"],folder.name+ext if code=="extension" else "")
        if k=="pdf" and f and f.get("pdfTextCheck"):
            check=f["pdfTextCheck"]
            if check["status"] in PDF_TEXT_WARNINGS:warn("pdf_text",PDF_TEXT_WARNINGS[check["status"]],k,f["name"])
        for path in paths:
            if not same_name(path.stem,folder_name): warn("name",k.upper()+": имя отличается от папки",k,path.name,folder.name+path.suffix)
    present=sum(1 for k in REQUIRED if files[k] and files[k]["size"]>0)
    checked=files["epub"].get("epubCheck") if files.get("epub") else None
    cover_required="epub" in REQUIRED
    steps=len(REQUIRED)+1+int(cover_required)
    completed=present+int(cat!=UNCATEGORIZED)+int(cover_required and bool(checked and checked.get("cover")))
    st=folder.stat()
    return {"path":str(rel),"id":str(st.st_dev)+":"+str(st.st_ino),"birth":str(getattr(st,"st_birthtime","")),"folder":folder_name,
            "title":title,"author":author,"language":lang,"languageCode":lang_code(lang),
            "category":cat,"files":files,"additionalWordFiles":additional,"alternatives":alternatives,"warnings":[d["message"] for d in diagnostics],"diagnostics":diagnostics,
            "present":present,"total":len(REQUIRED),"completedSteps":completed,"totalSteps":steps,"ready":completed==steps,
            "progress":int(100*completed/steps+0.5),"created":getattr(st,"st_birthtime",0),"modified":st.st_mtime,"epubCheck":checked}

def catalog_state(data_dir):
    data_dir.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(str(data_dir/"catalog.sqlite3"),timeout=15)
    db.row_factory=sqlite3.Row
    db.executescript("""
      CREATE TABLE IF NOT EXISTS author_aliases(root TEXT NOT NULL, language TEXT NOT NULL, alias TEXT NOT NULL, canonical TEXT NOT NULL, PRIMARY KEY(root,language,alias));
      CREATE TABLE IF NOT EXISTS operations(id INTEGER PRIMARY KEY, label TEXT, old_path TEXT, new_path TEXT, stamp TEXT, created TEXT, undone INTEGER DEFAULT 0);
      CREATE TABLE IF NOT EXISTS publication(site TEXT, book_id TEXT, remote_id TEXT, status TEXT, completed TEXT, fingerprint TEXT, PRIMARY KEY(site,book_id));
      CREATE TABLE IF NOT EXISTS mega_books(book_key TEXT PRIMARY KEY,path TEXT NOT NULL,handle TEXT NOT NULL,files TEXT NOT NULL,state TEXT NOT NULL,error TEXT NOT NULL,archive TEXT NOT NULL,missing INTEGER NOT NULL);
      CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS book_state(id TEXT PRIMARY KEY, priority TEXT NOT NULL DEFAULT 'normal', online_id TEXT);
      CREATE TABLE IF NOT EXISTS online_books(id TEXT PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL, language TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS online_metadata(id TEXT PRIMARY KEY, details TEXT NOT NULL);
      CREATE TRIGGER IF NOT EXISTS online_metadata_delete AFTER DELETE ON online_books BEGIN DELETE FROM online_metadata WHERE id=OLD.id; END;
      CREATE TABLE IF NOT EXISTS validation_cache(path TEXT PRIMARY KEY, stamp TEXT NOT NULL, result TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS pdf_text_cache(path TEXT PRIMARY KEY, stamp TEXT NOT NULL, result TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS readiness_roots(root TEXT PRIMARY KEY);
      CREATE TABLE IF NOT EXISTS readiness(root TEXT NOT NULL, book_id TEXT NOT NULL, birth TEXT NOT NULL, ready INTEGER NOT NULL, ready_at TEXT NOT NULL, estimated INTEGER NOT NULL, requirements TEXT NOT NULL, manual_at TEXT NOT NULL DEFAULT '', PRIMARY KEY(root,book_id,birth));
      CREATE TABLE IF NOT EXISTS mockup_edits(folder_id TEXT PRIMARY KEY, stamp TEXT NOT NULL, placement TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS ignored_warnings(path TEXT PRIMARY KEY, stamp TEXT NOT NULL, issue TEXT NOT NULL);
    """)
    return db

def get_setting(db,k,default=""):
    r=db.execute("SELECT value FROM settings WHERE key=?",(k,)).fetchone()
    return r[0] if r else default

def put_setting(db,k,v):
    db.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",(k,str(v)))

def set_root(db, p):
    p=Path(p).expanduser().resolve(strict=True)
    if not p.is_dir(): raise ManagerError("Выберите папку библиотеки.")
    # Confirm it's readable before saving the setting.
    langs=subdirs(p)
    put_setting(db,"root",p)
    db.commit()
    return str(p)

def setup_folder(source):
    if not isinstance(source,str) or not source.strip():
        raise ManagerError("Выберите папку библиотеки.")
    p=Path(source).expanduser().resolve(strict=True)
    if not p.is_dir():raise ManagerError("Выберите папку библиотеки.")
    return p

def setup_inspect(source,formats=None,mode=None):
    """Read-only layout preview; never open book contents or follow nested links."""
    root=setup_folder(source)
    formats=validate_formats(formats) if formats is not None else list(BASE_FORMATS)
    extensions={ext for k in formats for ext in BASE_FORMATS.get(k,("."+k,))}
    extensions.update(ext for group in BASE_FORMATS.values() for ext in group)
    counts=dict(languages=0,categories=0,recognizedBooks=0,unrecognized=0,filesOutside=0)
    samples=[]
    empty=not any(f.name!=".DS_Store" or f.is_symlink() for f in root.iterdir())
    if mode=="new":return dict(counts,root=str(root),empty=empty,samples=[],compatible=False,partial=False)
    levels=children(root)
    for lang in levels:
        if not lang.is_dir():
            counts["filesOutside"]+=int(lang.is_file());continue
        counts["languages"]+=1
        for cat in children(lang):
            if not cat.is_dir():
                counts["filesOutside"]+=int(cat.is_file());continue
            counts["categories"]+=1
            for folder in children(cat):
                if not folder.is_dir():
                    counts["filesOutside"]+=int(folder.is_file());continue
                if folder.name.lower().endswith("_kc"):continue
                if any(f.is_file() and f.suffix.lower() in extensions for f in children(folder)):
                    counts["recognizedBooks"]+=1
                    if len(samples)<4:samples.append(str(folder.relative_to(root)))
                else:counts["unrecognized"]+=1
    return dict(counts,root=str(root),empty=empty,samples=samples,
                compatible=bool(counts["recognizedBooks"] or (counts["categories"] and not counts["unrecognized"] and not counts["filesOutside"])),
                partial=bool(counts["unrecognized"] or counts["filesOutside"]))

def setup_apply(db,args):
    formats=validate_formats(args.get("formats"))
    root=setup_folder(args.get("source"))
    mode=args.get("mode")
    created=[]
    try:
        if mode=="new":
            if any(f.name!=".DS_Store" or f.is_symlink() for f in root.iterdir()):
                raise ManagerError("Для новой библиотеки выберите пустую папку.")
            lang=clean_name(args.get("language"),"язык")
            cat=clean_name(args.get("category"),"категория")
            for p in (root/lang,root/lang/cat):
                p.mkdir();created.append(p)
        elif mode=="existing":
            report=setup_inspect(str(root),formats)
            if not report["compatible"]:
                raise ManagerError("Структура не распознана. Выберите другую папку или создайте библиотеку.")
            if report["partial"] and args.get("acceptPartial") is not True:
                raise ManagerError("Подтвердите подключение неполной структуры.")
        else:raise ManagerError("Выберите способ настройки.")
        with db:
            put_setting(db,"root",root)
            put_setting(db,"required_formats",json.dumps(formats))
            put_setting(db,"setup_done","1")
    except Exception:
        for p in reversed(created):
            try:p.rmdir()
            except OSError:pass
        raise
    return {"root":str(root)}

def root_of(db):
    s=get_setting(db,"root")
    if not s: raise ManagerError("Сначала выберите корневую папку библиотеки.")
    p=Path(s)
    if not p.is_dir(): raise ManagerError("Корневая папка недоступна. Подключите диск или выберите её снова.")
    return p.resolve(strict=True)

def locate(root, relative, depth=3, exists=True):
    if not isinstance(relative,str): raise ManagerError("Путь не указан.")
    p=PurePosixPath(relative)
    if p.is_absolute() or len(p.parts)!=depth or any(x in ("..",".") or x.startswith(".") for x in p.parts):
        raise ManagerError("Некорректный путь внутри библиотеки.")
    candidate=root.joinpath(*p.parts)
    for i in range(1,len(p.parts)+1):
        if root.joinpath(*p.parts[:i]).is_symlink(): raise ManagerError("Символьные ссылки не изменяются.")
    if exists and not candidate.is_dir(): raise ManagerError("Папка не найдена. Обновите каталог.")
    return candidate

def remote_details(b):
    # Unknown response fields are not interpreted as empty values.
    out={}
    authors=b.get("authors")
    if isinstance(authors,list) and all(isinstance(x,str) and x.strip() for x in authors):
        out["authors"]=[author_name(x) for x in authors]
    category=b.get("category")
    if isinstance(category,str) and category.strip():out["category"]=category.strip()
    formats=b.get("formats")
    if isinstance(formats,(dict,list)):
        def present(k):
            return k in formats and (not isinstance(formats,dict) or
                   isinstance(formats[k],str) and bool(formats[k].strip()))
        # Islamic Library exposes DOCX downloads under the legacy "doc" key.
        # Check the actual URL extension rather than claiming a .doc is DOCX.
        alias=formats.get("doc") if isinstance(formats,dict) else None
        aliased=False
        if isinstance(alias,str) and alias.strip():
            try:aliased=urllib.parse.unquote(urllib.parse.urlsplit(alias).path).lower().endswith(".docx")
            except ValueError:pass
        out["formats"]=[k for k in ("pdf","docx","epub") if present(k) or k=="docx" and aliased]
        if present("doc") and not aliased:
            if isinstance(formats,list) or (isinstance(alias,str) and alias.split("?",1)[0].split("#",1)[0].lower().endswith(".doc")):
                out["formats"].append("doc")
        if isinstance(formats,dict):
            url=formats.get("docx") if present("docx") else alias
            if isinstance(url,str) and url.strip():out["wordUrl"]=url
    cover=b.get("coverImage")
    if isinstance(cover,str):out["cover"]=bool(cover.strip() and "placeholder" not in cover.lower())
    return out

def check_site_word(db,b):
    idx=online_index(db)
    state=db.execute("SELECT * FROM book_state WHERE id=?",(b["id"],)).fetchone()
    online=online_status(b,dict(state) if state else {},idx,get_setting(db,"last_sync"))
    remote=online.get("remote",{})
    url=remote.get("metadata",{}).get("wordUrl")
    if not url:raise ManagerError("Сначала синхронизируйте каталог и сопоставьте книгу с сайтом.")
    origin=site_origin(get_setting(db,"admin_url"))
    absolute=urllib.parse.urljoin(origin+"/",url)
    try:
        parts=urllib.parse.urlsplit(absolute)
        port=parts.port
    except ValueError:raise ManagerError("Неизвестный адрес файла Word на сайте.")
    # Only public book storage paths, no session credentials or redirects.
    if parts.scheme!="https" or parts.username or parts.password or port not in (None,443):
        raise ManagerError("Неизвестный адрес файла Word на сайте.")
    if not ((parts.netloc==urllib.parse.urlsplit(origin).netloc and parts.path.startswith("/api/storage/r2/books/"))
        or (parts.hostname and parts.hostname.endswith(".supabase.co") and parts.path.startswith("/storage/v1/object/public/book-assets/books/"))):
        raise ManagerError("Неизвестный адрес файла Word на сайте.")
    ext=Path(urllib.parse.unquote(parts.path)).suffix.lower()
    if ext not in (".doc",".docx"):raise ManagerError("Неизвестный адрес файла Word на сайте.")
    try:
        with tempfile.TemporaryDirectory(prefix="bwm-site-word-") as tmp:
            file=Path(tmp)/("book"+ext)
            req=urllib.request.Request(absolute,headers={"Cache-Control":"no-cache","Accept":"application/octet-stream"})
            with urllib.request.build_opener(NoRedirect()).open(req,timeout=45) as response,file.open("wb") as out:
                total=0;deadline=time.monotonic()+180
                while True:
                    block=response.read(1024*1024)
                    if not block:break
                    total+=len(block)
                    if total>100*1024*1024 or time.monotonic()>deadline:raise ManagerError("Файл Word на сайте слишком большой или загрузка прервана.")
                    out.write(block)
            info=inspect_file(file,total)
            return {"actual":info.get("actualFormat") or "unknown","extension":ext,"issue":info.get("issue",""),"id":remote["id"]}
    except (OSError,ValueError,urllib.error.URLError):raise ManagerError("Не удалось проверить файл Word на сайте.")


def publication_verified(info):
    return info.get("cover") is True and set(info.get("formats",[]))=={"pdf","docx","epub"}

def online_index(db):
    rows=[]
    for r in db.execute("SELECT b.*,m.details FROM online_books b LEFT JOIN online_metadata m ON m.id=b.id"):
        item=dict(r);details=item.pop("details")
        if details:
            try:item["metadata"]=json.loads(details)
            except (TypeError,ValueError):pass
        rows.append(item)
    by_id={r["id"]:r for r in rows}; by_title={}
    for r in rows:
        by_title.setdefault((lang_code(r["language"]),norm(r["title"])),[]).append(r)
    by_loose={};by_author={}
    for r in rows:
        language=lang_code(r["language"])
        by_loose.setdefault((language,loose_title(r["title"])),[]).append(r)
        author=loose_title(comparable_author(remote_author_names(r)))
        if author:by_author.setdefault((language,author),[]).append(r)
    return by_id,by_title,by_loose,by_author

def category_key(value):
    """Treat only slash/colon folder-safe spelling and spacing as equivalent."""
    return re.sub(r"\s*[:/]\s*", "/", author_name(value))

def online_differences(b,remote):
    metadata=remote.get("metadata",{})
    changes=[]
    def different(field,local,site):
        if author_name(local)!=author_name(site):changes.append({"field":field,"local":local,"site":site})
    different("title",b["title"],remote["title"])
    if "authors" in metadata or remote["author"]:
        local_names=effective_authors(split_authors(b["author"]))
        remote_names=effective_authors(remote_author_names(remote))
        different("author",join_authors(local_names),join_authors(remote_names))
    if metadata.get("category") and category_key(b["category"])!=category_key(metadata["category"]):
        changes.append({"field":"category","local":b["category"],"site":metadata["category"]})
    if lang_code(remote["language"])!=b["languageCode"]:different("language",b["languageCode"],remote["language"])
    if "formats" in metadata:
        for k in ("pdf","docx","epub"):
            if bool((b.get("files",{}).get(k) or {}).get("size")) and k not in metadata["formats"] and not (k=="docx" and "doc" in metadata["formats"]):changes.append({"field":k,"local":"present","site":"missing"})
    if "cover" in metadata and bool((b.get("files",{}).get("png") or {}).get("size")) and not metadata["cover"]:
        changes.append({"field":"png","local":"present","site":"missing"})
    return changes

def linked_online(b,r,matched=False):
    return {"status":"published","id":r["id"],"candidates":[],"remote":r,"differences":online_differences(b,r),"matched":matched}

def online_status(b,state,idx,synced,aliases=None):
    if not synced:return {"status":"unknown","candidates":[]}
    by_id,by_title,by_loose,by_author=idx
    manual=(state or {}).get("online_id")
    if manual:
        return linked_online(b,by_id[manual]) if manual in by_id else {"status":"review","candidates":[]}
    candidates=by_title.get((b["languageCode"],norm(b["title"])),[])
    local=effective_authors(split_authors(b["author"]))
    names={comparable_author(local)} | set(aliases or ())
    exact=[r for r in candidates if comparable_author(remote_author_names(r)) in names and
           (local or "authors" in r.get("metadata",{}) or bool(r.get("author")))]
    similar=by_loose.get((b["languageCode"],loose_title(b["title"])),[])
    if len(candidates)==1 and len(exact)==1 and len(similar)==1:
        return linked_online(b,exact[0],matched=True)
    if candidates or similar:return {"status":"review","candidates":list({r["id"]:r for r in candidates+similar}.values())[:20]}
    author=loose_title(comparable_author(local))
    close=[r for r in by_author.get((b["languageCode"],author),[]) if possible_duplicate(b["title"],r["title"],b["author"],remote_author_names(r))]
    if close:return {"status":"review","candidates":close[:20]}
    return {"status":"not-found","candidates":[]}

def online_reconcile(db,root,folder,b,a,apply=False):
    idx=online_index(db)
    row=db.execute("SELECT * FROM book_state WHERE id=?",(b["id"],)).fetchone()
    linked=online_status(b,dict(row) if row else {},idx,get_setting(db,"last_sync"))
    remote=linked.get("remote")
    if not remote or remote["id"]!=a.get("onlineId") or lang_code(remote["language"])!=b["languageCode"]:
        raise ManagerError("Сначала сопоставьте книгу с сайтом на том же языке.")
    meta=remote.get("metadata",{})
    # Only adopt explicit ordered authors, not the API's potentially abbreviated display value.
    title=remote["title"];author=join_authors(effective_authors(meta["authors"])) if "authors" in meta else b["author"]
    if "authors" not in meta and remote["author"] and comparable_author(split_authors(remote["author"]))!=comparable_author(split_authors(b["author"])):
        raise ManagerError("Сайт не вернул полный список авторов. Измените сведения вручную.")
    parent=folder.parent
    if meta.get("category") and category_key(meta["category"])!=category_key(b["category"]):
        matches=[p for p in subdirs(folder.parent.parent) if category_key(p.name)==category_key(meta["category"])]
        if len(matches)!=1:raise ManagerError("Категория сайта не найдена в библиотеке. Выберите категорию вручную.")
        parent=matches[0]
    if any(len(ps)>1 for ps in file_matches(folder).values()):
        raise ManagerError("Сначала устраните повторяющиеся файлы.")
    # Local folder convention cannot encode title separators in authorless titles safely.
    if split_name(book_name(title,author))!=(title,author):
        raise ManagerError("Название сайта нельзя безопасно записать в имя папки. Измените сведения вручную.")
    target,changes=rename_plan(folder,title,author,parent)
    plan={"old":str(folder.relative_to(root)),"new":str(target.relative_to(root)),"changes":[[src.name,dst.name] for src,dst in changes]}
    token=hashlib.sha256(json.dumps([plan,remote,folder_signature(folder),get_setting(db,"last_sync")],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    if not apply:return dict(plan,token=token)
    if a.get("token")!=token:raise ManagerError("Сведения изменились. Повторите сверку.")
    path=rename_logged(db,root,folder,title,author,parent)
    with db:db.execute("INSERT INTO book_state(id,online_id) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET online_id=excluded.online_id",(b["id"],remote["id"]))
    return {"path":path}

def validate_formats(values):
    if not isinstance(values,list) or not 1<=len(values)<=20: raise ManagerError("Выберите хотя бы один обязательный формат (не более 20).")
    out=[]
    for value in values:
        k=str(value).strip().lower().lstrip(".")
        k={"doc":"docx","jpeg":"jpg"}.get(k,k)
        if not re.fullmatch(r"[a-z0-9]{1,10}",k) or k in ("kc","opf"):
            raise ManagerError("Недопустимый формат: "+k)
        if k not in out: out.append(k)
    return out

def load_formats(db):
    global FORMATS, REQUIRED
    REQUIRED=tuple(validate_formats(json.loads(get_setting(db,"required_formats",json.dumps(list(BASE_FORMATS))))))
    FORMATS=dict(BASE_FORMATS)
    FORMATS.update({k:("."+k,) for k in REQUIRED if k not in FORMATS})

def estimated_completion(b):
    stamps=[b["files"][k]["modified"]/1e9 for k in REQUIRED if b["files"].get(k)]
    stamp=max(stamps+[b["modified"]])
    return dt.datetime.fromtimestamp(stamp,dt.timezone.utc).isoformat(timespec="seconds")

def update_readiness(db,root,books,complete_scan=False):
    """Track observed transitions, without assigning today's date to the old library."""
    root=str(root)
    prior={(r["book_id"],r["birth"]):r for r in db.execute("SELECT * FROM readiness WHERE root=?",(root,))}
    initialized=bool(db.execute("SELECT 1 FROM readiness_roots WHERE root=?",(root,)).fetchone())
    requirements=",".join(sorted(REQUIRED)); observed=now(); changes=[]
    for b in books:
        r=prior.get((b["id"],b["birth"]))
        manual=r["manual_at"] if r else ""
        if not b["ready"]:
            stamp,estimated="",0
        elif r and r["ready"] and r["ready_at"]:
            stamp,estimated=r["ready_at"],r["estimated"]
        elif (not r and not initialized) or (r and r["requirements"]!=requirements):
            stamp,estimated=estimated_completion(b),1
        else:
            stamp,estimated=observed,0
        values=(int(b["ready"]),stamp,estimated,requirements,manual)
        if not r or values!=tuple(r[k] for k in ("ready","ready_at","estimated","requirements","manual_at")):
            changes.append((root,b["id"],b["birth"],*values))
        b.update(readyAt=stamp,readyAtEstimated=bool(estimated),manualPublicationAt=manual)
    with db:
        db.executemany("""INSERT INTO readiness(root,book_id,birth,ready,ready_at,estimated,requirements,manual_at) VALUES(?,?,?,?,?,?,?,?)
          ON CONFLICT(root,book_id,birth) DO UPDATE SET ready=excluded.ready,ready_at=excluded.ready_at,estimated=excluded.estimated,requirements=excluded.requirements""",changes)
        if complete_scan and not initialized:db.execute("INSERT OR IGNORE INTO readiness_roots VALUES(?)",(root,))

def manual_publication(db,root,b,published):
    if not isinstance(published,bool):raise ManagerError("Некорректный выбор.")
    if published and not b["ready"]:raise ManagerError("Книга ещё не готова.")
    update_readiness(db,root,[b])
    with db:
        db.execute("UPDATE readiness SET manual_at=? WHERE root=? AND book_id=? AND birth=?",(now() if published else "",str(root),b["id"],b["birth"]))
    return {}

def scan(db):
    load_formats(db)
    meta={"pdfTextPaused":get_setting(db,"pdf_text_paused")=="1","setupNeeded":not bool(get_setting(db,"root") or get_setting(db,"setup_done")),"formats":list(FORMATS),"requiredFormats":list(REQUIRED),"integration":{"connected":bool(get_setting(db,"sync_url") or get_setting(db,"admin_url")),"name":get_setting(db,"site_name"),"adminUrl":get_setting(db,"admin_url")}}
    root=get_setting(db,"root")
    if not root: return {"root":"","books":[],"languages":[],"synced":get_setting(db,"last_sync"),**meta}
    root=root_of(db)
    states={r["id"]:dict(r) for r in db.execute("SELECT * FROM book_state")}
    idx=online_index(db); synced=get_setting(db,"last_sync")
    books=[]; hierarchy=[]; errors=[];cache=ValidationCache(db)
    alias_rows=author_aliases(db,root); alias_index={}
    for row in alias_rows:alias_index.setdefault((row["language"],author_name(row["canonical"])),set()).add(norm(row["alias"]))
    publications={r["book_id"]:dict(r) for r in db.execute("SELECT * FROM publication WHERE site=?",(get_setting(db,"admin_url"),))}
    for lang in subdirs(root):
        categories=[]
        for cat in subdirs(lang):
            categories.append(cat.name)
            for folder in subdirs(cat):
                if folder.name.lower().endswith("_kc"): continue
                try:
                    b=book_record(root,folder,cache=cache)
                    state=states.get(b["id"],{})
                    b["priority"]=state.get("priority","normal")
                    b["online"]=online_status(b,state,idx,synced,alias_index.get((b["language"],author_name(b["author"]))))
                    publication=publications.get(b["id"])
                    if publication:
                        b["publication"]=publication["status"]
                        if publication["status"] in ("creating","partial","completing","verifying"):b["online"]={"status":"publish-error","candidates":[]}
                        elif publication["status"]=="published" and not synced:b["online"]={"status":"published","id":publication["remote_id"],"candidates":[]}
                    books.append(b)
                except (OSError,ManagerError) as e: errors.append(str(e))
        hierarchy.append({"name":lang.name,"categories":categories})
    cache.finish(prune=not errors)
    if synced and not errors and get_setting(db,"admin_url"):
        counts={}
        for b in books:
            rid=b["online"].get("id")
            if rid:counts[rid]=counts.get(rid,0)+1
        claimed={state.get("online_id") for state in states.values() if state.get("online_id")}
        with db:
            for b in books:
                online=b["online"];rid=online.get("id")
                if online.get("matched") and not any(d["field"] in ("title","author","language") for d in online.get("differences",[])) and rid not in claimed and counts.get(rid)==1 and "authors" in online.get("remote",{}).get("metadata",{}):
                    db.execute("INSERT INTO book_state(id,online_id) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET online_id=excluded.online_id",(b["id"],rid))
                    claimed.add(rid)
    update_readiness(db,root,books,complete_scan=not errors)
    counts={}
    for b in books:
        key=(b["languageCode"],norm(b["title"]),norm(b["author"]))
        counts[key]=counts.get(key,0)+1
    for b in books:
        key=(b["languageCode"],norm(b["title"]),norm(b["author"]))
        b["duplicate"]=counts[key]>1
    return {"root":str(root),"books":books,"languages":hierarchy,"synced":synced,"errors":errors,"authorAliases":alias_rows,"epubBranding":branding_settings(db)["enabled"],**meta}

# PDF text extraction is separate from the fast structural scan. No OCR, no
# file changes, no text sent anywhere; cache only counts and a revision stamp.
PDF_TEXT_WARNINGS={
    "no_text":"PDF: нет достаточного текста",
    "restricted":"PDF: извлечение текста ограничено",
    "unverified":"PDF: не удалось проверить текстовый слой",
}

def pdf_text_stamp(st):
    return ":".join(map(str,(2,st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)))

def classify_pdf_text(raw):
    if not isinstance(raw,dict):raise ValueError("invalid result")
    pages,text_pages=raw.get("pages"),raw.get("textPages")
    if type(pages) is not int or type(text_pages) is not int or not 0<=text_pages<=pages:
        raise ValueError("invalid counts")
    state=raw.get("status")
    if state=="ok" and pages>0:
        state="readable" if text_pages else "no_text"
    elif state not in ("restricted","unverified"):raise ValueError("invalid PDF status")
    return {"status":state,"pages":pages,"textPages":text_pages}

def extract_pdf_text_counts(path):
    validator=os.environ.get("BWM_PDF_VALIDATOR")
    if not validator:return {"status":"unverified","pages":0,"textPages":0}
    try:
        result=subprocess.run([validator,"--check-pdf-text",str(path)],check=True,timeout=180,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        return classify_pdf_text(json.loads(result.stdout))
    except (OSError,subprocess.SubprocessError,ValueError,TypeError):
        return {"status":"unverified","pages":0,"textPages":0}

def pdf_text_check_run(db,rel=None):
    root=root_of(db);root_identity=(root.stat().st_dev,root.stat().st_ino)
    previous={r["path"]:r["stamp"] for r in db.execute("SELECT path,stamp FROM pdf_text_cache")}
    parent=os.getppid();count=0
    def folders():
        if rel is not None:
            yield locate(root,rel);return
        for lang in subdirs(root):
            for cat in subdirs(lang):
                for folder in subdirs(cat):
                    if not folder.name.lower().endswith("_kc"):yield folder
    for folder in folders():
        if os.getppid()!=parent or get_setting(db,"root")!=str(root) or (root.stat().st_dev,root.stat().st_ino)!=root_identity:break
        if rel is None and get_setting(db,"pdf_text_paused")=="1":break
        try:
            p=choose_file(folder,file_matches(folder)["pdf"])
            if not p or not is_regular(p):continue
            st=p.stat();stamp=pdf_text_stamp(st)
            if rel is None and previous.get(str(p))==stamp:continue
            if inspect_file(p,st.st_size)["issue"]:continue
            result=extract_pdf_text_counts(p)
            if not is_regular(p) or pdf_text_stamp(p.stat())!=stamp or locate(root,str(folder.relative_to(root)))!=folder:continue
            with db:db.execute("INSERT INTO pdf_text_cache(path,stamp,result) VALUES(?,?,?) ON CONFLICT(path) DO UPDATE SET stamp=excluded.stamp,result=excluded.result",
                (str(p),stamp,json.dumps(result)))
            count+=1
        except (OSError,ManagerError,ValueError):continue
    return {"checked":count}

def get_book(db,rel,deep=False):
    root=root_of(db); folder=locate(root,rel)
    if not deep: return root,folder,book_record(root,folder)
    cache=ValidationCache(db)
    book=book_record(root,folder,cache=cache)
    cache.finish()
    return root,folder,book

def selected_file(folder,kind):
    if kind not in FORMATS: raise ManagerError("Неизвестный тип файла.")
    paths=file_matches(folder)[kind]
    p=choose_file(folder,paths)
    if not p: raise ManagerError("Файл отсутствует или найдено несколько вариантов.")
    if p.is_symlink() or not p.is_file(): raise ManagerError("Некорректный файл.")
    return p

def read_description(folder):
    try: p=selected_file(folder,"txt")
    except ManagerError:
        if file_matches(folder)["txt"]: return "", "Несколько TXT-файлов. Сначала устраните неоднозначность."
        return "", ""
    try:
        if p.stat().st_size>MAX_TEXT: return "", "TXT слишком большой для встроенного редактора."
        return p.read_text(encoding="utf-8-sig"), ""
    except UnicodeDecodeError:
        return "", "TXT не в UTF-8. Откройте исходный файл в редакторе."

def atomic_write(p,data):
    if p.is_symlink(): raise ManagerError("Символьные ссылки не изменяются.")
    fd,tmp=tempfile.mkstemp(prefix=".bookworkflow-",dir=str(p.parent))
    try:
        with os.fdopen(fd,"wb") as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        if p.exists(): os.chmod(tmp,stat.S_IMODE(p.stat().st_mode))
        os.replace(tmp,p)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def save_desc(folder,text):
    if not isinstance(text,str) or not text.strip() or len(text.encode("utf-8"))>MAX_TEXT:
        raise ManagerError("Введите непустое описание до 1 МБ.")
    paths=file_matches(folder)["txt"]
    p=choose_file(folder,paths)
    if paths and not p: raise ManagerError("Несколько TXT-файлов. Сначала устраните неоднозначность.")
    if p:
        _,warning=read_description(folder)
        if warning: raise ManagerError(warning)
    dest=p or folder/(folder.name+".txt")
    atomic_write(dest,text.encode("utf-8"))
    return dest.name

def path_collision(src,dst):
    if dst.is_symlink(): return True
    if dst.exists():
        try: return not src.samefile(dst)
        except OSError: return True
    return False

def category_folder(root,language,category,create=False):
    lang=locate(root,clean_name(language,"язык"),depth=1)
    cat=clean_name(category or UNCATEGORIZED,"категория")
    path=lang/cat
    if cat==UNCATEGORIZED and create:
        if path.is_symlink(): raise ManagerError("Символьные ссылки не изменяются.")
        path.mkdir(exist_ok=True)
    return locate(root,lang.name+"/"+cat,depth=2,exists=cat!=UNCATEGORIZED or create)

def rename_plan(folder,title,author,parent=None):
    if any(temporary_name(p.name) for p in folder.iterdir()):raise ManagerError("Закройте документ Word перед переименованием.")
    name=book_name(title,author); target=(parent or folder.parent)/name
    if path_collision(folder,target): raise ManagerError("Папка с таким названием уже существует.")
    changes=[]
    for kind,paths in file_matches(folder).items():
        src=choose_file(folder,paths)
        if not src: continue
        dest=folder/(name+src.suffix)
        if src.name==dest.name: continue
        if path_collision(src,dest): raise ManagerError("Уже существует файл: "+dest.name)
        changes.append((src,dest))
    return target,changes

def move_safe(src,dst):
    if src==dst: return
    if path_collision(src,dst): raise ManagerError("Уже существует: "+dst.name)
    if dst.exists():
        tmp=src.with_name(".bookworkflow-rename-"+os.urandom(8).hex())
        src.rename(tmp)
        try: tmp.rename(dst)
        except Exception:
            tmp.rename(src); raise
    else: src.rename(dst)

def rename_book(folder,title,author,parent=None):
    target,changes=rename_plan(folder,title,author,parent)
    done=[]
    try:
        for src,dst in changes: move_safe(src,dst); done.append((src,dst))
        move_safe(folder,target)
    except Exception as e:
        rollback=[]
        for src,dst in reversed(done):
            try: move_safe(dst,src)
            except Exception as err: rollback.append(str(err))
        raise ManagerError("Переименование не завершено: "+str(e)+(" — Внимание: "+", ".join(rollback) if rollback else ""))
    return target

def input_source(root,source,kind=None):
    p=Path(source).expanduser()
    if p.is_symlink(): raise ManagerError("Символьные ссылки не изменяются.")
    p=p.resolve(strict=True)
    if not p.is_file() or not p.stat().st_size: raise ManagerError("Выбран неподходящий или пустой файл.")
    if kind and (kind not in FORMATS or p.suffix.lower() not in FORMATS[kind]): raise ManagerError("Выбран неподходящий или пустой файл.")
    if root==p or root in p.parents: raise ManagerError("Выберите исходный файл вне библиотеки.")
    return p

def hash_file(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda:f.read(1024*1024),b""):h.update(block)
    return h.digest()

def transfer_file(src,dst):
    """No overwrite; on another volume verify a staged copy before removing source."""
    if dst.exists() or dst.is_symlink(): raise ManagerError("Файл уже существует.")
    try:
        src.rename(dst)
        return
    except OSError as e:
        if e.errno!=errno.EXDEV: raise
    fd,tmp=tempfile.mkstemp(prefix=".bookworkflow-transfer-",dir=str(dst.parent));os.close(fd)
    tmp=Path(tmp);installed=False
    try:
        before=file_stamp(src)
        shutil.copy2(str(src),str(tmp))
        if hash_file(src)!=hash_file(tmp) or before!=file_stamp(src): raise ManagerError("Исходный файл изменился при переносе.")
        if dst.exists() or dst.is_symlink(): raise ManagerError("Файл уже существует.")
        tmp.rename(dst);installed=True
        try: src.unlink()
        except OSError:
            # Original remains. Remove only our verified new copy.
            dst.unlink();installed=False;raise
    finally:
        if tmp.exists(): tmp.unlink()

def move_ready(root,folder,kind,source,replace=False):
    source=input_source(root,source,kind)
    paths=file_matches(folder)[kind];current=choose_file(folder,paths)
    if paths and (not current or len(paths)>1): raise ManagerError("Несколько файлов этого типа. Сначала устраните неоднозначность.")
    if current and not replace: raise ManagerError("Файл уже существует. Подтвердите замену.")
    dest=folder/(folder.name+source.suffix.lower())
    if dest.is_symlink() or (dest.exists() and (not current or not dest.samefile(current))): raise ManagerError("Файл уже существует.")
    backup=None
    if current:
        backup=folder/(".bookworkflow-replaced-"+os.urandom(8).hex()+"-"+current.name)
        current.rename(backup)
    try: transfer_file(source,dest)
    except Exception:
        if backup and not current.exists(): backup.rename(current)
        raise
    # Preserve the replaced file as a hidden recovery copy, not in readiness/export.
    return dest.name

def create_book(root,a):
    parent=category_folder(root,a.get("language"),a.get("category"),create=True)
    dst=parent/book_name(a.get("title"),a.get("author"))
    sources=a.get("sources",[])
    if not isinstance(sources,list) or len(sources)>50: raise ManagerError("Слишком много файлов.")
    planned=[]; kinds=set()
    for raw in sources:
        src=input_source(root,raw)
        kind=next((k for k,exts in FORMATS.items() if src.suffix.lower() in exts),None)
        if not kind: raise ManagerError("Выбран неподходящий или пустой файл.")
        if kind in kinds: raise ManagerError("Несколько файлов этого типа. Сначала устраните неоднозначность.")
        kinds.add(kind);planned.append((src,dst/(dst.name+src.suffix.lower())))
    dst.mkdir(exist_ok=False); done=[]
    try:
        for src,target in planned: transfer_file(src,target);done.append((src,target))
    except Exception:
        for src,target in reversed(done):
            if target.exists() and not src.exists():
                try: transfer_file(target,src)
                except Exception: pass
        if not any(dst.iterdir()): dst.rmdir()
        raise
    return {"path":str(dst.relative_to(root))}

def correction_plan(root,paths,code):
    if code not in ("name","extension") or not isinstance(paths,list) or len(paths)>20000: raise ManagerError("Некорректный выбор.")
    plan=[]; conflicts=[]
    for rel in dict.fromkeys(paths):
        folder=locate(root,rel)
        for kind,matches in file_matches(folder).items():
            if len(matches)!=1: continue
            src=matches[0];ext=src.suffix
            if code=="extension":
                if kind!="docx":continue
                actual=inspect_file(src,src.stat().st_size)
                ext=actual.get("correctExtension")
                if not ext or ext==src.suffix.lower():continue
                dst=src.with_suffix(ext)
            else: dst=folder/(folder.name+ext)
            if same_name(src.name,dst.name):continue
            if path_collision(src,dst):
                conflicts.append(str(src.relative_to(root)));continue
            plan.append((src,dst))
    return plan,conflicts

def archive_selection(root,paths,kinds,all_files=False):
    if not isinstance(paths,list) or not paths or len(paths)>20000:raise ManagerError("Выберите книги для экспорта.")
    if not isinstance(kinds,list) or any(k not in FORMATS for k in kinds):raise ManagerError("Неизвестный формат.")
    items=[]
    for rel in dict.fromkeys(paths):
        folder=locate(root,rel)
        if all_files:
            for parent,dirs,files in os.walk(folder,followlinks=False):
                dirs[:]=[d for d in dirs if not d.startswith(".") and not (Path(parent)/d).is_symlink()]
                for name in files:
                    p=Path(parent)/name
                    if not name.startswith(".") and not temporary_name(name) and not p.is_symlink() and p.is_file():items.append(p)
        else:
            for k,ps in file_matches(folder,include_auxiliary=True).items():
                if k in kinds:items.extend(ps)
    return items

def write_archive(root,items,target):
    dest=Path(target).expanduser()
    if dest.suffix.lower()!=".zip" or dest.is_symlink():raise ManagerError("Выберите ZIP-файл.")
    dest=dest.parent.resolve(strict=True)/dest.name
    if root==dest or root in dest.parents:raise ManagerError("Выберите место вне библиотеки.")
    fd,name=tempfile.mkstemp(prefix=".bookworkflow-export-",suffix=".zip",dir=str(dest.parent));os.close(fd)
    try:
        with zipfile.ZipFile(name,"w",compression=zipfile.ZIP_DEFLATED,allowZip64=True) as z:
            for p in items:
                if p.is_symlink() or not p.is_file():raise ManagerError("Исходный файл изменился при переносе.")
                z.write(p,str(p.relative_to(root)))
        os.replace(name,dest)
    finally:
        if os.path.exists(name):os.unlink(name)
    return {"count":len(items),"size":dest.stat().st_size,"openPath":str(dest.parent)}

def copy_ready(folder,kind,source,replace=False):
    if kind not in FORMATS: raise ManagerError("Неизвестный формат.")
    source=Path(source).expanduser().resolve(strict=True)
    if not source.is_file() or source.suffix.lower() not in FORMATS[kind] or source.stat().st_size==0:
        raise ManagerError("Выбран неподходящий или пустой файл.")
    paths=file_matches(folder)[kind]; current=choose_file(folder,paths)
    if paths and (not current or len(paths)>1): raise ManagerError("Несколько файлов этого типа. Сначала устраните неоднозначность.")
    if current and source.samefile(current): return current.name
    if current and not replace: raise ManagerError("Файл уже существует. Подтвердите замену.")
    if current and current.suffix.lower()!=source.suffix.lower(): raise ManagerError("Расширения отличаются. Замените файл через Finder, чтобы избежать потери данных.")
    dest=current or folder/(folder.name+source.suffix.lower())
    if dest.is_symlink(): raise ManagerError("Символьные ссылки не изменяются.")
    if dest.exists() and not replace: raise ManagerError("Файл уже существует.")
    fd,tmp=tempfile.mkstemp(prefix=".bookworkflow-",dir=str(folder)); os.close(fd)
    try:
        shutil.copyfile(source,tmp)
        os.replace(tmp,dest)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)
    return dest.name

def xml_q(tag): return "{"+OPF+"}"+tag

def safe_zip_path(base,rel):
    decoded=urllib.parse.unquote(rel).split("#")[0]
    if not decoded or "\\" in decoded or urllib.parse.urlsplit(decoded).scheme or decoded.startswith("/"):
        raise ManagerError("Некорректный путь EPUB.")
    # Resolve relative to OPF directory without escaping ZIP.
    parts=[]
    for piece in (base+"/"+decoded).split("/"):
        if piece in ("","."): continue
        if piece=="..":
            if not parts: raise ManagerError("Путь EPUB выходит за пределы архива.")
            parts.pop()
        else: parts.append(piece)
    return "/".join(parts)

def epub_package(z):
    names=z.namelist()
    if len(names)!=len(set(names)): raise ManagerError("EPUB содержит повторяющиеся элементы архива.")
    if z.getinfo("mimetype").file_size>128 or z.read("mimetype").strip()!=b"application/epub+zip": raise ManagerError("Не распознан EPUB.")
    if z.getinfo("META-INF/container.xml").file_size>1024*1024: raise ManagerError("Слишком большой container.xml.")
    root=ET.fromstring(z.read("META-INF/container.xml"))
    rf=next((elem for elem in root.iter() if elem.tag.rsplit("}",1)[-1]=="rootfile"),None)
    if rf is None or not rf.get("full-path"): raise ManagerError("Не найден файл пакета EPUB.")
    name=rf.get("full-path")
    if z.getinfo(name).file_size>5*1024*1024: raise ManagerError("Слишком большой OPF.")
    raw=z.read(name)
    # Preserve declared namespace prefixes where possible.
    for _,ns in ET.iterparse(io.BytesIO(raw),events=("start-ns",)):
        prefix,uri=ns
        try: ET.register_namespace(prefix,uri)
        except ValueError: pass
    package=ET.fromstring(raw)
    metadata=package.find(xml_q("metadata")); manifest=package.find(xml_q("manifest")); spine=package.find(xml_q("spine"))
    if metadata is None or manifest is None or spine is None: raise ManagerError("Некорректная структура OPF внутри EPUB.")
    return name,package,metadata,manifest,spine

def current_cover(metadata,manifest):
    legacy=next((x.get("content") for x in metadata.findall(xml_q("meta")) if x.get("name","").lower()=="cover"),None)
    marked=[x for x in manifest.findall(xml_q("item")) if "cover-image" in x.get("properties","").split()]
    if len(marked)>1: raise ManagerError("EPUB содержит несколько обозначенных обложек.")
    if marked: return marked[0]
    if legacy:
        found=next((x for x in manifest.findall(xml_q("item")) if x.get("id")==legacy),None)
        if found is None: raise ManagerError("Ссылка на обложку повреждена.")
        return found
    return None

def credit_item(z,base,manifest):
    matches=[]
    for item in manifest.findall(xml_q("item")):
        if not item.get("id","").startswith("bwm-site-credit"):continue
        path=safe_zip_path(base,item.get("href",""))
        if path not in z.namelist() or z.getinfo(path).file_size>65536:continue
        try:page=ET.fromstring(z.read(path))
        except ET.ParseError:continue
        if any(x.tag=="{"+XHTML+"}meta" and x.get("name")=="bwm-site-credit" and x.get("content")=="1" for x in page.iter()):
            matches.append(item)
    if len(matches)>1:raise ManagerError("В EPUB обнаружено несколько страниц сайта.")
    return matches[0] if matches else None

def epub_info(path):
    try:
        with zipfile.ZipFile(path) as z:
            opf,p,m,manifest,spine=epub_package(z)
            c=current_cover(m,manifest);base=str(PurePosixPath(opf).parent)
            info={"cover":False}
            if c is not None:
                f=safe_zip_path(base,c.get("href",""))
                info.update(cover=f in z.namelist() and z.getinfo(f).file_size>0,type=c.get("media-type",""))
            return info
    except Exception as e: return {"cover":False,"error":str(e)}

def unique_id(manifest,seed):
    used={x.get("id") for x in manifest}
    s=seed; n=1
    while s in used: s=seed+"-"+str(n); n+=1
    return s

def jpeg_as_png(jpg):
    if not Path("/usr/bin/sips").exists(): raise ManagerError("Замена существующей PNG-обложки требует системной утилиты macOS sips.")
    with tempfile.TemporaryDirectory() as d:
        out=Path(d)/"cover.png"
        subprocess.run(["/usr/bin/sips","-s","format","png",str(jpg),"--out",str(out)],check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        return out.read_bytes()

BRAND_DEFAULT={"enabled":False,"text":"","url":"","placement":"after_cover","section":1}
BRAND_PLACEMENTS=("after_cover","after_title","after_section","end","every_section")
BRAND_START="<!--bwm-credit-start-v1-->"
BRAND_END="<!--bwm-credit-end-v1-->"
BRAND_FOOTER=re.compile(re.escape(BRAND_START)+r'<p xmlns="'+re.escape(XHTML)+r'" class="bwm-credit" style="text-align:center; margin:2em 0 1em; font-size:0.9em;">[^<]*(?:<br/><a href="[^"]+">[^<]+</a>)?</p>'+re.escape(BRAND_END))

def validate_branding(value):
    if not isinstance(value,dict):raise ManagerError("Некорректные настройки отметки EPUB.")
    enabled=value.get("enabled",False);text=value.get("text","");url=value.get("url","");placement=value.get("placement","after_cover");section=value.get("section",1)
    if type(enabled) is not bool or not isinstance(text,str) or not isinstance(url,str) or placement not in BRAND_PLACEMENTS or type(section) is not int or not 1<=section<=10000:
        raise ManagerError("Некорректные настройки отметки EPUB.")
    text=text.strip();url=url.strip()
    if len(text)>300 or any(ord(c)<32 for c in text) or len(url)>1000 or any(ord(c)<33 for c in url) or (enabled and not text and not url):
        raise ManagerError("Введите текст до 300 символов или HTTPS-ссылку.")
    if url:
        try:
            parsed=urllib.parse.urlsplit(url)
            valid=parsed.scheme=="https" and bool(parsed.hostname) and not parsed.username and not parsed.password and not parsed.port and bool(re.fullmatch(r"[a-zA-Z0-9.-]+",parsed.hostname)) and not any(c in url for c in "\\<>")
        except ValueError:valid=False
        if not valid:raise ManagerError("Введите корректную HTTPS-ссылку.")
    return {"enabled":enabled,"text":text,"url":url,"placement":placement,"section":section}

def branding_settings(db):
    raw=get_setting(db,"epub_branding")
    return validate_branding(json.loads(raw)) if raw else dict(BRAND_DEFAULT)

def save_branding(db,value):
    settings=validate_branding(value)
    with db:put_setting(db,"epub_branding",json.dumps(settings,ensure_ascii=False))
    return settings

def site_credit_settings(db,language):
    settings=branding_settings(db)
    if not settings["enabled"]:return None
    return {**settings,"language":language if language in LANGS else "en"}

def credit_link(site):
    url=site.get("url","")
    if not url:return ""
    return '<a href="'+html.escape(url,quote=True)+'">'+html.escape(url.removeprefix("https://") if hasattr(url,"removeprefix") else url[8:])+'</a>'

def credit_page(site):
    lang=site["language"]
    name=html.escape(site.get("text",""));link=credit_link(site)
    title=name or html.escape(site.get("url",""))
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<html xmlns="{XHTML}" xml:lang="{lang}" lang="{lang}"><head><title>{title}</title>'
        '<meta name="bwm-site-credit" content="1"/><style type="text/css">body { margin: 12%; text-align: center; } '
        'h1 { font-size: 1.65em; font-weight: bold; margin-top: 2em; margin-bottom: 1em; } '
        'p { margin: 1em 0; line-height: 1.5; } a { text-decoration: underline; }</style></head>'
        f'<body><div>{("<h1>"+name+"</h1>") if name else ""}{("<p>"+link+"</p>") if link else ""}</div></body></html>').encode("utf-8")

def credit_footer(site):
    return (BRAND_START+'<p xmlns="'+XHTML+'" class="bwm-credit" style="text-align:center; margin:2em 0 1em; font-size:0.9em;">'
        +html.escape(site.get("text",""))+("<br/>"+credit_link(site) if site.get("url") else "")+"</p>"+BRAND_END)

def edit_credit_footer(raw,site=None):
    # Preserve the chapter byte-for-byte except for our marked paragraph.
    if BRAND_START.encode() not in raw and BRAND_END.encode() not in raw and site is None:return raw
    try:
        text=raw.decode("utf-8")
        declaration=re.match(r"^\ufeff?<\?xml[^?]*encoding=[\"']([^\"']+)",text,re.I)
        if declaration and declaration.group(1).lower() not in ("utf-8","utf8"):raise ValueError()
        root=ET.fromstring(raw)
        if sum(x.tag=="{"+XHTML+"}body" for x in root.iter())!=1:raise ValueError()
        clean,n=BRAND_FOOTER.subn("",text)
        if n>1 or BRAND_START in clean or BRAND_END in clean:raise ValueError()
        if site:
            endings=list(re.finditer(r"</(?:[A-Za-z_][\w.-]*:)?body\s*>",clean))
            if len(endings)!=1:raise ValueError()
            i=endings[0].start();clean=clean[:i]+credit_footer(site)+clean[i:]
        ET.fromstring(clean.encode("utf-8"))
        return clean.encode("utf-8")
    except (UnicodeError,ValueError,ET.ParseError):
        raise ManagerError("Не удалось безопасно добавить отметку в раздел EPUB.")

def new_epub_href(src,base,manifest,updates,seed,ext):
    used=set(src.namelist())|set(updates)
    for item in manifest.findall(xml_q("item")):
        used.add(safe_zip_path(base,item.get("href","")))
    n=0
    while True:
        href=seed+("-"+str(n) if n else "")+ext
        if safe_zip_path(base,href) not in used:return href
        n+=1

def ensure_credit_cover(src,opf,package,metadata,manifest,spine,cover,updates):
    base=str(PurePosixPath(opf).parent)
    if not package.get("version","").startswith(("2","3")) or any(x.get("property")=="rendition:layout" and (x.text or "").strip()=="pre-paginated" for x in metadata) or any("rendition:layout-pre-paginated" in x.get("properties","").split() for x in spine):
        raise ManagerError("Страницу сайта нельзя безопасно добавить в EPUB с фиксированной вёрсткой.")
    refs=spine.findall(xml_q("itemref"))
    if not refs:raise ManagerError("Не удалось определить первую страницу EPUB.")
    image_path=safe_zip_path(base,cover.get("href",""))
    first=next((item for item in manifest.findall(xml_q("item")) if item.get("id")==refs[0].get("idref")),None)
    if first is None:raise ManagerError("Не удалось определить первую страницу EPUB.")
    first_path=safe_zip_path(base,first.get("href",""))
    is_cover=first_path==image_path
    ambiguous=False
    if not is_cover:
        if first.get("media-type")!="application/xhtml+xml":raise ManagerError("Не удалось определить первую страницу EPUB.")
        raw=updates.get(first_path)
        if raw is None:
            if src.getinfo(first_path).file_size>2*1024*1024:raise ManagerError("Не удалось определить первую страницу EPUB.")
            raw=src.read(first_path)
        page=ET.fromstring(raw)
        body=next((x for x in page.iter() if x.tag=="{"+XHTML+"}body"),None)
        if body is None:raise ManagerError("Не удалось определить первую страницу EPUB.")
        for x in body.iter():
            tag=x.tag.rsplit("}",1)[-1].lower()
            if tag in ("img","image","svg","object","picture","iframe"):
                ambiguous=True
                for key,val in x.attrib.items():
                    if key.rsplit("}",1)[-1] in ("src","href","data"):
                        try:
                            if safe_zip_path(str(PurePosixPath(first_path).parent),val)==image_path:is_cover=True
                        except ManagerError:pass
        # Explicitly marked cover in the EPUB 2 guide can have extra text.
        guide=package.find(xml_q("guide"))
        if guide is not None:
            for x in guide:
                if x.get("type","").lower()=="cover":
                    if safe_zip_path(base,x.get("href",""))!=first_path:raise ManagerError("Не удалось определить первую страницу EPUB.")
                    is_cover=True
        if is_cover and not first.get("id","").startswith("bwm-cover-page") and (len("".join(body.itertext()).strip())>120 and not (guide is not None and any(x.get("type","").lower()=="cover" for x in guide))):
            raise ManagerError("Не удалось определить первую страницу EPUB.")
    if not is_cover:
        # Metadata-only covers are common; create an actual cover spine page.
        # Never infer that an unmarked image-heavy first page is a chapter.
        if ambiguous or first.get("id","").startswith("bwm-site-credit"):
            raise ManagerError("Не удалось определить первую страницу EPUB.")
        href=new_epub_href(src,base,manifest,updates,"bwm-cover-display",".xhtml");pid=unique_id(manifest,"bwm-cover-page")
        ET.SubElement(manifest,xml_q("item"),{"id":pid,"href":href,"media-type":"application/xhtml+xml"})
        spine.insert(0,ET.Element(xml_q("itemref"),{"idref":pid}))
        image=html.escape(cover.get("href",""),quote=True)
        updates[safe_zip_path(base,href)]=(f'<?xml version="1.0" encoding="UTF-8"?>\n<html xmlns="{XHTML}"><head><title>Cover</title></head><body style="margin:0;text-align:center;"><div><img src="{image}" alt="Cover" style="max-width:100%;max-height:100%;"/></div></body></html>').encode("utf-8")
        if package.get("version","").startswith("2"):
            guide=package.find(xml_q("guide"))
            if guide is None:guide=ET.SubElement(package,xml_q("guide"))
            ET.SubElement(guide,xml_q("reference"),{"type":"cover","title":"Cover","href":href})
    return spine.findall(xml_q("itemref"))[0].get("idref")

def title_page_ref(src,base,package,metadata,manifest,sections,updates):
    # EPUB 2 guide references and EPUB 3 navigation landmarks are preferable
    # to guessing from the filename or the text of a title page.
    targets=set()
    def add_target(directory,href):
        try:
            if href and "#" not in href:targets.add(safe_zip_path(directory,href))
        except ManagerError:pass
    guide=package.find(xml_q("guide"))
    if guide is not None:
        for ref in guide:
            if ref.get("type","").lower() in ("title-page","titlepage"):
                add_target(base,ref.get("href",""))
    for item in manifest.findall(xml_q("item")):
        if "nav" not in item.get("properties","").split():continue
        try:
            path=safe_zip_path(base,item.get("href",""))
            if src.getinfo(path).file_size>2*1024*1024:continue
            nav=ET.fromstring(src.read(path))
            for link in nav.iter("{"+XHTML+"}a"):
                if "titlepage" in link.get("{http://www.idpf.org/2007/ops}type","").split():
                    add_target(str(PurePosixPath(path).parent),link.get("href",""))
        except (ManagerError,KeyError,ET.ParseError):continue
    designated=[ref for ref,path in sections if path in targets]
    if len(designated)==1:return designated[0]
    # A marked EPUB 3 title page or a short front-matter document with the
    # book title is a useful fallback. Never insert after a lengthy chapter.
    title_nodes=metadata.findall("{http://purl.org/dc/elements/1.1/}title")
    titles={norm("".join(x.itertext())) for x in title_nodes}
    titles.discard("")
    candidates=[]
    for i,(ref,path) in enumerate(sections[:4]):
        try:
            if path in updates:raw=updates[path]
            else:
                if src.getinfo(path).file_size>2*1024*1024:continue
                raw=src.read(path)
            page=ET.fromstring(raw)
            body=page.find("{"+XHTML+"}body")
            if body is None:continue
            content=" ".join(" ".join(body.itertext()).split())
            if len(content)>500:continue
            marked=any("titlepage" in x.get("{http://www.idpf.org/2007/ops}type","").split() or "doc-titlepage" in x.get("role","").split() for x in (page,*body.iter()))
            name=norm(PurePosixPath(path).stem).replace(" ","")
            named=name in ("title","titlepage","booktitle","titletitle") or name.startswith("titlepage")
            heading=any(norm("".join(x.itertext())) in titles for x in body.iter() if x.tag.rsplit("}",1)[-1] in ("h1","h2","h3","p"))
            if marked or (named and (heading or len(content)<200)):candidates.append((2,i,ref))
            elif i==0 and heading:candidates.append((1,i,ref))
        except (KeyError,ET.ParseError,ValueError):continue
    if not candidates:return None
    candidates.sort(key=lambda v:(-v[0],v[1]))
    return candidates[0][2]

def apply_epub_branding(src,opf,package,metadata,manifest,spine,cover,updates,site):
    base=str(PurePosixPath(opf).parent)
    cover_id=ensure_credit_cover(src,opf,package,metadata,manifest,spine,cover,updates)
    credit=credit_item(src,base,manifest)
    credit_id=credit.get("id") if credit is not None else None
    if credit is not None:
        for ref in list(spine.findall(xml_q("itemref"))):
            if ref.get("idref")==credit_id:spine.remove(ref)
    items={x.get("id"):x for x in manifest.findall(xml_q("item"))}
    sections=[];seen=set()
    for ref in spine.findall(xml_q("itemref")):
        iid=ref.get("idref");item=items.get(iid)
        if item is None or iid==cover_id or ref.get("linear","yes")=="no" or item.get("media-type")!="application/xhtml+xml" or "nav" in item.get("properties","").split():
            continue
        path=safe_zip_path(base,item.get("href",""))
        if path in seen:continue
        seen.add(path);sections.append((ref,path))
    if site["placement"] in ("after_section","every_section") and not sections:
        raise ManagerError("В EPUB нет подходящих текстовых разделов.")
    for ref,path in sections:
        raw=updates.get(path)
        if raw is None:
            if src.getinfo(path).file_size>16*1024*1024:raise ManagerError("Раздел EPUB слишком большой для безопасного изменения.")
            raw=src.read(path)
        updated=edit_credit_footer(raw,site if site["placement"]=="every_section" else None)
        if updated!=raw:updates[path]=updated
    if site["placement"]=="every_section":
        # Keep an old generated page resource if any, but outside reading order.
        return {"footers":[p for _,p in sections],"page":None,"index":None}
    if credit is None:
        href=new_epub_href(src,base,manifest,updates,"bwm-site-credit",".xhtml");cid=unique_id(manifest,"bwm-site-credit")
        ET.SubElement(manifest,xml_q("item"),{"id":cid,"href":href,"media-type":"application/xhtml+xml"})
    else:
        cid=credit_id;href=credit.get("href")
    if site["placement"]=="after_cover":index=1
    elif site["placement"]=="after_title":
        title_ref=title_page_ref(src,base,package,metadata,manifest,sections,updates)
        index=list(spine).index(title_ref)+1 if title_ref is not None else 1
    elif site["placement"]=="end":index=len(spine)
    else:
        if site["section"]>len(sections):raise ManagerError("В EPUB меньше разделов, чем указано в настройках отметки.")
        index=list(spine).index(sections[site["section"]-1][0])+1
    spine.insert(index,ET.Element(xml_q("itemref"),{"idref":cid}))
    path=safe_zip_path(base,href);updates[path]=credit_page(site)
    return {"footers":[],"page":path,"index":index,"id":cid}

def verify_epub_branding(z,result):
    if result["page"]:
        opf,p,m,manifest,spine=epub_package(z)
        refs=list(spine)
        if result["index"]>=len(refs) or refs[result["index"]].get("idref")!=result["id"] or BRAND_START.encode() in z.read(result["page"]):
            raise ManagerError("Не удалось проверить отметку EPUB.")
    else:
        for path in result["footers"]:
            raw=z.read(path)
            if raw.count(BRAND_START.encode())!=1 or raw.count(BRAND_END.encode())!=1:raise ManagerError("Не удалось проверить отметку EPUB.")

def embed_cover(epub,jpg,site=None):
    if jpg is None and not site:raise ManagerError("Сначала настройте подключение.")
    jpg_data=jpg.read_bytes() if jpg else None
    if jpg_data is not None and (not jpg_data.startswith(b"\xff\xd8\xff") or len(jpg_data)>30*1024*1024):
        raise ManagerError("Выберите корректную JPEG-обложку до 30 МБ.")
    fd,tmp=tempfile.mkstemp(prefix=".bookworkflow-epub-",suffix=".epub",dir=str(epub.parent)); os.close(fd)
    try:
        with zipfile.ZipFile(epub) as src:
            if "meta-inf/signatures.xml" in {n.lower() for n in src.namelist()}: raise ManagerError("Подписанный EPUB не изменяется.")
            if "meta-inf/encryption.xml" in {n.lower() for n in src.namelist()} or any(x.flag_bits & 1 for x in src.infolist()): raise ManagerError("Зашифрованный EPUB не поддерживается.")
            opf,package,metadata,manifest,spine=epub_package(src)
            cover=current_cover(metadata,manifest)
            replacing=cover is not None
            version=package.get("version","2.0")
            base=str(PurePosixPath(opf).parent)
            updates={}
            if cover is not None:
                if not cover.get("id"):raise ManagerError("Обложка EPUB не имеет идентификатора.")
                target=safe_zip_path(base,cover.get("href",""))
                media=cover.get("media-type","")
                if target not in src.namelist(): raise ManagerError("Существующая обложка отсутствует в EPUB.")
                if jpg is not None:
                    if media=="image/jpeg": updates[target]=jpg_data
                    elif media=="image/png": updates[target]=jpeg_as_png(jpg)
                    else: raise ManagerError("Существующая обложка имеет неподдерживаемый тип "+media+". Файл не изменён.")
            else:
                if jpg is None:raise ManagerError("Сначала вставьте обложку EPUB.")
                guide=package.find(xml_q("guide"))
                if guide is not None and any(x.get("type","").lower()=="cover" for x in guide):
                    raise ManagerError("В EPUB есть нестандартная страница обложки. Для безопасной замены нужен отдельный разбор.")
                image_id=unique_id(manifest,"bwm-cover-image")
                page_id=unique_id(manifest,"bwm-cover-page")
                names=set(src.namelist()); n=1; stem="bwm-cover"
                while safe_zip_path(base,stem+".jpg") in names or safe_zip_path(base,stem+".xhtml") in names:
                    n+=1; stem="bwm-cover-"+str(n)
                image_href=stem+".jpg"; page_href=stem+".xhtml"
                cover=ET.SubElement(manifest,xml_q("item"),{"id":image_id,"href":image_href,"media-type":"image/jpeg"})
                ET.SubElement(manifest,xml_q("item"),{"id":page_id,"href":page_href,"media-type":"application/xhtml+xml"})
                spine.insert(0,ET.Element(xml_q("itemref"),{"idref":page_id}))
                if version.startswith("2"):
                    if guide is None: guide=ET.SubElement(package,xml_q("guide"))
                    ET.SubElement(guide,xml_q("reference"),{"type":"cover","title":"Cover","href":page_href})
                xhtml=('<?xml version="1.0" encoding="UTF-8"?>\n<html xmlns="'+XHTML+'"><head><title>Cover</title></head><body style="margin:0;text-align:center;"><div><img src="'+image_href+'" alt="Cover" style="max-width:100%;max-height:100%;"/></div></body></html>').encode("utf-8")
                updates[safe_zip_path(base,image_href)]=jpg_data
                updates[safe_zip_path(base,page_href)]=xhtml
            if not replacing:
                image_id=cover.get("id")
                if not image_id: raise ManagerError("Обложка EPUB не имеет идентификатора.")
                if version.startswith("3"):
                    props=cover.get("properties","").split()
                    if "cover-image" not in props: cover.set("properties"," ".join(props+["cover-image"]))
                legacy=[x for x in metadata.findall(xml_q("meta")) if x.get("name","").lower()=="cover"]
                if legacy:
                    legacy[0].set("content",image_id)
                    for item in legacy[1:]: metadata.remove(item)
                elif version.startswith("2"):
                    ET.SubElement(metadata,xml_q("meta"),{"name":"cover","content":image_id})
            if site:
                brand_result=apply_epub_branding(src,opf,package,metadata,manifest,spine,cover,updates,site)
            if site or not replacing:
                updates[opf]=ET.tostring(package,encoding="utf-8",xml_declaration=True)
            with zipfile.ZipFile(tmp,"w",allowZip64=True) as out:
                out.writestr("mimetype",b"application/epub+zip",compress_type=zipfile.ZIP_STORED)
                for item in src.infolist():
                    if item.filename=="mimetype": continue
                    if item.filename in updates:
                        out.writestr(copy.copy(item),updates.pop(item.filename))
                    else:
                        with src.open(item) as a,out.open(copy.copy(item),"w") as b: shutil.copyfileobj(a,b,1024*1024)
                for name,data in updates.items(): out.writestr(name,data,compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(tmp) as check:
            bad=check.testzip()
            if bad: raise ManagerError("Проверка нового EPUB не пройдена: "+bad)
            verified=epub_info(Path(tmp))
            if check.infolist()[0].filename!="mimetype" or not verified.get("cover"): raise ManagerError("Проверка обложки не пройдена.")
            if site:verify_epub_branding(check,brand_result)
        os.chmod(tmp,stat.S_IMODE(epub.stat().st_mode))
        os.replace(tmp,epub)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def thumb(path,limit=400):
    if path.stat().st_size>30*1024*1024: raise ManagerError("Изображение слишком большое.")
    media="image/png" if path.suffix.lower()==".png" else "image/jpeg"
    if Path("/usr/bin/sips").exists():
        with tempfile.TemporaryDirectory() as d:
            small=Path(d)/("thumb"+path.suffix)
            result=subprocess.run(["/usr/bin/sips","-Z",str(limit),str(path),"--out",str(small)],stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            if result.returncode==0 and small.exists(): data=small.read_bytes()
            else: data=path.read_bytes()
    else: data=path.read_bytes()
    if len(data)>5*1024*1024: raise ManagerError("Не удалось создать компактный предпросмотр.")
    return "data:"+media+";base64,"+base64.b64encode(data).decode("ascii")

def sync_values(db,args):
    url=str(args.get("url","")).strip().rstrip("/")
    key=str(args.get("key","")).strip()
    if not key and url==get_setting(db,"sync_url"): key=get_setting(db,"sync_key")
    view=str(args.get("view","published_books")).strip()
    parsed=urllib.parse.urlparse(url)
    if parsed.scheme!="https" or not parsed.hostname or not parsed.hostname.endswith(".supabase.co") or parsed.path or parsed.query or parsed.fragment or parsed.username or parsed.password or parsed.port:
        raise ManagerError("Укажите HTTPS Project URL вида https://project.supabase.co.")
    if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*",view): raise ManagerError("Некорректное имя представления.")
    if key.startswith("sb_publishable_"): pass
    elif key.count(".")==2:
        try:
            encoded=key.split(".")[1]; obj=json.loads(base64.urlsafe_b64decode(encoded+"="*((-len(encoded))%4)))
            if obj.get("role")!="anon": raise ValueError()
        except Exception: raise ManagerError("Разрешён только publishable или legacy anon ключ. Не используйте service_role.")
    else: raise ManagerError("Разрешён только publishable или legacy anon ключ.")
    return url,key,view

def sync_probe(db,args):
    url,key,view=sync_values(db,args)
    query=urllib.parse.urlencode({"select":"id,title,author,language","limit":1})
    req=urllib.request.Request(url+"/rest/v1/"+view+"?"+query,method="GET",headers={"apikey":key,"Accept":"application/json"})
    if key.count(".")==2:req.add_header("Authorization","Bearer "+key)
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=20) as rep:
        rows=json.loads(rep.read(1024*1024))
    if not isinstance(rows,list) or len(rows)>1 or any(not isinstance(row,dict) or row.get("id") is None or not all(isinstance(row.get(k),str) for k in ("title","author","language")) for row in rows):
        raise ManagerError("Ожидаются поля id, title, author, language.")
    return {"hasBooks":bool(rows)}

def store_sync_config(db,args,url,key,view):
    if get_setting(db,"admin_url") or (get_setting(db,"sync_url"),get_setting(db,"sync_view","published_books")) != (url,view):
        db.execute("DELETE FROM online_books")
        db.execute("UPDATE book_state SET online_id=NULL")
        put_setting(db,"last_sync","")
    put_setting(db,"admin_url","");put_setting(db,"site_name",str(args.get("name",get_setting(db,"site_name"))).strip()[:100]);put_setting(db,"sync_url",url);put_setting(db,"sync_key",key);put_setting(db,"sync_view",view)

def sync_config(db,args):
    url,key,view=sync_values(db,args)
    with db:store_sync_config(db,args,url,key,view)
    return True

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ManagerError("Переадресация API запрещена.")

def fetch_sync_rows(url,key,view):
    opener=urllib.request.build_opener(NoRedirect())
    rows=[]; offset=0; ids=set()
    while True:
        query=urllib.parse.urlencode({"select":"id,title,author,language","order":"id.asc","limit":500,"offset":offset})
        req=urllib.request.Request(url+"/rest/v1/"+view+"?"+query,method="GET",headers={"apikey":key,"Accept":"application/json","Prefer":"count=exact"})
        if key.count(".")==2: req.add_header("Authorization","Bearer "+key)
        with opener.open(req,timeout=20) as rep:
            result=json.loads(rep.read(20*1024*1024))
        if not isinstance(result,list): raise ManagerError("Неверный формат опубликованного каталога.")
        if not result: break
        for row in result:
            if not isinstance(row,dict) or not all(k in row and row[k] is not None for k in ("id","title","author","language")):
                raise ManagerError("Ожидаются поля id, title, author, language.")
            rid=str(row["id"])
            if rid in ids: raise ManagerError("Повторяющийся идентификатор опубликованной книги.")
            if not all(isinstance(row[k],str) for k in ("title","author","language")): raise ManagerError("Название, автор и язык должны быть строками.")
            ids.add(rid); rows.append((rid,row["title"],row["author"],row["language"]))
        offset+=len(result)
        if offset>100000: raise ManagerError("Непредвиденно большой каталог.")
    if not rows: raise ManagerError("Опубликованный каталог вернул 0 книг. Проверьте представление и права; старый результат сохранён.")
    return rows

def store_sync_rows(db,rows):
    db.execute("DELETE FROM online_books")
    db.executemany("INSERT INTO online_books VALUES(?,?,?,?)",rows)
    put_setting(db,"last_sync",now())

def sync_connect(db,args):
    """Validate and download before changing any saved connection or cached records."""
    url,key,view=sync_values(db,args)
    rows=fetch_sync_rows(url,key,view)
    with db:
        store_sync_config(db,args,url,key,view)
        store_sync_rows(db,rows)
    return {"count":len(rows),"synced":get_setting(db,"last_sync")}

def sync_remote(db):
    url=get_setting(db,"sync_url"); key=get_setting(db,"sync_key"); view=get_setting(db,"sync_view","published_books")
    if not url or not key: raise ManagerError("Сначала настройте подключение.")
    rows=fetch_sync_rows(url,key,view)
    with db:store_sync_rows(db,rows)
    return {"count":len(rows),"synced":get_setting(db,"last_sync")}

def journal(db, label, old="", new="", stamp=""):
    with db:
        db.execute("INSERT INTO operations(label,old_path,new_path,stamp,created) VALUES(?,?,?,?,?)",(label,old,new,stamp,now()))

def folder_signature(folder):
    # Record names and revisions (including hidden backups) for a conservative undo.
    h=hashlib.sha256()
    for p in sorted(folder.iterdir(),key=lambda p:p.name):
        st=p.lstat()
        h.update(json.dumps([p.name,st.st_ino,st.st_size,st.st_mtime_ns],ensure_ascii=False).encode())
    return h.hexdigest()

def rename_logged(db,root,folder,title,author,parent=None):
    old=str(folder.relative_to(root))
    canonical=all(same_name(p.stem,folder.name) for ps in file_matches(folder).values() for p in ps)
    dst=rename_book(folder,title,author,parent)
    new=str(dst.relative_to(root))
    if old!=new:journal(db,"rename" if canonical else "rename-manual",old,new,folder_signature(dst))
    return new

def undo_rename(db):
    row=db.execute("SELECT * FROM operations WHERE label='rename' AND undone=0 ORDER BY id DESC LIMIT 1").fetchone()
    if not row:raise ManagerError("Нет изменений для отмены.")
    root=root_of(db);folder=locate(root,row["new_path"])
    old=locate(root,row["old_path"],exists=False)
    if folder_signature(folder)!=row["stamp"] or old.exists() or not old.parent.is_dir():
        raise ManagerError("Папка изменилась. Безопасная отмена невозможна.")
    title,author=split_name(old.name)
    dst=rename_book(folder,title,author,old.parent)
    with db:db.execute("UPDATE operations SET undone=1 WHERE id=?",(row["id"],))
    return {"path":str(dst.relative_to(root))}

def word_audit_item(folder):
    docs=actual_matches(folder,"docx")
    if not docs:return {"state":"missing"}
    if len(docs)!=1 or not is_regular(docs[0]):return {"state":"review","reason":"Несколько файлов этого типа. Сначала устраните неоднозначность."}
    src=docs[0]
    if locked(folder):return {"state":"review","reason":"Закройте документ Word перед преобразованием."}
    result=inspect_file(src,src.stat().st_size);actual=result.get("actualFormat")
    if result.get("severity")=="error" and result.get("issue"):actual=""
    state="ok" if actual=="docx" and src.suffix.lower()==".docx" else "rename" if actual=="docx" else "convert" if actual=="doc" else "review"
    return {"state":state,"actual":actual,"name":src.name,"reason":result.get("issue",""),"stamp":file_stamp(src)}

def word_audit(root,paths):
    if not isinstance(paths,list) or len(paths)>20000 or any(not isinstance(p,str) for p in paths):raise ManagerError("Некорректный выбор.")
    result=[]
    for rel in dict.fromkeys(paths):
        try:item=word_audit_item(locate(root,rel))
        except (OSError,ManagerError,ValueError) as e:item={"state":"review","reason":str(e)}
        result.append(dict(item,path=rel))
    return {"items":result}

def convert_word(folder,expected=None):
    item=word_audit_item(folder)
    if expected is not None and item.get("stamp")!=expected:raise ManagerError("Файлы изменились после проверки. Повторите проверку.")
    if item["state"]=="ok":return False
    src=folder/item["name"] if item.get("name") else None
    if not src or (item["state"] not in ("convert","rename") and not (expected is None and item.get("actual") in ("rtf","html","odt"))):
        raise ManagerError(item.get("reason") or "Не распознан формат Word")
    actual=item["actual"]
    if actual=="docx":
        safe_auto_rename(src,src.with_suffix(".docx"));return True
    dest=folder/(folder.name+".docx")
    if target_conflict(src,dest):raise ManagerError("Файл уже существует.")
    before=file_stamp(src)
    # Stage on the same volume and in Word's own cache for macOS sandbox access.
    with tempfile.TemporaryDirectory(prefix=".bwm-word-",dir=str(folder)) as tmp:
        work=Path(tmp); staged=work/("bwm-"+os.urandom(8).hex()+"."+actual); shutil.copy2(src,staged)
        out=work/"output";out.mkdir();converted=out/(staged.stem+".docx")
        try:run_word_docx(staged,converted,work)
        except (subprocess.SubprocessError,OSError):raise ManagerError("Конвертация не удалась. Исходный файл сохранён.")
        if not is_regular(converted) or inspect_file(converted,converted.stat().st_size).get("actualFormat")!="docx":
            raise ManagerError("Конвертация не удалась. Исходный файл сохранён.")
        if locked(folder) or not is_regular(src) or file_stamp(src)!=before or actual_matches(folder,"docx")!=[src] or target_conflict(src,dest):
            raise ManagerError("Файл уже существует или изменился.")
        backup=folder/(".bookworkflow-converted-"+os.urandom(8).hex()+"-"+src.stem+"."+actual)
        rename_exclusive(src,backup)
        try:rename_exclusive(converted,dest)
        except Exception:
            if not src.exists():rename_exclusive(backup,src)
            raise
    return True


def filename_key(name):
    return unicodedata.normalize("NFC",name).casefold()

def actual_matches(folder,kind):
    # Hidden work files are excluded; symlinks or non-regular entries still block an automatic operation.
    paths=[p for p in folder.iterdir() if not p.name.startswith(".") and not temporary_name(p.name)
           and p.suffix.lower() in BASE_FORMATS[kind]]
    return word_roles(folder,paths)[0] if kind=="docx" else paths

def is_regular(p):
    return not p.is_symlink() and p.is_file()

def locked(folder):
    return any(temporary_name(p.name) for p in folder.iterdir())

def target_conflict(src,dst):
    return any(p != src and filename_key(p.name)==filename_key(dst.name) for p in dst.parent.iterdir())

def rename_exclusive(src,dst):
    """Never overwrite a concurrent destination. macOS supports an exclusive rename."""
    if sys.platform=="darwin":
        import ctypes
        libc=ctypes.CDLL(None,use_errno=True)
        func=libc.renamex_np
        func.argtypes=[ctypes.c_char_p,ctypes.c_char_p,ctypes.c_uint]
        func.restype=ctypes.c_int
        if func(os.fsencode(src),os.fsencode(dst),4)!=0:
            err=ctypes.get_errno()
            raise OSError(err,os.strerror(err),str(dst))
    else:
        # Same-volume regular files only; link fails atomically if destination exists.
        os.link(src,dst)
        try: src.unlink()
        except OSError:
            dst.unlink()
            raise

def safe_auto_rename(src,dst):
    if src==dst or same_name(src.name,dst.name):return
    if not is_regular(src) or target_conflict(src,dst):raise ManagerError("Файл уже существует или изменился.")
    if dst.exists():
        if not src.samefile(dst):raise ManagerError("Файл уже существует или изменился.")
        # Case-only rename on a case-insensitive volume.
        tmp=src.with_name(".bookworkflow-rename-"+os.urandom(8).hex())
        rename_exclusive(src,tmp)
        try:rename_exclusive(tmp,dst)
        except Exception:
            rename_exclusive(tmp,src)
            raise
    else:rename_exclusive(src,dst)

def safe_cover_candidate(epub,jpg):
    if not is_regular(epub) or not is_regular(jpg) or jpg.stat().st_size>30*1024*1024:return False
    # A silent, automatic insertion must not replace any existing or ambiguous cover.
    if inspect_file(jpg,jpg.stat().st_size)["issue"]:return False
    with jpg.open("rb") as f:
        if jpg.stat().st_size<4:return False
        f.seek(-2,os.SEEK_END)
        if f.read()!=b"\xff\xd9":return False
    try:
        with zipfile.ZipFile(epub) as z:
            names=z.namelist()
            if any(n.lower() in ("meta-inf/signatures.xml","meta-inf/encryption.xml") for n in names) or any(x.flag_bits&1 for x in z.infolist()):return False
            opf,package,metadata,manifest,spine=epub_package(z)
            if not package.get("version","").startswith(("2","3")) or current_cover(metadata,manifest) is not None:return False
            # A reference or a resource already suggesting a cover is for manual review.
            guide=package.find(xml_q("guide"))
            if guide is not None and any("cover" in x.get("type","").lower() for x in guide):return False
            if any("cover" in (x.get("id","")+" "+x.get("href","")).lower() or x.get("media-type","").startswith("image/") for x in manifest):return False
            # If an unmarked cover might already be present, leave it for manual review.
            first=next((x.get("idref") for x in spine if x.get("linear","yes")!="no"),None)
            item=next((x for x in manifest if x.get("id")==first),None)
            if item is None or item.get("media-type")!="application/xhtml+xml":return False
            path=safe_zip_path(str(PurePosixPath(opf).parent),item.get("href",""))
            if z.getinfo(path).file_size>2*1024*1024:return False
            page=ET.fromstring(z.read(path))
            if any(x.tag.rsplit("}",1)[-1].lower() in ("img","image","svg","object","iframe","picture") or any("cover" in v.lower() for k,v in x.attrib.items() if k.rsplit("}",1)[-1] in ("type","class","id","role")) for x in page.iter()):return False
            return True
    except (OSError,ValueError,zipfile.BadZipFile,ET.ParseError,ManagerError,KeyError,RuntimeError):return False

def auto_fix_book_plan(folder,code="all",cache=None):
    if code not in ("all","name","extension","cover"):raise ManagerError("Некорректный выбор.")
    if locked(folder):return None
    groups={k:actual_matches(folder,k) for k in BASE_FORMATS}
    moves=[];cover=None
    for kind,files in groups.items():
        if len(files)!=1 or not is_regular(files[0]):continue
        src=files[0]
        mismatch=not same_name(src.stem,folder.name)
        if not ((code in ("all","name") and mismatch) or (code in ("all","extension") and kind=="docx")):continue
        st=src.stat()
        result=cache.check(src,st) if cache is not None else inspect_file(src,st.st_size)
        actual=result.get("actualFormat")
        ext=result.get("correctExtension")
        extension=kind=="docx" and actual in ("doc","docx") and ext in (".doc",".docx") and ext!=src.suffix.lower()
        missing_cover=kind=="epub" and result.get("epubCheck") and not result["epubCheck"].get("error") and not result["epubCheck"].get("cover")
        if result["issue"] and not extension and not missing_cover:continue
        rename_name=mismatch and code in ("all","name")
        rename_ext=extension and code in ("all","extension")
        if not (rename_name or rename_ext):continue
        dst=folder/((folder.name if rename_name else src.stem)+(ext if rename_ext else src.suffix))
        if target_conflict(src,dst):continue
        moves.append({"src":src.name,"dst":dst.name,"name":rename_name,"extension":rename_ext,"stamp":file_stamp(src)})
    if code in ("all","cover") and len(groups["epub"])==len(groups["jpg"])==1:
        epub,jpg=groups["epub"][0],groups["jpg"][0]
        if safe_cover_candidate(epub,jpg):
            cover={"epub":epub.name,"jpg":jpg.name}
    if not moves and not cover:return None
    content={"moves":moves,"cover":cover,"code":code,"stamp":folder_signature(folder)}
    content["token"]=hashlib.sha256(json.dumps(content,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
    return content

def auto_fix_plan(root,paths,code,cache=None):
    if not isinstance(paths,list) or len(paths)>20000:raise ManagerError("Некорректный выбор.")
    jobs=[];names=extensions=covers=0;skipped=0
    for rel in dict.fromkeys(paths):
        try:plan=auto_fix_book_plan(locate(root,rel),code,cache)
        except (OSError,ManagerError,ValueError):plan=None
        if not plan:
            skipped+=1;continue
        n=sum(x["name"] for x in plan["moves"]);e=sum(x["extension"] for x in plan["moves"]);c=int(bool(plan["cover"]))
        names+=n;extensions+=e;covers+=c
        jobs.append({"path":rel,"token":plan["token"],"count":n+e+c})
    return {"jobs":jobs,"names":names,"extensions":extensions,"covers":covers,"skipped":skipped}

def insert_cover_backup(folder,epub,jpg,site=None):
    return embed_cover_backup(folder,epub,jpg,automatic=True,site=site)

def embed_cover_backup(folder,epub,jpg,automatic=False,site=None):
    if automatic and not safe_cover_candidate(epub,jpg):raise ManagerError("Обложку нужно проверить вручную.")
    if not is_regular(epub) or locked(folder) or actual_matches(folder,"epub")!=[epub] or (jpg is not None and (not is_regular(jpg) or actual_matches(folder,"jpg")!=[jpg])):
        raise ManagerError("Несколько файлов этого типа. Сначала устраните неоднозначность.")
    if jpg is not None and jpg.stat().st_size>30*1024*1024:raise ManagerError("Выберите корректную JPEG-обложку до 30 МБ.")
    before=file_stamp(epub);jpg_before=file_stamp(jpg) if jpg else None
    def jpg_changed():return jpg is not None and (not is_regular(jpg) or file_stamp(jpg)!=jpg_before)
    with tempfile.TemporaryDirectory(prefix=".bwm-cover-",dir=str(folder)) as work:
        staged=Path(work)/"book.epub";shutil.copy2(epub,staged)
        embed_cover(staged,jpg,site)
        info=epub_info(staged)
        if not info.get("cover") or locked(folder) or not is_regular(epub) or file_stamp(epub)!=before or jpg_changed():
            raise ManagerError("Файл уже существует или изменился.")
        backup=folder/(".bookworkflow-cover-"+os.urandom(8).hex()+".epub")
        # Backup must be complete before the original is replaced.
        shutil.copy2(epub,backup)
        if hash_file(backup)!=hash_file(epub) or file_stamp(epub)!=before or locked(folder):
            raise ManagerError("Файл уже существует или изменился.")
        if jpg_changed():raise ManagerError("Файл уже существует или изменился.")
        os.replace(staged,epub)

def auto_fix_apply(db,root,jobs,code):
    if not isinstance(jobs,list) or len(jobs)>50:raise ManagerError("Некорректный выбор.")
    count=0;failures=[]
    for job in jobs:
        rel=job.get("path","")
        try:
            folder=locate(root,rel)
            plan=auto_fix_book_plan(folder,code)
            if not plan or plan["token"]!=job.get("token"):
                raise ManagerError("Файлы изменились после проверки. Повторите проверку.")
            changes=0
            # The cover is processed before file renames, using the previewed paths.
            if plan["cover"]:
                try:
                    insert_cover_backup(folder,folder/plan["cover"]["epub"],folder/plan["cover"]["jpg"],site_credit_settings(db,lang_code(folder.parent.parent.name)));changes+=1
                    for move in plan["moves"]:
                        if move["src"]==plan["cover"]["epub"]:move["stamp"]=file_stamp(folder/move["src"])
                except Exception as e:failures.append({"path":rel,"error":str(e)})
            for move in plan["moves"]:
                try:
                    if locked(folder):raise ManagerError("Закройте документ Word перед переименованием.")
                    source=folder/move["src"]
                    if not is_regular(source) or file_stamp(source)!=move["stamp"]:raise ManagerError("Файлы изменились после проверки. Повторите проверку.")
                    safe_auto_rename(source,folder/move["dst"])
                    changes+=int(move["name"])+int(move["extension"])
                except Exception as e:failures.append({"path":rel,"error":str(e)})
            count+=changes
            if changes:journal(db,"auto-fix",rel)
        except (OSError,ManagerError,ValueError) as e:failures.append({"path":rel,"error":str(e)})
    return {"count":count,"failures":failures}

def pdf_source(folder):
    if actual_matches(folder,"pdf"):raise ManagerError("PDF уже существует. Он не будет заменён.")
    docs=actual_matches(folder,"docx")
    if len(docs)!=1 or not is_regular(docs[0]):raise ManagerError("Нужен один исходный DOC или DOCX.")
    if locked(folder):raise ManagerError("Закройте документ Word перед преобразованием.")
    src=docs[0]; st=src.stat()
    result=inspect_file(src,st.st_size);actual=result.get("actualFormat")
    if actual not in ("doc","docx"):raise ManagerError("Не распознан формат Word")
    if actual=="docx":
        # A staged document cannot reliably resolve linked images/objects. Never silently omit them.
        with zipfile.ZipFile(src) as z:
            for item in z.infolist():
                if item.filename.endswith(".rels"):
                    if item.file_size>2*1024*1024:raise ManagerError("Проверьте документ Word вручную.")
                    for rel in ET.fromstring(z.read(item)):
                        if rel.get("TargetMode","").lower()=="external" and not rel.get("Type","").endswith("/hyperlink"):
                            raise ManagerError("Документ содержит внешние ссылки на файлы. Сохраните PDF в Word вручную.")
                if item.filename.lower().endswith("vbaproject.bin"):raise ManagerError("Проверьте документ Word вручную.")
    return src,actual

def find_word_application():
    return next((p for p in [Path("/Applications/Microsoft Word.app"),Path.home()/"Applications/Microsoft Word.app"] if p.is_dir()),None)

def word_cache_directory(home=None):
    """Use Word's existing sandbox cache; never manufacture a container or follow a symlink out of it."""
    home=Path(home) if home is not None else Path.home()
    container=home/"Library"/"Containers"/"com.microsoft.Word"
    data=container/"Data"
    library=data/"Library"
    cache=library/"Caches"
    for part in (container,data,library):
        if part.is_symlink() or not part.is_dir():
            raise ManagerError("Откройте Microsoft Word один раз и повторите создание PDF. Не найдена временная папка Word.")
    if cache.is_symlink():
        raise ManagerError("Временная папка Word недоступна. Исходник сохранён.")
    try:
        cache.mkdir(mode=0o700,exist_ok=True)
        if not cache.is_dir() or cache.stat().st_uid!=os.getuid():
            raise OSError("Invalid Word cache directory")
        cache.resolve().relative_to(container.resolve())
    except (OSError,ValueError):
        raise ManagerError("Временная папка Word недоступна. Исходник сохранён.")
    return cache

def run_word_pdf(staged,output,work):
    return run_word_export(staged,output,work,"pdf")

def run_word_docx(staged,output,work):
    return run_word_export(staged,output,work,"docx")

# Save As changes the document name and can invalidate a previously returned
# Word document reference. Resolve it anew by the unique staged filename; never
# close active document, every document, or an unrelated user document.
WORD_DOCUMENT_HANDLERS = """on findOwned(ownedNames)
tell application id "com.microsoft.Word"
repeat with docIndex from 1 to (count of documents)
set currentName to name of document docIndex as text
if ownedNames contains currentName then return currentName
end repeat
end tell
return ""
end findOwned

on closeOwned(ownedNames)
if application id "com.microsoft.Word" is not running then return "BWM_CLOSED"
with timeout of 40 seconds
repeat 8 times
set currentName to my findOwned(ownedNames)
if currentName is "" then return "BWM_CLOSED"
tell application id "com.microsoft.Word"
close document currentName saving no
end tell
end repeat
if my findOwned(ownedNames) is "" then return "BWM_CLOSED"
end timeout
error "BWM temporary document remains open"
end closeOwned
"""

def word_export_script(kind):
    fmt="format PDF" if kind=="pdf" else "format document default"
    return WORD_DOCUMENT_HANDLERS+"""on run argv
set src to POSIX file (item 1 of argv) as text
set dst to POSIX file (item 2 of argv) as text
set ownedNames to {item 3 of argv, item 4 of argv, item 5 of argv}
if my findOwned(ownedNames) is not "" then error "BWM temporary name already open"
with timeout of 270 seconds
tell application id "com.microsoft.Word"
open file name src
end tell
set currentName to my findOwned(ownedNames)
if currentName is "" then error "BWM temporary document not found"
tell application id "com.microsoft.Word"
save as document currentName file name dst file format """+fmt+"""
end tell
end timeout
return my closeOwned(ownedNames)
end run"""

def word_cleanup_script():
    return WORD_DOCUMENT_HANDLERS+"""on run argv
return my closeOwned(argv)
end run"""

def word_closed(result):
    # osascript emits the value returned by the handler (not merely an exit code).
    return getattr(result,"stdout",b"").strip()==b"BWM_CLOSED"

def run_word_export(staged,output,work,kind):
    word=find_word_application()
    if word:
        cache=word_cache_directory()
        try:
            temp=tempfile.TemporaryDirectory(prefix="BookWorkflowManager-"+kind.upper()+"-",dir=str(cache))
        except OSError:
            raise ManagerError("Временная папка Word недоступна. Исходник сохранён.")
        with temp as directory:
            private=Path(directory)
            # Allocate a new unguessably unique name for both Word representations.
            # The old input and the new DOCX/PDF can have different document names.
            stem="bwm-"+os.urandom(16).hex()
            word_staged=private/(stem+staged.suffix)
            word_output=private/(stem+output.suffix)
            names=[word_staged.name,stem,word_output.name]
            shutil.copyfile(staged,word_staged)
            try:
                result=subprocess.run(["/usr/bin/osascript","-e",word_export_script(kind),str(word_staged),str(word_output)]+names,timeout=360,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                if not word_closed(result):raise ManagerError("Word не подтвердил закрытие временного документа.")
            except (subprocess.SubprocessError,OSError,ManagerError):
                # A failed or timed-out command may have already opened/saved
                # the book. Run a separate, narrowly targeted cleanup command.
                # Stop this batch even after successful cleanup; the initial
                # failure may involve a protected-view window or unexpected name.
                try:
                    cleanup=subprocess.run(["/usr/bin/osascript","-e",word_cleanup_script()]+names,timeout=70,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
                    if not word_closed(cleanup):raise ManagerError("Word не подтвердил закрытие временного документа.")
                except (subprocess.SubprocessError,OSError,ManagerError):
                    raise WordBatchStop("Word не подтвердил закрытие временного документа. Операция остановлена. Исходник сохранён. Проверьте окна Word.")
                raise WordBatchStop("Word не завершил преобразование. Операция остановлена. Исходник сохранён. Проверьте окна Word.")
            if not is_regular(word_output) or not word_output.stat().st_size:
                raise ManagerError("Не удалось проверить созданный файл.")
            # Only install validated output, after Word has confirmed all owned
            # temporary documents are closed. Other documents remain untouched.
            shutil.copyfile(word_output,output)
        return "Word"
    libre=next((p for p in [Path("/Applications/LibreOffice.app/Contents/MacOS/soffice"),Path.home()/"Applications/LibreOffice.app/Contents/MacOS/soffice"] if p.is_file()),None)
    if libre:
        subprocess.run([str(libre),"-env:UserInstallation="+(work/"profile").as_uri(),"--headless","--convert-to",("pdf:writer_pdf_Export" if kind=="pdf" else "docx:Office Open XML Text"),"--outdir",str(output.parent),str(staged)],timeout=300,check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        return "LibreOffice"
    raise ManagerError("Установите Microsoft Word или LibreOffice.")

def verify_created_pdf(output):
    if not is_regular(output) or inspect_file(output,output.stat().st_size)["issue"]:
        raise ManagerError("Не удалось проверить созданный PDF.")
    validator=os.environ.get("BWM_PDF_VALIDATOR")
    if sys.platform=="darwin":
        if not validator:raise ManagerError("Не удалось проверить созданный PDF.")
        try:subprocess.run([validator,"--validate-pdf",str(output)],check=True,timeout=60,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        except (subprocess.SubprocessError,OSError):raise ManagerError("Не удалось проверить созданный PDF.")

def create_pdf(folder):
    src,actual=pdf_source(folder);before=file_stamp(src)
    dest=folder/(folder.name+".pdf")
    # Staging on the same volume permits a final no-overwrite atomic rename.
    with tempfile.TemporaryDirectory(prefix=".bookworkflow-pdf-",dir=str(folder)) as tmp:
        work=Path(tmp);staged=work/("bwm-"+os.urandom(8).hex()+"."+actual);shutil.copy2(src,staged)
        out=work/"out";out.mkdir();converted=out/(staged.stem+".pdf")
        try:
            engine=run_word_pdf(staged,converted,work)
        except (subprocess.SubprocessError,OSError):
            raise ManagerError("Не удалось создать PDF. Проверьте Word и разрешение автоматизации macOS. Исходник сохранён.")
        verify_created_pdf(converted)
        if locked(folder) or not is_regular(src) or file_stamp(src)!=before or actual_matches(folder,"pdf"):
            raise ManagerError("Файл уже существует или изменился.")
        rename_exclusive(converted,dest)
    return {"name":dest.name,"engine":engine}


# Local PSD template importer: only the 8-bit RGB flat-front layer convention is
# supported. It extracts the actual artwork-independent background, shadows,
# cover silhouette and highlights. Smart-object artwork is never copied.
MOCKUP_INVALID="Шаблон PSD не поддерживается. Нужны слои Background, Shadows, Cover и Highlights."
MOCKUP_MAX=64*1024*1024

def psd_take(f,n):
    if n<0 or n>MOCKUP_MAX:raise ManagerError(MOCKUP_INVALID)
    b=f.read(n)
    if len(b)!=n:raise ManagerError(MOCKUP_INVALID)
    return b

def psd_unpack(f,fmt):
    fmt=">"+fmt
    return struct.unpack(fmt,psd_take(f,struct.calcsize(fmt)))

def psd_packbits(data,width):
    out=bytearray();i=0
    while i<len(data):
        n=data[i];i+=1
        if n<=127:
            take=n+1
            if i+take>len(data):raise ManagerError(MOCKUP_INVALID)
            out.extend(data[i:i+take]);i+=take
        elif n!=128:
            if i>=len(data):raise ManagerError(MOCKUP_INVALID)
            out.extend(bytes([data[i]])*(257-n));i+=1
        if len(out)>width:raise ManagerError(MOCKUP_INVALID)
    if len(out)!=width:raise ManagerError(MOCKUP_INVALID)
    return bytes(out)

def psd_channel(blob,w,h):
    if not (0<w<=4096 and 0<h<=4096 and w*h<=8000000):raise ManagerError(MOCKUP_INVALID)
    f=io.BytesIO(blob);compression,=psd_unpack(f,"H")
    if compression==0:out=psd_take(f,w*h)
    elif compression==1:
        sizes=psd_unpack(f,str(h)+"H")
        out=b"".join(psd_packbits(psd_take(f,n),w) for n in sizes)
    elif compression==2:
        dec=zlib.decompressobj()
        out=dec.decompress(f.read(),w*h+1)
        if len(out)!=w*h or not dec.eof or dec.unconsumed_tail:raise ManagerError(MOCKUP_INVALID)
    else:raise ManagerError(MOCKUP_INVALID)
    if compression!=2 and f.read(1):raise ManagerError(MOCKUP_INVALID)
    return out

def psd_rect(box):
    top,left,bottom,right=box
    return left,top,right-left,bottom-top

def psd_template_records(source):
    if source.stat().st_size>MOCKUP_MAX or source.stat().st_size<26:raise ManagerError(MOCKUP_INVALID)
    with source.open("rb") as f:
        sig,version,reserved,channels,h,w,depth,mode=psd_unpack(f,"4sH6sHIIHH")
        if (sig,version,depth,mode)!=(b"8BPS",1,8,3) or not (32<=w<=2048 and 32<=h<=2048 and w*h<=4000000):
            raise ManagerError(MOCKUP_INVALID)
        for _ in range(2):
            size,=psd_unpack(f,"I");psd_take(f,size)
        total,=psd_unpack(f,"I");section_end=f.tell()+total
        length,=psd_unpack(f,"I");end=f.tell()+length
        if not length or end>section_end or section_end>source.stat().st_size:raise ManagerError(MOCKUP_INVALID)
        count,=psd_unpack(f,"h");count=abs(count)
        if not 1<=count<=128:raise ManagerError(MOCKUP_INVALID)
        layers=[]
        for _ in range(count):
            rect=psd_rect(psd_unpack(f,"4i"))
            num,=psd_unpack(f,"H")
            if num>16:raise ManagerError(MOCKUP_INVALID)
            chans=[psd_unpack(f,"hI") for _ in range(num)]
            sig,blend,opacity,clipping,flags,_=psd_unpack(f,"4s4sBBBB")
            if sig!=b"8BIM":raise ManagerError(MOCKUP_INVALID)
            extra,=psd_unpack(f,"I");stop=f.tell()+extra
            if stop>end or extra<12:raise ManagerError(MOCKUP_INVALID)
            masklen,=psd_unpack(f,"I")
            if f.tell()+masklen+4>stop:raise ManagerError(MOCKUP_INVALID)
            mask=psd_take(f,masklen)
            n,=psd_unpack(f,"I")
            if f.tell()+n+1>stop:raise ManagerError(MOCKUP_INVALID)
            psd_take(f,n)
            pos=f.tell();n,=psd_unpack(f,"B")
            if pos+((n+4)//4)*4>stop:raise ManagerError(MOCKUP_INVALID)
            name=psd_take(f,n).decode("mac_roman","replace")
            f.seek(pos+((n+4)//4)*4)
            curve=None
            # Unicode layer name and optional RGB master curve; skip unrelated data.
            while f.tell()+12<=stop:
                key_sig,key,n=psd_unpack(f,"4s4sI")
                if key_sig not in (b"8BIM",b"8B64") or f.tell()+n>stop:break
                if key==b"luni" and n>=4 and n<=1024:
                    raw=psd_take(f,n);chars=struct.unpack(">I",raw[:4])[0]
                    if chars*2<=len(raw)-4:name=raw[4:4+chars*2].decode("utf-16-be","replace")
                elif key==b"curv" and 9<=n<=4096:
                    raw=psd_take(f,n)
                    # Legacy Photoshop master RGB curve: output,input pairs.
                    if raw[0]==0 and struct.unpack(">H",raw[1:3])[0]==1 and struct.unpack(">I",raw[3:7])[0]==1:
                        ct=struct.unpack(">H",raw[7:9])[0]
                        if 2<=ct<=32 and len(raw)>=9+4*ct:
                            pts=[struct.unpack(">HH",raw[9+i*4:13+i*4]) for i in range(ct)]
                            if pts[0]==(0,0) and pts[-1]==(255,255) and all(0<=v<=255 and 0<=u<=255 for v,u in pts) and all(pts[j][1]<pts[j+1][1] for j in range(ct-1)):
                                curve=[[u,v] for v,u in pts]
                else:f.seek(n,1)
                if n%2:f.seek(1,1)
            f.seek(stop)
            layers.append({"rect":rect,"channels":chans,"name":name,"blend":blend,"opacity":opacity,"clipping":clipping,"visible":not flags&2,"mask":mask,"curve":curve})
        for layer in layers:
            positions={}
            for cid,size in layer["channels"]:
                if size<2 or f.tell()+size>end:raise ManagerError(MOCKUP_INVALID)
                positions[cid]=(f.tell(),size);f.seek(size,1)
            layer["positions"]=positions
    return w,h,layers

def psd_pick(layers,name,modes):
    candidates=[l for l in layers if l["name"].strip().casefold()==name and l["visible"] and l["rect"][2]>0 and l["rect"][3]>0 and not l["clipping"] and l["blend"] in modes]
    if len(candidates)!=1:raise ManagerError(MOCKUP_INVALID)
    return candidates[0]

def extracted_png(w,h,rgba):
    # Lossless encoding of decoded PSD layer pixels, not a conversion of book artwork.
    def chunk(kind,value):return struct.pack(">I",len(value))+kind+value+struct.pack(">I",zlib.crc32(kind+value)&0xffffffff)
    row=w*4
    data=b"".join(b"\0"+rgba[i:i+row] for i in range(0,len(rgba),row))
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",w,h,8,6,0,0,0))+chunk(b"IDAT",zlib.compress(data,6))+chunk(b"IEND",b"")

def psd_extract_layer(f,layer,canvas,mask_only=False):
    x,y,w,h=layer["rect"]
    cw,ch=canvas
    if not (0<w<=4096 and 0<h<=4096 and w*h<=8000000):raise ManagerError(MOCKUP_INVALID)
    def plane(cid,pw=w,ph=h,default=255):
        pos=layer["positions"].get(cid)
        if not pos:return bytes([default])*(pw*ph)
        f.seek(pos[0]);return psd_channel(psd_take(f,pos[1]),pw,ph)
    alpha=plane(-1)
    mask=layer["mask"]
    if mask:
        if len(mask)<18:raise ManagerError(MOCKUP_INVALID)
        mx,my,mw,mh=psd_rect(struct.unpack(">4i",mask[:16]))
        if not mask[17]&2 and -2 in layer["positions"]:
            if (mx,my,mw,mh)!=(x,y,w,h):raise ManagerError(MOCKUP_INVALID)
            alpha=bytes((a*b+127)//255 for a,b in zip(alpha,plane(-2,mw,mh)))
    if layer["opacity"]!=255:alpha=bytes((a*layer["opacity"]+127)//255 for a in alpha)
    if mask_only:rgb=[bytes([255])*(w*h)]*3
    else:
        if not all(k in layer["positions"] for k in (0,1,2)):raise ManagerError(MOCKUP_INVALID)
        rgb=[plane(k) for k in (0,1,2)]
    # Crop to the 800x800 document (layers may extend beyond its edges).
    l,t,r,b=max(0,x),max(0,y),min(cw,x+w),min(ch,y+h)
    if r<=l or b<=t:raise ManagerError(MOCKUP_INVALID)
    nw,nh=r-l,b-t;rgba=bytearray(nw*nh*4)
    for j in range(nh):
        i=(t-y+j)*w+l-x;off=j*nw*4
        for channel,pixels in enumerate(rgb+[alpha]):
            rgba[off+channel:off+nw*4:4]=pixels[i:i+nw]
    return {"x":l,"y":t,"width":nw,"height":nh,"png":base64.b64encode(extracted_png(nw,nh,rgba)).decode("ascii")}

def parse_mockup_psd(source):
    try:
        w,h,layers=psd_template_records(source)
        chosen={
          "background":psd_pick(layers,"background",(b"norm",)),
          "shadow":psd_pick(layers,"shadows",(b"norm",b"mul ",b"lbrn")),
          "cover":psd_pick(layers,"cover",(b"norm",)),
          "highlights":psd_pick(layers,"highlights",(b"norm",b"scrn"))}
        # Refuse a clipped/off-canvas cover: the intended front must be a flat,
        # fully visible rectangle; no perspective warp is attempted.
        x,y,bw,bh=chosen["cover"]["rect"]
        if not (x>=0 and y>=0 and bw>=32 and bh>=32 and x+bw<=w and y+bh<=h):raise ManagerError(MOCKUP_INVALID)
        with source.open("rb") as f:
            result={key:psd_extract_layer(f,layer,(w,h),key=="cover") for key,layer in chosen.items()}
        contrast=next((l["curve"] for l in layers if l["visible"] and l["name"].strip().casefold()=="contrast" and l["curve"]),None)
        return {"version":1,"name":source.name,"width":w,"height":h,"layers":result,"contrast":contrast,
                "shadowBlend":chosen["shadow"]["blend"].decode("ascii").strip(),"highlightBlend":chosen["highlights"]["blend"].decode("ascii").strip()}
    except (OSError,ValueError,struct.error,zlib.error,OverflowError) as e:
        raise ManagerError(MOCKUP_INVALID) from e

def mockup_path(db):
    return Path(db.execute("PRAGMA database_list").fetchone()[2]).parent/"mockup-template.json"

def mockup_settings(db):
    name=get_setting(db,"mockup_name")
    return {"configured":bool(name and mockup_path(db).is_file()),"name":name,
            "width":int(get_setting(db,"mockup_width","0")),"height":int(get_setting(db,"mockup_height","0"))}

def import_mockup_template(db,source):
    p=Path(source).expanduser()
    if p.suffix.lower()!=".psd" or not is_regular(p):raise ManagerError(MOCKUP_INVALID)
    # Only save the artwork-independent extracted layers, not the original PSD.
    spec=parse_mockup_psd(p)
    target=mockup_path(db)
    fd,tmp=tempfile.mkstemp(prefix=".mockup-",dir=str(target.parent))
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(spec,f,ensure_ascii=False,separators=(",",":"));f.flush();os.fsync(f.fileno())
        if os.stat(tmp).st_size>32*1024*1024:raise ManagerError(MOCKUP_INVALID)
        os.replace(tmp,target)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    with db:
        for k in ("name","width","height"):put_setting(db,"mockup_"+k,spec[k])
    return mockup_settings(db)

MOCKUP_PLACEMENT={"mode":"stretch","width":100,"height":100,"x":0,"y":0}

def mockup_placement(value=None):
    if value is None:return dict(MOCKUP_PLACEMENT)
    if not isinstance(value,dict) or set(value)!=set(MOCKUP_PLACEMENT) or value["mode"] not in ("stretch","fit"):
        raise ManagerError("Некорректные параметры мокапа.")
    for key,lo,hi in (("width",50,200),("height",50,200),("x",-50,50),("y",-50,50)):
        if type(value[key]) is not int or not lo<=value[key]<=hi:
            raise ManagerError("Некорректные параметры мокапа.")
    return dict(value)

def render_mockup(template,src,output,placement=None):
    renderer=os.environ.get("BWM_PDF_VALIDATOR")
    if not renderer:raise ManagerError("Не удалось создать мокап. Исходная обложка сохранена.")
    args=[renderer,"--render-mockup",str(template),str(src),str(output)]
    if placement is not None:args.append(json.dumps(mockup_placement(placement),separators=(",",":")))
    try:subprocess.run(args,check=True,timeout=90,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    except (OSError,subprocess.SubprocessError):raise ManagerError("Не удалось создать мокап. Исходная обложка сохранена.")

def mockup_snapshot(db,folder,existing):
    config=mockup_settings(db);template=mockup_path(db)
    if not config["configured"]:raise ManagerError("Сначала выберите шаблон мокапа.")
    jpg=actual_matches(folder,"jpg");png=actual_matches(folder,"png")
    if len(jpg)!=1 or not is_regular(jpg[0]) or not jpg[0].stat().st_size or locked(folder):
        raise ManagerError("Мокап уже существует или обложку нужно проверить.")
    if existing and (len(png)!=1 or not is_regular(png[0])) or not existing and png:
        raise ManagerError("Мокап уже существует или обложку нужно проверить.")
    src=jpg[0]
    if src.stat().st_size>30*1024*1024 or inspect_file(src,src.stat().st_size)["issue"]:
        raise ManagerError("Мокап уже существует или обложку нужно проверить.")
    dest=png[0] if existing else folder/(folder.name+".png")
    st=folder.stat();folder_id=":".join(map(str,(st.st_dev,st.st_ino,getattr(st,"st_birthtime",""))))
    token=hashlib.sha256(json.dumps([folder_id,src.name,file_stamp(src),dest.name,file_stamp(dest) if existing else None,file_stamp(template),config["width"],config["height"]],ensure_ascii=False).encode()).hexdigest()
    return {"config":config,"template":template,"src":src,"dest":dest,"token":token,"id":folder_id}

def verify_mockup_output(staged,config):
    if not is_regular(staged) or not staged.stat().st_size or staged.stat().st_size>30*1024*1024 or inspect_file(staged,staged.stat().st_size)["issue"]:
        raise ManagerError("Не удалось проверить созданный PNG.")
    with staged.open("rb") as f:header=f.read(24)
    if len(header)!=24 or struct.unpack(">II",header[16:24])!=(config["width"],config["height"]):
        raise ManagerError("Не удалось проверить созданный PNG.")

def require_mockup_token(db,folder,existing,token):
    state=mockup_snapshot(db,folder,existing)
    if token!=state["token"]:raise ManagerError("Файл уже существует или изменился.")
    return state

def mockup_edit_state(db,folder):
    state=mockup_snapshot(db,folder,True)
    template=json.loads(state["template"].read_text(encoding="utf-8"))
    rect=template["layers"]["cover"]
    face={key:rect[key]/(template["width"] if key in ("x","width") else template["height"]) for key in ("x","y","width","height")}
    row=db.execute("SELECT placement FROM mockup_edits WHERE folder_id=? AND stamp=?",(state["id"],state["token"])).fetchone()
    return {"token":state["token"],"placement":mockup_placement(json.loads(row[0]) if row else None),
            "face":face,"width":template["width"],"height":template["height"]}

def preview_mockup_edit(db,folder,args):
    state=require_mockup_token(db,folder,True,args.get("token"));placement=mockup_placement(args.get("placement"))
    with tempfile.TemporaryDirectory(prefix="bwm-mockup-preview-") as tmp:
        staged=Path(tmp)/"preview.png"
        render_mockup(state["template"],state["src"],staged,placement)
        verify_mockup_output(staged,state["config"])
        require_mockup_token(db,folder,True,state["token"])
        return {"data":thumb(staged,800)}

def replace_mockup(db,folder,args):
    state=require_mockup_token(db,folder,True,args.get("token"));placement=mockup_placement(args.get("placement"))
    with tempfile.TemporaryDirectory(prefix=".bookworkflow-mockup-",dir=str(folder)) as tmp:
        staged=Path(tmp)/"book.png"
        render_mockup(state["template"],state["src"],staged,placement)
        verify_mockup_output(staged,state["config"])
        require_mockup_token(db,folder,True,state["token"])
        dest=state["dest"]
        backup=folder/(".bookworkflow-mockup-backup-"+os.urandom(8).hex()+".png")
        # Preserve the previous PNG before moving the rendered replacement into place.
        # Never overwrite a filename inserted by another process.
        rename_exclusive(dest,backup)
        try:
            rename_exclusive(staged,dest)
        except Exception:
            if not dest.exists() and not dest.is_symlink():rename_exclusive(backup,dest)
            raise
    new_state=mockup_snapshot(db,folder,True)
    with db:db.execute("INSERT INTO mockup_edits(folder_id,stamp,placement) VALUES(?,?,?) ON CONFLICT(folder_id) DO UPDATE SET stamp=excluded.stamp,placement=excluded.placement",(new_state["id"],new_state["token"],json.dumps(placement)))
    return {"name":dest.name}

def create_mockup(db,folder):
    state=mockup_snapshot(db,folder,False)
    with tempfile.TemporaryDirectory(prefix=".bookworkflow-mockup-",dir=str(folder)) as tmp:
        staged=Path(tmp)/"book.png"
        render_mockup(state["template"],state["src"],staged)
        verify_mockup_output(staged,state["config"])
        require_mockup_token(db,folder,False,state["token"])
        rename_exclusive(staged,state["dest"])
    return {"name":state["dest"].name}


def site_origin(value):
    p=urllib.parse.urlparse(str(value).strip().rstrip("/"))
    if p.scheme!="https" or not p.hostname or p.username or p.password or p.port or p.path or p.query or p.fragment or not re.fullmatch(r"[a-zA-Z0-9.-]+",p.hostname):
        raise ManagerError("Укажите HTTPS-адрес сайта без пути.")
    return "https://"+p.hostname

def site_config(db,a):
    url=site_origin(a.get("url",""))
    if url!=get_setting(db,"admin_url"):
        with db:
            db.execute("DELETE FROM online_books")
            db.execute("UPDATE book_state SET online_id=NULL")
            put_setting(db,"last_sync","")
    with db:
        put_setting(db,"admin_url",url)
        put_setting(db,"site_name",str(a.get("name","")).strip()[:100])
        put_setting(db,"sync_url","");put_setting(db,"sync_key","")
    return {"url":url}

def cookie_header(cookies,origin,path):
    host=urllib.parse.urlparse(origin).hostname
    vals=[]
    for c in cookies:
        domain=str(c.get("domain","")).lower()
        if host!=domain.lstrip(".") and not (domain.startswith(".") and host.endswith(domain)):continue
        cp=str(c.get("path","/"))
        if not (path==cp or path.startswith(cp.rstrip("/")+"/")):continue
        name=str(c.get("name",""));value=str(c.get("value",""))
        if not re.fullmatch(r"[^\s;=\x00-\x1f\x7f]+",name) or re.search(r"[\r\n;\x00-\x1f\x7f]",value):continue
        vals.append((len(cp),name+"="+value))
    return "; ".join(x[1] for x in sorted(vals,reverse=True))

class SiteAPI:
    def __init__(self,db,a):
        self.origin=site_origin(get_setting(db,"admin_url"))
        if a.get("sessionOrigin")!=self.origin:raise ManagerError("Войдите в админ-панель сайта.")
        self.cookies=a.get("sessionCookies",[])
        if not self.cookies:raise ManagerError("Войдите в админ-панель сайта.")
    def json(self,path,payload=None):
        if not path.startswith("/api/") or path.startswith("//"):raise ManagerError("Некорректный адрес API.")
        headers={"Accept":"application/json","Origin":self.origin,"Referer":self.origin+"/admin/books","Cache-Control":"no-cache, no-store","Pragma":"no-cache"}
        cookie=cookie_header(self.cookies,self.origin,path.split("?")[0])
        if cookie:headers["Cookie"]=cookie
        data=None
        if payload is not None:
            headers["Content-Type"]="application/json"
            data=json.dumps(payload,ensure_ascii=False).encode()
        try:
            req=urllib.request.Request(self.origin+path,data=data,headers=headers,method="POST" if data is not None else "GET")
            with urllib.request.build_opener(NoRedirect()).open(req,timeout=40) as rep:
                result=json.loads(rep.read(16*1024*1024))
            if not isinstance(result,(dict,list)):raise ValueError()
            return result
        except urllib.error.HTTPError as e:
            raise ManagerError("API: HTTP "+str(e.code)+". Проверьте вход и права.")
        except Exception:raise ManagerError("Не удалось получить ответ API сайта. Проверьте подключение.")
    def upload(self,url,file):
        p=urllib.parse.urlparse(url)
        if p.scheme!="https" or not p.hostname or not p.hostname.endswith(".r2.cloudflarestorage.com") or p.username or p.password or p.port:
            raise ManagerError("Неожиданный адрес загрузки файла.")
        try:
            with file.open("rb") as f:
                req=urllib.request.Request(url,data=f,method="PUT",headers={"Content-Length":str(file.stat().st_size)})
                with urllib.request.build_opener(NoRedirect()).open(req,timeout=180) as rep:
                    if not 200<=rep.status<300:raise ValueError()
        except Exception:raise ManagerError("Загрузка файла не удалась.")
    def books(self,language,progress=None,parallel=False,target_id=None):
        # The ordinary synchronization retains its previous sequential behavior.
        # For publication, bounded read-only requests overlap; validate in page
        # order and require the full catalog unless only an existing ID is sought.
        rows=[];ids=set();total=None;page=0
        def fetch(index):
            q=urllib.parse.urlencode({"page":index,"limit":20,"withTotal":"1","language":language})
            return self.json("/api/books?"+q)
        with (ThreadPoolExecutor(max_workers=4) if parallel else contextlib.nullcontext(None)) as pool:
            while page<10000:
                count=1
                if pool and total is not None and len(rows)==page*20:
                    count=min(4,10000-page,max(1,(total+19)//20-page))
                responses=pool.map(fetch,range(page,page+count)) if pool and count>1 else (fetch(page),)
                for res in responses:
                    batch=res.get("books") if isinstance(res,dict) else None
                    if not isinstance(batch,list) or len(batch)>20 or type(res.get("hasMore")) is not bool:raise ManagerError("Неизвестная структура каталога сайта.")
                    t=res.get("total",res.get("totalCount"))
                    if type(t) is not int or t<0:raise ManagerError("Неизвестное количество книг на сайте.")
                    if total is None:total=t
                    if total!=t:raise ManagerError("Каталог изменился. Повторите синхронизацию.")
                    for b in batch:
                        if not isinstance(b,dict) or not all(isinstance(b.get(k),str) and b[k] for k in ("id","title","language")) or b["id"] in ids or lang_code(b["language"])!=language:
                            raise ManagerError("Неизвестная структура каталога сайта.")
                        ids.add(b["id"]);rows.append(b)
                    if progress:progress(len(rows),total)
                    more=res["hasMore"]
                    if not more:
                        if len(rows)==total:return rows
                        raise ManagerError("Не удалось загрузить полный каталог сайта.")
                    if not batch or len(rows)>=total:raise ManagerError("Не удалось загрузить полный каталог сайта.")
                    if target_id is not None and target_id in ids:return rows
                    page+=1
        raise ManagerError("Не удалось загрузить полный каталог сайта.")
    def entities(self,kind,language):
        res=self.json("/api/"+kind+"?"+urllib.parse.urlencode({"language":language}))
        rows=res.get(kind) if isinstance(res,dict) else res
        if not isinstance(rows,list):raise ManagerError("Неизвестная структура каталога сайта.")
        out=[]
        for r in rows:
            if not isinstance(r,dict) or not isinstance(r.get("name"),str) or not isinstance(r.get("id"),str):raise ManagerError("Неизвестная структура каталога сайта.")
            if lang_code(r.get("language_code",r.get("language",language)))==language:out.append({"id":r["id"],"name":r["name"]})
        return out

def api_sync(db,api,progress=None):
    root=root_of(db)
    codes=sorted({lang_code(p.name) for p in subdirs(root)})
    if not codes or any(x not in LANGS for x in codes):raise ManagerError("Сайт поддерживает четыре языка: az, en, ru, tr.")
    rows=[]; metadata=[]; ids=set();verified=set()
    for i,code in enumerate(codes):
        def report(loaded,total):
            if progress:progress({"language":code,"loaded":loaded,"total":total,"overall":len(rows)+loaded,"languageIndex":i+1,"languageCount":len(codes)})
        if progress:report(0,0)
        batch=api.books(code,progress=report) if progress else api.books(code)
        for b in batch:
            if b["id"] in ids:raise ManagerError("Повторяющийся идентификатор опубликованной книги.")
            info=remote_details(b)
            author=join_authors(info["authors"]) if "authors" in info else str(b.get("author") or "")
            ids.add(b["id"]);rows.append((b["id"],b["title"],author,b["language"]))
            metadata.append((b["id"],json.dumps(info,ensure_ascii=False)))
            if publication_verified(info):verified.add(b["id"])
    recovered=0
    with db:
        db.execute("DELETE FROM online_books")
        db.executemany("INSERT INTO online_books VALUES(?,?,?,?)",rows)
        db.executemany("INSERT OR REPLACE INTO online_metadata VALUES(?,?)",metadata)
        put_setting(db,"last_sync",now())
        # Recover only already completed uploads whose exact server ID is
        # verified by the fresh catalog. This never calls create or upload.
        origin=getattr(api,"origin",None)
        if origin and origin==get_setting(db,"admin_url"):
            pending=db.execute("SELECT * FROM publication WHERE site=? AND status='verifying'",(origin,)).fetchall()
            for row in pending:
                rid=row["remote_id"];bid=row["book_id"]
                if rid not in verified:continue
                try:completed=json.loads(row["completed"])
                except (TypeError,ValueError):continue
                if not isinstance(completed,list) or len(completed)!=4 or not all(isinstance(k,str) for k in completed) or set(completed)!={"png","pdf","docx","epub"}:continue
                if db.execute("SELECT COUNT(*) FROM publication WHERE site=? AND remote_id=?",(origin,rid)).fetchone()[0]!=1:continue
                linked=db.execute("SELECT online_id FROM book_state WHERE id=?",(bid,)).fetchone()
                if linked and linked["online_id"] not in (None,"",rid):continue
                if db.execute("SELECT 1 FROM book_state WHERE online_id=? AND id<>?",(rid,bid)).fetchone():continue
                db.execute("UPDATE publication SET status='published' WHERE site=? AND book_id=?",(origin,bid))
                db.execute("INSERT INTO book_state(id,online_id) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET online_id=excluded.online_id",(bid,rid))
                recovered+=1
    return {"count":len(rows),"recovered":recovered}

def publish_files(db,root,folder,b):
    desc,warn=read_description(folder)
    if warn or not desc.strip() or b["category"]==UNCATEGORIZED:raise ManagerError("Заполните описание и категорию книги.")
    paths={}
    for k in BASE_FORMATS:
        if len(file_matches(folder)[k])!=1:raise ManagerError("Для публикации нужны все шесть файлов без дубликатов.")
        p=selected_file(folder,k);r=inspect_file(p,p.stat().st_size)
        if not p.stat().st_size or r.get("issue") or (k=="docx" and (p.suffix.lower()!=".docx" or r.get("actualFormat")!="docx")):
            raise ManagerError("Исправьте формат и замечания перед публикацией: "+k.upper())
        paths[k]=p
    return desc,paths

def publication_prepare(db,a,entity_cache=None):
    root,folder,b=get_book(db,a.get("path"),True)
    desc,paths=publish_files(db,root,folder,b)
    api=SiteAPI(db,a)
    code=b["languageCode"]
    if code not in LANGS:raise ManagerError("Сайт поддерживает четыре языка: az, en, ru, tr.")
    pending=db.execute("SELECT * FROM publication WHERE site=? AND book_id=?",(api.origin,b["id"])).fetchone()
    # Uncertain POST outcomes require manual resolution; never create another record automatically.
    if pending and pending["status"] in ("creating","completing","verifying"):raise ManagerError("Неизвестен результат создания книги. Проверьте админ-панель; повторная публикация заблокирована.")
    if pending and pending["status"]=="published":raise ManagerError("Книга уже опубликована.")
    linked=db.execute("SELECT online_id FROM book_state WHERE id=?",(b["id"],)).fetchone()
    if not pending and linked and linked["online_id"]:raise ManagerError("Книга уже связана с сайтом. Сначала проверьте её сведения.")
    # Do not download the entire catalog just to open the dialog. The fresh,
    # exhaustive duplicate check is performed immediately before the create POST.
    if entity_cache is None:entity_cache={}
    if code not in entity_cache:entity_cache[code]={"authors":api.entities("authors",code),"categories":api.entities("categories",code)}
    return {"languageCode":code,**entity_cache[code],"aliases":[x["alias"] for x in author_aliases(db,root) if x["language"]==b["language"] and x["canonical"]==author_name(b["author"])],"author":b["author"],"unknownAuthorIds":[r["id"] for r in entity_cache[code]["authors"] if norm(r["name"]) in UNKNOWN_AUTHORS],"category":b["category"],"title":b["title"],"pdfPath":str(paths["pdf"]),"resume":bool(pending)}

def publication_paths(a,key):
    values=a.get(key)
    if not isinstance(values,list) or not 1<=len(values)<=500:
        raise ManagerError("Выберите от 1 до 500 книг.")
    return values

def publication_prepare_batch(db,a,progress=None):
    paths=publication_paths(a,"paths")
    if any(not isinstance(p,str) for p in paths) or len(set(paths))!=len(paths):
        raise ManagerError("Проверьте повторяющиеся книги в очереди.")
    # One lookup of authors/categories per language, not per book.
    cache={};items=[]
    if progress:progress({"type":"publication-preparation","loaded":0,"total":len(paths)})
    for path in paths:
        try:
            prepared=publication_prepare(db,dict(a,path=path),cache)
            prepared.pop("authors");prepared.pop("categories")
            items.append(dict(prepared,path=path))
        except Exception as e:
            items.append({"path":path,"error":str(e) if isinstance(e,ManagerError) else "Не удалось подготовить книгу."})
        if progress:progress({"type":"publication-preparation","loaded":len(items),"total":len(paths)})
    return {"items":items,"entities":cache}

class PublicationScope:
    def __init__(self):
        self.remote_lock=threading.Lock()
        self.entity_lock=threading.Lock()
        self.upload_gate=threading.BoundedSemaphore(6)
        self.catalogs={};self.entities={}
    def get_entities(self,api,code):
        with self.entity_lock:
            if code not in self.entities:
                self.entities[code]=(api.entities("authors",code),api.entities("categories",code))
            return self.entities[code]

def publication_batch(db,a,progress=None):
    jobs=publication_paths(a,"jobs")
    scope=PublicationScope();event_lock=threading.Lock()
    def report(index,stage=None,**details):
        if progress:
            with event_lock:progress(dict(type="publication",batch=True,index=index,stage=stage,**details))
    # Validate queue identity before any external write; do not trust the UI.
    paths=set();titles=set();results=[None]*len(jobs);approved=[]
    for index,job in enumerate(jobs):
        try:
            if not isinstance(job,dict):raise ManagerError("Некорректная книга в очереди.")
            path=job.get("path")
            if not isinstance(path,str) or path in paths:raise ManagerError("Проверьте повторяющиеся книги в очереди.")
            paths.add(path)
            _,_,book=get_book(db,path)
            key=(book["languageCode"],loose_title(book["title"]))
            if key in titles:raise ManagerError("В очереди уже есть книга с таким названием.")
            titles.add(key)
            approved.append((index,{k:job.get(k) for k in ("path","authorIds","categoryId","pages")}))
            report(index,"queued")
        except Exception as e:
            results[index]={"ok":False,"error":str(e) if isinstance(e,ManagerError) else "Не удалось подготовить книгу."};report(index,"failed")
    db_path=db.execute("PRAGMA database_list").fetchone()[2]
    if not db_path:raise ManagerError("Не удалось открыть каталог для публикации.")
    def run(entry):
        index,job=entry
        # Each worker owns its SQLite connection. The native bridge remains
        # serialized; SQLite writes are brief transactions, never held over HTTP.
        try:
            with contextlib.closing(sqlite3.connect(db_path,timeout=30)) as local:
                local.row_factory=sqlite3.Row
                request=dict(job,sessionOrigin=a.get("sessionOrigin"),sessionCookies=a.get("sessionCookies",[]))
                def forward(event):
                    report(index,event["stage"],**{k:v for k,v in event.items() if k not in ("type","stage")})
                result=publication_run(local,request,forward if progress else None,scope)
            report(index,"published");return index,dict(result,ok=True)
        except Exception as e:
            report(index,"failed")
            return index,{"ok":False,"error":str(e) if isinstance(e,ManagerError) else "Не удалось завершить публикацию книги. Проверьте админ-панель."}
    if approved:
        with ThreadPoolExecutor(max_workers=min(3,len(approved))) as pool:
            for task in as_completed([pool.submit(run,entry) for entry in approved]):
                i,result=task.result();results[i]=result
    return {"results":results,"published":sum(r["ok"] for r in results),"failed":sum(not r["ok"] for r in results)}

def publication_run(db,a,progress=None,scope=None):
    def report(stage,**details):
        if progress:progress(dict(type="publication",stage=stage,**details))
    report("prepare")
    root,folder,b=get_book(db,a.get("path"),True)
    description,paths=publish_files(db,root,folder,b)
    api=SiteAPI(db,a);code=b["languageCode"]
    if code not in LANGS:raise ManagerError("Сайт поддерживает четыре языка: az, en, ru, tr.")
    pages=a.get("pages")
    if not isinstance(pages,int) or not 0<pages<=1000000:raise ManagerError("Укажите количество страниц.")
    ids=a.get("authorIds",[])
    if not isinstance(ids,list) or len(ids)<max(1,len(split_authors(b["author"]))) or any(not isinstance(x,str) for x in ids) or len(ids)!=len(set(ids)):raise ManagerError("Выберите авторов на сайте.")
    sources=scope.get_entities(api,code) if scope else (api.entities("authors",code),api.entities("categories",code))
    authors={r["id"]:r for r in sources[0]}
    categories={r["id"]:r for r in sources[1]}
    if any(x not in authors for x in ids) or a.get("categoryId") not in categories:raise ManagerError("Выберите автора и категорию на сайте.")
    if not split_authors(b["author"]) and (len(ids)!=1 or norm(authors[ids[0]]["name"]) not in UNKNOWN_AUTHORS):
        raise ManagerError("Для книги без автора выберите неизвестного автора на сайте.")
    row=db.execute("SELECT * FROM publication WHERE site=? AND book_id=?",(api.origin,b["id"])).fetchone()
    if row and row["status"] in ("creating","completing","verifying","published"):raise ManagerError("Проверьте админ-панель; повторная публикация заблокирована.")
    linked=db.execute("SELECT online_id FROM book_state WHERE id=?",(b["id"],)).fetchone()
    if not row and linked and linked["online_id"]:raise ManagerError("Книга уже связана с сайтом. Сначала проверьте её сведения.")
    # Prevent catalog scans from racing with this queue's create POSTs.
    with (scope.remote_lock if scope else contextlib.nullcontext()):
        report("catalog",loaded=0,total=0)
        rows=api.books(code,parallel=True,progress=lambda n,t:report("catalog",loaded=n,total=t)) if progress else api.books(code,parallel=True)
        # Keep IDs created by this queue as well, even if the website's listing lags.
        created=scope.catalogs.setdefault(code,[]) if scope else []
        conflicts=[r for r in rows+created if (not row or r["id"]!=row["remote_id"]) and
                   possible_duplicate(b["title"],r["title"],b["author"],remote_author_names(r))]
        if conflicts:
            raise ManagerError("На сайте уже есть похожая книга. Синхронизируйте каталог и сопоставьте существующую запись: "+conflicts[0]["title"])
        stamps={k:file_stamp(v) for k,v in paths.items()}
        payload={"title":b["title"],"language":code,"description":description,"pages":pages,"category_id":a["categoryId"],"authors":[{"name":authors[x]["name"],"author_id":x} for x in ids]}
        fingerprint=hashlib.sha256(json.dumps([payload,stamps],sort_keys=True,ensure_ascii=False).encode()).hexdigest()
        if row:
            rid=row["remote_id"];completed=json.loads(row["completed"])
            if row["fingerprint"]!=fingerprint or not any(r["id"]==rid for r in rows):raise ManagerError("Книга изменилась после начала публикации. Проверьте админ-панель.")
        else:
            # Commit an intent before POST. A lost response is never automatically retried.
            with db:db.execute("INSERT INTO publication VALUES(?,?,?,?,?,?)",(api.origin,b["id"],"","creating","[]",fingerprint))
            report("create")
            try:
                result=api.json("/api/books",payload)
                rid=result.get("book",{}).get("id","") if isinstance(result,dict) else ""
                if not re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}",str(rid)):raise ManagerError("Неизвестен результат создания книги. Проверьте админ-панель; повторная публикация заблокирована.")
            except Exception:
                raise
            if scope:created.append({"id":rid,"title":b["title"],"language":code,"authors":[authors[x]["name"] for x in ids]})
            completed=[]
            with db:db.execute("UPDATE publication SET remote_id=?,status='partial' WHERE site=? AND book_id=?",(rid,api.origin,b["id"]))
    kinds=("png","pdf","docx","epub")
    pending_kinds=[k for k in kinds if k not in completed]
    states={k:"done" if k in completed else "uploading" for k in kinds}
    def file_progress():
        # Copy the state; the progress callback runs only on the journal thread.
        report("files",files=dict(states),completed=len(completed),total=len(kinds))
    def transfer(kind):
        # All workers perform only independent presign/PUT operations. No worker
        # touches SQLite or confirms a shared book record.
        path=paths[kind]
        if file_stamp(path)!=stamps[kind]:raise ManagerError("Файл изменился при публикации.")
        endpoint="/api/books/"+rid+("/cover" if kind=="png" else "/files")
        args={"filename":path.name}
        if kind!="png":args["format"]=kind
        # A batch uploads at most six files total, even with three active books.
        with (scope.upload_gate if scope else contextlib.nullcontext()):
            signed=api.json(endpoint+"/presign",args)
            if not isinstance(signed,dict) or any(not isinstance(signed.get(k),str) or not signed[k] for k in ("uploadUrl","filePath","publicUrl")):
                raise ManagerError("Неизвестная структура ответа загрузки.")
            api.upload(signed["uploadUrl"],path)
        if file_stamp(path)!=stamps[kind]:raise ManagerError("Файл изменился при публикации.")
        return endpoint,dict(args,filePath=signed["filePath"],publicUrl=signed["publicUrl"],size=path.stat().st_size)
    failed=[]
    file_progress()
    if pending_kinds:
        with ThreadPoolExecutor(max_workers=min(4,len(pending_kinds))) as pool:
            futures={pool.submit(transfer,k):k for k in pending_kinds}
            for future in as_completed(futures):
                kind=futures[future]
                try:
                    endpoint,receipt=future.result()
                    if file_stamp(paths[kind])!=stamps[kind]:raise ManagerError("Файл изменился при публикации.")
                except Exception as error:
                    states[kind]="error";file_progress()
                    failed.append((kind,str(error) if isinstance(error,ManagerError) else "Загрузка файла не удалась."))
                    continue
                # Complete POSTs must remain serialized: multiple files may
                # update the same server-side book. An ambiguous response
                # leaves 'completing' in the journal and blocks every retry.
                states[kind]="confirming";file_progress()
                with db:db.execute("UPDATE publication SET status='completing' WHERE site=? AND book_id=?",(api.origin,b["id"]))
                api.json(endpoint+"/complete",receipt)
                completed.append(kind)
                with db:db.execute("UPDATE publication SET completed=?,status='partial' WHERE site=? AND book_id=?",(json.dumps(completed),api.origin,b["id"]))
                states[kind]="done";file_progress()
    if failed:
        raise ManagerError(failed[0][0].upper()+": "+failed[0][1])
    # Verify the final record using the observed list endpoint and known response keys.
    with db:db.execute("UPDATE publication SET status='verifying' WHERE site=? AND book_id=?",(api.origin,b["id"]))
    report("verify",loaded=0,total=0)
    with (scope.remote_lock if scope else contextlib.nullcontext()):
        verification=api.books(code,parallel=True,target_id=rid,progress=lambda n,t:report("verify",loaded=n,total=t)) if progress else api.books(code,parallel=True,target_id=rid)
    updated=next((r for r in verification if r["id"]==rid),None)
    if not updated or not publication_verified(remote_details(updated)):
        info=remote_details(updated) if updated else {}
        missing=[k.upper() for k in ("pdf","docx","epub") if k not in info.get("formats",[])]
        if info.get("cover") is not True:missing.append("PNG")
        raise ManagerError("Загрузка завершена, но сайт не подтвердил: "+", ".join(missing)+". Выполните синхронизацию; не загружайте книгу повторно.")
    # The existing API exposes records before all uploads. Do not claim atomic publication.
    with db:
        db.execute("UPDATE publication SET status='published' WHERE site=? AND book_id=?",(api.origin,b["id"]))
        info=remote_details(updated)
        remote_author=join_authors(info["authors"]) if "authors" in info else join_authors([authors[x]["name"] for x in ids])
        db.execute("INSERT OR REPLACE INTO online_books VALUES(?,?,?,?)",(rid,b["title"],remote_author,code))
        db.execute("INSERT OR REPLACE INTO online_metadata VALUES(?,?)",(rid,json.dumps(info,ensure_ascii=False)))
        db.execute("INSERT INTO book_state(id,online_id) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET online_id=excluded.online_id",(b["id"],rid))
    return {"id":rid}


def author_name(s):
    return unicodedata.normalize("NFC",str(s or "")).strip()

def temporary_name(name):
    # Office owner/lock files are invisible in Finder but are not library content.
    return name.startswith("~$") or name.lower().startswith(".~lock.")

def author_aliases(db,root):
    return [dict(r) for r in db.execute("SELECT language,alias,canonical FROM author_aliases WHERE root=? ORDER BY language,alias",(str(root),))]

def author_merge_plan(db,a):
    root=root_of(db)
    language=clean_name(a.get("language"),"язык")
    langdir=locate(root,language,depth=1)
    chosen=a.get("authors")
    if not isinstance(chosen,list) or not 1<=len(chosen)<=1000 or any(not isinstance(x,str) or not x.strip() for x in chosen):
        raise ManagerError("Выберите авторов для объединения.")
    chosen={author_name(x) for x in chosen}
    canonical=author_name(clean_name(a.get("canonical"),"автор"))
    if len(split_authors(canonical))!=1 or re.search(r"\s+[-–—]\s+",canonical):
        raise ManagerError("Имя автора не должно содержать разделитель « - ».")
    plans=[];conflicts=[];found=set();targets={}
    for cat in subdirs(langdir):
        for folder in subdirs(cat):
            if folder.name.lower().endswith("_kc"):continue
            title,author=split_name(folder.name);original=author_name(author)
            names=split_authors(original);hits=set(names)&chosen
            if not hits:continue
            found.update(hits)
            updated=join_authors(list(dict.fromkeys(canonical if x in chosen else x for x in names)))
            if updated==original:continue
            try:
                if any(temporary_name(p.name) for p in folder.iterdir()):
                    raise ManagerError("Закройте документ Word перед переименованием.")
                name=book_name(title,updated);target=folder.parent/name
                if path_collision(folder,target):raise ManagerError("Папка с таким названием уже существует.")
                # Conservative case-insensitive check, even on case-sensitive volumes.
                key=(str(target.parent),author_name(target.name).casefold())
                if key in targets:raise ManagerError("Несколько книг получат одинаковое название.")
                if any(p!=folder and author_name(p.name).casefold()==key[1] for p in folder.parent.iterdir()):
                    raise ManagerError("Папка с таким названием уже существует.")
                changes=[];dests=set()
                for kind,ps in file_matches(folder).items():
                    for src in ps:
                        dest=folder/(name+src.suffix)
                        dkey=author_name(dest.name).casefold()
                        if dkey in dests or path_collision(src,dest) or any(p!=src and author_name(p.name).casefold()==dkey for p in folder.iterdir()):
                            raise ManagerError("Несколько файлов получат одинаковое название.")
                        dests.add(dkey)
                        if src.name!=dest.name:changes.append((src,dest))
                targets[key]=folder
                plans.append((folder,target,changes,folder_signature(folder)))
            except (ManagerError,OSError) as e:
                conflicts.append({"path":str(folder.relative_to(root)),"message":str(e)})
    if chosen-found:raise ManagerError("Список авторов изменился. Обновите каталог.")
    if not plans and not conflicts:raise ManagerError("Нет изменений.")
    # Include all source revisions and the exact preview. Any concurrent change requires a new preview.
    entries=[{"old":str(f.relative_to(root)),"new":str(t.relative_to(root)),"files":[[src.name,dst.name] for src,dst in changes],"stamp":stamp} for f,t,changes,stamp in plans]
    digest=hashlib.sha256(json.dumps([str(root),language,sorted(chosen),canonical,entries,conflicts],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    return root,language,chosen,canonical,plans,{"entries":entries,"conflicts":conflicts,"count":len(plans),"token":digest}

def author_merge(db,a,apply=False):
    root,language,chosen,canonical,plans,preview=author_merge_plan(db,a)
    if not apply:return preview
    if preview["conflicts"]:raise ManagerError("Сначала устраните конфликты названий.")
    if a.get("token")!=preview["token"]:raise ManagerError("Список авторов изменился. Обновите каталог.")
    moved=[]; result=[]
    try:
        for folder,target,changes,stamp in plans:
            if folder_signature(folder)!=stamp:raise ManagerError("Папка изменилась. Безопасная отмена невозможна.")
            for src,dst in changes:
                move_safe(src,dst);moved.append((src,dst))
            if folder!=target:move_safe(folder,target);moved.append((folder,target))
            result.append({"old":str(folder.relative_to(root)),"new":str(target.relative_to(root))})
        with db:
            # Preserve earlier aliases when their canonical author is merged again.
            for old in chosen-{canonical}:
                db.execute("UPDATE author_aliases SET canonical=? WHERE root=? AND language=? AND canonical=?",(canonical,str(root),language,old))
                db.execute("INSERT INTO author_aliases(root,language,alias,canonical) VALUES(?,?,?,?) ON CONFLICT(root,language,alias) DO UPDATE SET canonical=excluded.canonical",(str(root),language,old,canonical))
            db.execute("DELETE FROM author_aliases WHERE root=? AND language=? AND alias=?",(str(root),language,canonical))
            for row in result:
                db.execute("INSERT INTO operations(label,old_path,new_path,stamp,created) VALUES(?,?,?,?,?)",("authors",row["old"],row["new"],"",now()))
    except Exception as e:
        rollback=[]
        for src,dst in reversed(moved):
            try:move_safe(dst,src)
            except Exception as er:rollback.append(str(er))
        raise ManagerError("Переименование не завершено: "+str(e)+(" — Внимание: "+", ".join(rollback) if rollback else ""))
    return {"count":len(result),"changes":result}

# Optional, local-first MEGA backup. All writes are confined to a newly created,
# account-bound namespace. No credentials, shared links, rm or sync commands.
MEGA_COMMANDS=("whoami","df","ls","mkdir","put","mv","get","transfers")
MEGA_HANDLE=re.compile(r"H:[A-Za-z0-9_-]{8}")
MEGA_NS=re.compile(r"/Book Workflow Manager-[a-f0-9]{12}")
MEGA_ERROR="MEGA: операция не подтверждена. Проверьте подключение и облачную папку."
MEGA_OFFLINE="MEGA CMD не отвечает. Копирование будет продолжено после восстановления подключения."

class MegaUnavailable(ManagerError):
    pass
MEGA_REVIEW="MEGA: требуется проверка. Предыдущие версии сохранены; повторная загрузка заблокирована."
MEGA_QUOTA="MEGA: недостаточно свободного места."
MEGA_ROOT="MEGA: исходная папка библиотеки изменилась или недоступна."
MEGA_ACCOUNT="MEGA: аккаунт изменился. Войдите в первоначальный аккаунт."
MEGA_MISSING="Установите официальный MEGA CMD и войдите в свой аккаунт."
MEGA_CONFLICT="MEGA: обнаружено совпадение имени или изменение в облаке. Файлы не перезаписаны."

def mega_component(name):
    name=unicodedata.normalize("NFC",str(name))
    if (not name or name!=name.strip() or name in (".","..") or
        any(c in name for c in "/\\*?[]") or any(ord(c)<32 or ord(c)==127 for c in name) or "<H:" in name):
        raise ManagerError("MEGA: имя файла или папки не поддерживается.")
    return name

def mega_cloud_name(name):
    # Preserve every name accepted by older releases. Encode only unsupported
    # components, never rename the user's local or website files. The prefix
    # and escaping are reversible; collisions with literal names fail closed.
    name=unicodedata.normalize("NFC",str(name))
    try:return mega_component(name)
    except ManagerError:pass
    if not name or name in (".","..") or "/" in name or "\x00" in name:raise ManagerError(MEGA_CONFLICT)
    leading=len(name)-len(name.lstrip());trailing=len(name.rstrip())
    encoded="~BWM~"+"".join("".join("%%%02X"%b for b in c.encode("utf-8")) if c in "%\\*?[]<>" or ord(c)<32 or ord(c)==127 or i<leading or i>=trailing else c for i,c in enumerate(name))
    # A long escaped name can exceed local temporary staging limits.
    if len(encoded.encode("utf-8"))>240:
        suffix=Path(name).suffix
        suffix=suffix if re.fullmatch(r"\.[A-Za-z0-9]{1,12}",suffix) else ""
        encoded="~BWM~sha256-"+hashlib.sha256(name.encode("utf-8")).hexdigest()+suffix
    return mega_component(encoded)

def mega_original_name(remote,record):
    name=record.get("originalName",remote)
    if not isinstance(name,str) or mega_cloud_name(name)!=remote:raise ManagerError(MEGA_CONFLICT)
    return name

def mega_record_file(local,handle):
    out={k:local[k] for k in ("sha","stamp","size")};out["handle"]=handle
    if "originalName" in local:out["originalName"]=local["originalName"]
    return out

def mega_parts(rel,depth=3):
    p=PurePosixPath(rel)
    if p.is_absolute() or len(p.parts)!=depth or any(x.startswith(".") for x in p.parts):
        raise ManagerError(MEGA_ROOT)
    return tuple(mega_cloud_name(x) for x in p.parts)

def mega_identity(path):
    st=path.stat()
    return ":".join(map(str,(st.st_dev,st.st_ino,getattr(st,"st_birthtime",""))))

def mega_quota(text):
    match=re.search(r"(?m)^\s*USED STORAGE:\s*(\d+)\s+[\d.,]+%\s+of\s+(\d+)\s*$",text)
    if not match:raise ManagerError("MEGA: не удалось определить объём хранилища.")
    used,total=map(int,match.groups())
    if total<=0:raise ManagerError("MEGA: не удалось определить объём хранилища.")
    return {"used":used,"total":total,"free":max(0,total-used)}

def mega_parse_listing(text):
    # MEGAcmd long listings of a folder addressed by handle can start with
    # the absolute folder path followed by ":" (even when it is empty).
    # Accept one such heading before the rows, never multiple sections or
    # arbitrary status/log lines. Require a valid column header.
    result={}
    header=False
    heading=False
    invalid="MEGA: неизвестный формат списка файлов."
    prefix=r"\s*([d-][a-zA-Z-]{3})\s+([\d>-]+)\s+([\d-]+)\s+(\d{14})\s+"
    for line in text.splitlines():
        if not line.strip():continue
        if re.fullmatch(r"\s*FLAGS\s+VERS\s+SIZE\s+DATE\s+(?:HANDLE\s+)?NAME\s*",line):
            if header or result:raise ManagerError(invalid)
            header=True
            continue
        if re.fullmatch(r"/[^\x00-\x1f\x7f]*:\s*",line):
            if heading or result:raise ManagerError(invalid)
            heading=True
            continue
        if not header:raise ManagerError(invalid)
        current=re.fullmatch(prefix+r"(H:[A-Za-z0-9_-]{8}) (.+)",line)
        if current:
            flags,_,n,_,h,name=current.groups()
        else:
            old=re.fullmatch(prefix+r"(.+?)\s+<(H:[A-Za-z0-9_-]{8})>\s*",line)
            if not old:raise ManagerError(invalid)
            flags,_,n,_,name,h=old.groups()
        name=unicodedata.normalize("NFC",name)
        if name in result or (flags[0]=="-" and not n.isdigit()):raise ManagerError(MEGA_CONFLICT)
        result[name]={"handle":h,"dir":flags[0]=="d","size":int(n) if n.isdigit() else 0}
    if not header:raise ManagerError(invalid)
    return result

class MegaCLI:
    def __init__(self):
        # Prefer the official macOS bundle, not shell aliases or library files.
        candidates=[Path("/Applications/MEGAcmd.app/Contents/MacOS"),Path.home()/"Applications/MEGAcmd.app/Contents/MacOS",
                    Path("/usr/local/bin"),Path("/opt/homebrew/bin"),Path("/usr/bin")]
        self.directory=next((p for p in candidates if all(os.access(str(p/("mega-"+c)),os.X_OK) for c in MEGA_COMMANDS)),None)
        if self.directory is None:raise ManagerError(MEGA_MISSING)
    def call(self,command,*args,timeout=60):
        if command not in MEGA_COMMANDS:raise ManagerError(MEGA_ERROR)
        env=dict(os.environ);env["PATH"]=str(self.directory)+":/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"
        # No shell expansion, account secrets or raw console logs in the catalog.
        # Never replay a mutation with an uncertain result. Read-only requests
        # may reconnect once using MEGAcmd's normal automatic server startup.
        readonly=command in ("whoami","df","ls","transfers")
        for attempt in range(2 if readonly else 1):
            try:
                argv=[str(self.directory/("mega-"+command)),*map(str,args)]
                if command in ("put","get") and timeout>60:
                    # Keep a long deadline for slow, healthy transfers but test
                    # the local daemon periodically. Only the CLI child is stopped
                    # on failed health checks; the remote result stays uncertain.
                    deadline=time.monotonic()+timeout
                    with subprocess.Popen(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env) as child:
                        try:
                            while True:
                                remaining=deadline-time.monotonic()
                                if remaining<=0:raise MegaUnavailable(MEGA_OFFLINE)
                                try:
                                    out,err=child.communicate(timeout=min(45,remaining));break
                                except subprocess.TimeoutExpired:
                                    self.call("whoami",timeout=10)
                            p=subprocess.CompletedProcess(argv,child.returncode,out,err)
                        except BaseException:
                            if child.poll() is None:child.kill()
                            child.communicate()
                            raise
                else:
                    p=subprocess.run(argv,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=timeout)
                combined=(p.stdout+p.stderr).lower()
                if b"server seems irresponsive" in combined or b"server seems unresponsive" in combined or b"cannot connect to server" in combined:
                    raise MegaUnavailable(MEGA_OFFLINE)
                if p.returncode!=0:raise ManagerError(MEGA_ERROR)
                return p.stdout.decode("utf-8",errors="strict")
            except (subprocess.TimeoutExpired,MegaUnavailable):
                if readonly and attempt==0:time.sleep(1);continue
                raise MegaUnavailable(MEGA_OFFLINE)
            except (OSError,UnicodeError):raise ManagerError(MEGA_ERROR)
    def restart(self):
        # Explicit user action only; this is a shared daemon. Verify the same
        # user's process and the exact installed executable before signalling.
        if sys.platform!="darwin":raise ManagerError(MEGA_OFFLINE)
        import ctypes,signal
        expected=(self.directory/"mega-cmd").resolve()
        if not expected.is_file():raise ManagerError(MEGA_OFFLINE)
        lib=ctypes.CDLL("/usr/lib/libproc.dylib")
        lib.proc_pidpath.argtypes=[ctypes.c_int,ctypes.c_void_p,ctypes.c_uint32];lib.proc_pidpath.restype=ctypes.c_int
        def matching(pid):
            if pid<=1:return False
            buf=ctypes.create_string_buffer(4096)
            if lib.proc_pidpath(pid,buf,len(buf))<=0:return False
            try:return Path(os.fsdecode(buf.value)).resolve()==expected
            except OSError:return False
        def same_user(pid):
            result=subprocess.run(["/bin/ps","-p",str(pid),"-o","uid="],capture_output=True,text=True,timeout=5)
            return result.returncode==0 and result.stdout.strip()==str(os.getuid())
        rows=subprocess.run(["/bin/ps","-ax","-o","pid=,uid="],capture_output=True,text=True,timeout=10,check=True).stdout.splitlines()
        pids=[]
        for row in rows:
            fields=row.split()
            if len(fields)==2 and fields[1]==str(os.getuid()) and fields[0].isdigit() and matching(int(fields[0])):pids.append(int(fields[0]))
        for pid in pids:
            if same_user(pid) and matching(pid):
                try:os.kill(pid,signal.SIGTERM)
                except ProcessLookupError:pass
        deadline=time.monotonic()+8
        while time.monotonic()<deadline and any(matching(pid) for pid in pids):time.sleep(.2)
        for pid in pids:
            if same_user(pid) and matching(pid):
                try:os.kill(pid,signal.SIGKILL)
                except ProcessLookupError:pass
        time.sleep(1)
        # The next official CLI call launches the daemon and validates account.
        return self.account()
    def account(self):
        text=self.call("whoami")
        m=re.search(r"(?m)^\s*Account e-mail:\s*([^\s@]+@[^\s@]+)\s*$",text)
        if not m:raise ManagerError(MEGA_MISSING)
        return hashlib.sha256(m.group(1).lower().encode()).hexdigest()
    def quota(self):return mega_quota(self.call("df"))
    def idle(self):
        # Do not reconcile while an earlier timed-out daemon transfer can
        # still be changing the remote folder. An unfamiliar report is busy.
        return self.call("transfers").strip().lower() in ("", "no active transfers", "no active transfers.", "no transfers", "no transfers.")
    def listing(self,path):return mega_parse_listing(self.call("ls","-l","--show-handles","--time-format=%Y%m%d%H%M%S",path))
    def mkdir(self,path):self.call("mkdir",path)
    def put(self,paths,handle):
        if not MEGA_HANDLE.fullmatch(handle):raise ManagerError(MEGA_CONFLICT)
        self.call("put",*paths,handle,timeout=1800)
    def move(self,handle,dest):
        if not MEGA_HANDLE.fullmatch(handle):raise ManagerError(MEGA_CONFLICT)
        self.call("mv",handle,dest)
    def get(self,handle,local):
        if not MEGA_HANDLE.fullmatch(handle):raise ManagerError(MEGA_CONFLICT)
        self.call("get",handle,str(local),timeout=1800)

class MegaTree:
    """Resolve by unique exact children, then mutate handles, never patterns."""
    def __init__(self,cli,config):
        self.cli,self.config=cli,config
        self.base=config["remote"]
        if not MEGA_NS.fullmatch(self.base):raise ManagerError(MEGA_CONFLICT)
        self.check_account()
        entry=self.cli.listing("/").get(self.base[1:])
        if not entry or not entry["dir"] or entry["handle"]!=config["handle"]:raise ManagerError(MEGA_CONFLICT)
        self.cache={}
    def check_root(self):
        self.check_account();self.cache.clear()
        entry=self.cli.listing("/").get(self.base[1:])
        if not entry or not entry["dir"] or entry["handle"]!=self.config["handle"]:raise ManagerError(MEGA_CONFLICT)
    def check_account(self):
        if self.cli.account()!=self.config["account"]:raise ManagerError(MEGA_ACCOUNT)
    def path(self,parts):return self.base+("/"+"/".join(mega_component(x) for x in parts) if parts else "")
    def directory(self,parts,create=False):
        parts=tuple(parts)
        if parts in self.cache:return self.cache[parts]
        if not parts:return self.config["handle"]
        parent=self.directory(parts[:-1],create)
        name=mega_component(parts[-1]);entry=self.cli.listing(parent).get(name)
        if not entry:
            if not create:raise ManagerError(MEGA_CONFLICT)
            self.cli.mkdir(self.path(parts))
            entry=self.cli.listing(parent).get(name)
        if not entry or not entry["dir"]:raise ManagerError(MEGA_CONFLICT)
        self.cache[parts]=entry["handle"]
        return entry["handle"]
    def fresh_dir(self,parts):
        parent=self.directory(parts[:-1],True);name=mega_component(parts[-1])
        if name in self.cli.listing(parent):raise ManagerError(MEGA_CONFLICT)
        self.cli.mkdir(self.path(parts))
        entry=self.cli.listing(parent).get(name)
        if not entry or not entry["dir"] or self.cli.listing(entry["handle"]):raise ManagerError(MEGA_CONFLICT)
        self.cache[tuple(parts)]=entry["handle"]
        return entry["handle"]
    def move(self,handle,source_parent,source_name,dest):
        # Destination must not exist. Check the exact handle at the source.
        self.check_account()
        entry=self.cli.listing(source_parent).get(source_name)
        if not entry or entry["handle"]!=handle:raise ManagerError(MEGA_CONFLICT)
        parent=self.directory(dest[:-1],True);name=mega_component(dest[-1])
        if name in self.cli.listing(parent):raise ManagerError(MEGA_CONFLICT)
        self.cli.move(handle,self.path(dest))
        result=self.cli.listing(parent).get(name)
        if not result or result["handle"]!=handle:raise ManagerError(MEGA_ERROR)
        # Remove cached old paths (a folder may have moved).
        self.cache.clear()
        return result

def mega_config(db):
    return json.loads(get_setting(db,"mega_config","{}"))

def mega_save(db,k,value):
    with db:put_setting(db,k,json.dumps(value,ensure_ascii=False))

def mega_data_dir(db):
    return Path(db.execute("PRAGMA database_list").fetchone()[2]).parent

@contextlib.contextmanager
def mega_lock(db):
    import fcntl
    with (mega_data_dir(db)/"mega.lock").open("a+b") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:raise ManagerError("MEGA: операция уже выполняется.")
        try:yield
        finally:fcntl.flock(lock,fcntl.LOCK_UN)

def mega_probe(db):
    cli=MegaCLI()
    account=cli.account();quota=cli.quota();cfg=mega_config(db)
    if cfg and account!=cfg["account"]:raise ManagerError(MEGA_ACCOUNT)
    return {"quota":quota,"connected":bool(cfg),"root":str(root_of(db))}

def mega_connect(db,cli=None):
    import secrets
    with mega_lock(db):
        root=root_of(db);identity=mega_identity(root);cli=cli or MegaCLI();account=cli.account();quota=cli.quota()
        cfg=mega_config(db)
        if cfg:
            if cfg["root"]!=str(root) or cfg["identity"]!=identity:raise ManagerError(MEGA_ROOT)
            MegaTree(cli,cfg)
        else:
            # Fresh namespace: never adopt or write to an existing unrelated folder.
            remote="/Book Workflow Manager-"+secrets.token_hex(6)
            if remote[1:] in cli.listing("/"):raise ManagerError(MEGA_CONFLICT)
            cli.mkdir(remote);entry=cli.listing("/").get(remote[1:])
            if not entry or not entry["dir"] or cli.listing(entry["handle"]):raise ManagerError(MEGA_ERROR)
            cfg={"root":str(root),"identity":identity,"account":account,"remote":remote,"handle":entry["handle"]}
            mega_save(db,"mega_config",cfg)
        mega_save(db,"mega_quota",quota)
        with db:put_setting(db,"mega_enabled","1")
        return mega_status(db)

def mega_status(db):
    cfg=mega_config(db)
    rows=[dict(r) for r in db.execute("SELECT * FROM mega_books ORDER BY path")]
    summary=json.loads(get_setting(db,"mega_summary","{}"))
    # The actual list remains compact; only errors and restorable confirmed books.
    errors=[{"key":r["book_key"],"path":r["path"],"error":MEGA_REVIEW if r["state"] in ("blocked","inflight") else r["error"]} for r in rows if r["state"] in ("blocked","inflight","error")]
    restore=[{"key":r["book_key"],"path":r["path"],"archived":r["state"]=="archived"} for r in rows if r["state"] in ("done","archived") and r["handle"]]
    return {"connected":bool(cfg),"enabled":get_setting(db,"mega_enabled")=="1","remote":cfg.get("remote",""),
            "quota":json.loads(get_setting(db,"mega_quota","{}")),"lastSync":get_setting(db,"mega_last"),
            "confirmed":sum(r["state"]=="done" for r in rows),"archived":sum(r["state"]=="archived" for r in rows),
            "backupBytes":sum(sum(f["size"] for f in json.loads(r["files"]).values()) for r in rows if r["state"]=="done"),
            "errors":errors,"restore":restore,**summary}

def mega_root_check(db,cfg):
    root=root_of(db)
    if str(root)!=cfg["root"] or mega_identity(root)!=cfg["identity"]:raise ManagerError(MEGA_ROOT)
    return root

def mega_book_key(b):
    return b["id"]+":"+b["birth"]

def mega_book_save(db,key,path,handle,files,state,error="",archive="",missing=0):
    with db:
        db.execute("""INSERT INTO mega_books(book_key,path,handle,files,state,error,archive,missing) VALUES(?,?,?,?,?,?,?,?)
          ON CONFLICT(book_key) DO UPDATE SET path=excluded.path,handle=excluded.handle,files=excluded.files,state=excluded.state,error=excluded.error,archive=excluded.archive,missing=excluded.missing""",
          (key,path,handle,json.dumps(files,ensure_ascii=False),state,error,archive,missing))

def mega_stamp(st):
    return ":".join(map(str,(st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns)))

def mega_local_files(root,b,previous):
    folder=locate(root,b["path"])
    if mega_identity(folder)!=mega_book_key(b):raise ManagerError(MEGA_ROOT)
    locks=[p.name for p in folder.iterdir() if temporary_name(p.name)]
    if locks:raise ManagerError("MEGA: книга открыта для редактирования. "+", ".join(locks))
    if any(len(v)>1 for v in b["alternatives"].values()):raise ManagerError("MEGA: сначала устраните повторяющиеся файлы.")
    result={}
    additional=b.get("additionalWordFiles",[])
    if {p.name for p in additional_word_paths(folder)}!={f["name"] for f in additional}:
        raise ManagerError("MEGA: исходный файл изменился. Повторная проверка позже.")
    for info in list(b["files"].values())+additional:
        if not info:continue
        path=folder/info["name"];name=mega_cloud_name(path.name)
        if name in result or path.is_symlink():raise ManagerError(MEGA_CONFLICT)
        st=path.stat()
        if not stat.S_ISREG(st.st_mode) or (st.st_size<=0 and info not in additional) or st.st_size!=info["size"] or st.st_mtime_ns!=info["modified"]:
            raise ManagerError("MEGA: исходный файл изменился. Повторная проверка позже.")
        stamp=mega_stamp(st);old=previous.get(name,{})
        digest=old.get("sha") if old.get("stamp")==stamp else hash_file(path).hex()
        if mega_stamp(path.stat())!=stamp or path.is_symlink():raise ManagerError("MEGA: исходный файл изменился. Повторная проверка позже.")
        result[name]={"size":st.st_size,"sha":digest,"stamp":stamp,"local":str(path)}
        if name!=unicodedata.normalize("NFC",path.name):result[name]["originalName"]=unicodedata.normalize("NFC",path.name)
    if not result:raise ManagerError(MEGA_CONFLICT)
    return result

def mega_remote_check(tree,parts,handle,files):
    parent=tree.directory(parts[:-1])
    entry=tree.cli.listing(parent).get(parts[-1])
    if not entry or entry["handle"]!=handle or not entry["dir"]:raise ManagerError(MEGA_CONFLICT)
    children=tree.cli.listing(handle)
    if set(children)!=set(files):raise ManagerError(MEGA_CONFLICT)
    for name,f in files.items():
        if children[name]["dir"] or children[name]["handle"]!=f["handle"] or children[name]["size"]!=f["size"]:
            raise ManagerError(MEGA_CONFLICT)

def mega_snapshot(local,names,folder):
    paths=[]
    for name in names:
        f=local[name];src=Path(f["local"]);dst=folder/name
        if src.is_symlink() or mega_stamp(src.stat())!=f["stamp"]:raise ManagerError("MEGA: исходный файл изменился. Повторная проверка позже.")
        # Copy only the current book's changed files, outside the library.
        with os.fdopen(os.open(str(src),os.O_RDONLY|getattr(os,"O_NOFOLLOW",0)),"rb") as inp, dst.open("xb") as out:
            if mega_stamp(os.fstat(inp.fileno()))!=f["stamp"]:raise ManagerError(MEGA_CONFLICT)
            shutil.copyfileobj(inp,out,1024*1024)
        if mega_stamp(src.stat())!=f["stamp"] or hash_file(dst).hex()!=f["sha"]:
            raise ManagerError("MEGA: исходный файл изменился. Повторная проверка позже.")
        paths.append(dst)
    return paths

def mega_token():
    import secrets
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S")+"-"+secrets.token_hex(5)

def mega_sync_one(db,tree,root,b,record,quota,audit=False):
    key=mega_book_key(b);rel=b["path"];parts=("Library",)+mega_parts(rel)
    old=json.loads(record["files"]) if record else {}
    handle=record["handle"] if record else ""
    oldrel=record["path"] if record else rel
    if record and record["state"] in ("inflight","blocked","archived"):return False
    local=mega_local_files(root,b,old)
    # Exact same content and names with an observed stamp update needs no transfer.
    same=bool(handle) and set(local)==set(old) and all(local[n]["sha"]==old[n]["sha"] for n in local) and oldrel==rel
    if same:
        if audit or record["state"]!="done":
            tree.check_root();mega_remote_check(tree,parts,handle,old)
        changed=any(old[n]["stamp"]!=f["stamp"] for n,f in local.items())
        for n,f in local.items():old[n]["stamp"]=f["stamp"]
        if changed or record["state"]!="done":mega_book_save(db,key,rel,handle,old,"done")
        return False
    tree.check_root()
    if handle:mega_remote_check(tree,("Library",)+mega_parts(oldrel),handle,old)
    unchanged={n:n for n in local if n in old and local[n]["sha"]==old[n]["sha"]}
    unused=set(old)-set(unchanged.values());matches=dict(unchanged)
    for n,f in local.items():
        if n in matches:continue
        choices=[o for o in unused if old[o]["sha"]==f["sha"] and old[o]["size"]==f["size"] and o not in local]
        if len(choices)==1:matches[n]=choices[0];unused.remove(choices[0])
    uploads=[n for n in local if n not in matches]
    need=sum(local[n]["size"] for n in uploads)
    if need>quota["free"]:raise ManagerError(MEGA_QUOTA)
    # The durable inflight marker precedes every remote mutation. A lost reply
    # cannot silently create duplicates or overwrite an unverified node.
    with tempfile.TemporaryDirectory(prefix="bwm-mega-",dir=str(mega_data_dir(db))) as tmp:
        paths=mega_snapshot(local,uploads,Path(tmp))
        mega_root_check(db,tree.config);tree.check_root()
        if not handle:
            parent=tree.directory(parts[:-1],True)
            if parts[-1] in tree.cli.listing(parent):raise ManagerError(MEGA_CONFLICT)
        mega_book_save(db,key,oldrel,handle,old,"inflight")
        try:
            if not handle:
                handle=tree.fresh_dir(parts)
                mega_book_save(db,key,rel,handle,{},"inflight")
                tree.cli.put(paths,handle)
                children=tree.cli.listing(handle)
                if set(children)!=set(local):raise ManagerError(MEGA_ERROR)
                result={}
                for n,f in local.items():
                    e=children[n]
                    if e["dir"] or e["size"]!=f["size"]:raise ManagerError(MEGA_ERROR)
                    result[n]=mega_record_file(f,e["handle"])
            else:
                staged={}
                if uploads:
                    stage_parts=("Staging",mega_token());stage=tree.fresh_dir(stage_parts)
                    tree.cli.put(paths,stage);staged=tree.cli.listing(stage)
                    if set(staged)!=set(uploads) or any(staged[n]["dir"] or staged[n]["size"]!=local[n]["size"] for n in uploads):
                        raise ManagerError(MEGA_ERROR)
                if mega_parts(oldrel)!=mega_parts(rel):
                    oldparts=("Library",)+mega_parts(oldrel)
                    tree.move(handle,tree.directory(oldparts[:-1]),oldparts[-1],parts)
                    mega_book_save(db,key,rel,handle,old,"inflight")
                # Superseded/removed files go to a unique historical folder, never rm.
                if unused:
                    history=("Previous versions",mega_token())+mega_parts(oldrel)
                    tree.directory(history,True)
                    for n in sorted(unused):tree.move(old[n]["handle"],handle,n,history+(n,))
                result={}
                for n,src in matches.items():
                    e=old[src]
                    if n!=src:tree.move(e["handle"],handle,src,parts+(n,))
                    result[n]=mega_record_file(local[n],e["handle"])
                for n in uploads:
                    e=staged[n];tree.move(e["handle"],stage,n,parts+(n,))
                    result[n]=mega_record_file(local[n],e["handle"])
            mega_remote_check(tree,parts,handle,result)
            mega_book_save(db,key,rel,handle,result,"done")
            quota["free"]=max(0,quota["free"]-need)
            return True
        except Exception as exc:
            # Preserve the last known record plus all copies in the cloud.
            # Do not retry a possibly committed put or move.
            with db:db.execute("UPDATE mega_books SET state='blocked',error=? WHERE book_key=?",(MEGA_REVIEW,key))
            if isinstance(exc,MegaUnavailable):raise
            raise ManagerError(MEGA_REVIEW)

def mega_recover_one(db,tree,root,b,record):
    # Reconcile only the known managed folder, never adopt an unknown handle.
    # A lost reply may have committed all/some files. Download and hash every
    # remote entry before accepting it; unknown/different files stay blocked.
    key=mega_book_key(b);rel=b["path"];handle=record["handle"]
    if not MEGA_HANDLE.fullmatch(handle) or record["path"]!=rel or record["archive"]:raise ManagerError(MEGA_REVIEW)
    if not tree.cli.idle():raise ManagerError(MEGA_REVIEW)
    old=json.loads(record["files"]);local=mega_local_files(root,b,old)
    parts=("Library",)+mega_parts(rel);tree.check_root()
    entry=tree.cli.listing(tree.directory(parts[:-1])).get(parts[-1])
    if not entry or not entry["dir"] or entry["handle"]!=handle:raise ManagerError(MEGA_REVIEW)
    children=tree.cli.listing(handle)
    if any(n not in local or e["dir"] or e["size"]!=local[n]["size"] for n,e in children.items()):raise ManagerError(MEGA_REVIEW)
    verified={}
    if children:
        with tempfile.TemporaryDirectory(prefix="bwm-mega-check-",dir=str(mega_data_dir(db))) as tmp:
            tree.cli.get(handle,tmp)
            folders=list(Path(tmp).iterdir())
            if len(folders)!=1 or folders[0].is_symlink() or not folders[0].is_dir():raise ManagerError(MEGA_REVIEW)
            actual={mega_component(p.name):p for p in folders[0].iterdir()}
            if set(actual)!=set(children) or len(actual)!=len(list(folders[0].iterdir())):raise ManagerError(MEGA_REVIEW)
            for n,p in actual.items():
                if p.is_symlink() or not p.is_file() or p.stat().st_size!=local[n]["size"] or hash_file(p).hex()!=local[n]["sha"]:raise ManagerError(MEGA_REVIEW)
                if mega_stamp(Path(local[n]["local"]).stat())!=local[n]["stamp"]:raise ManagerError(MEGA_REVIEW)
                verified[n]=mega_record_file(local[n],children[n]["handle"])
    if not tree.cli.idle():raise ManagerError(MEGA_REVIEW)
    mega_root_check(db,tree.config);tree.check_root();mega_remote_check(tree,parts,handle,verified)
    mega_book_save(db,key,rel,handle,verified,"done" if set(verified)==set(local) else "error", "" if set(verified)==set(local) else MEGA_REVIEW)
    return dict(db.execute("SELECT * FROM mega_books WHERE book_key=?",(key,)).fetchone())

def mega_run(db,progress=None,cli=None,audit=False,retry=False):
    with mega_lock(db):
        cfg=mega_config(db)
        if not cfg or get_setting(db,"mega_enabled")!="1":return mega_status(db)
        root=mega_root_check(db,cfg);cli=cli or MegaCLI();tree=MegaTree(cli,cfg);quota=cli.quota()
        mega_save(db,"mega_quota",quota)
        catalog=scan(db)
        if catalog["errors"]:raise ManagerError("MEGA: неполное сканирование. Изменения в облаке остановлены.")
        records={r["book_key"]:dict(r) for r in db.execute("SELECT * FROM mega_books")}
        books=catalog["books"];keys={mega_book_key(b) for b in books}
        if len(keys)!=len(books):raise ManagerError(MEGA_CONFLICT)
        # Prevent two different local folders from sharing an encoded cloud path.
        seen={}
        for b in books:
            raw=tuple(unicodedata.normalize("NFC",x) for x in PurePosixPath(b["path"]).parts)
            if len(raw)!=3:continue
            mapped=mega_parts(b["path"])
            for depth in (1,2,3):
                old=seen.setdefault(mapped[:depth],raw[:depth])
                if old!=raw[:depth]:raise ManagerError(MEGA_CONFLICT)
        all_ready=[b for b in books if b["ready"]];ready_count=len(all_ready)
        ready_books=[b for b in all_ready if not retry or records.get(mega_book_key(b),{}).get("state") in ("blocked","inflight","error")]
        total=len(ready_books);processed=uploaded=errors=0;run_error="";last_quota=time.monotonic()
        def save_progress():
            mega_save(db,"mega_summary",{"readyCount":ready_count,"processed":processed,"runTotal":total,"pending":total-processed,"runError":run_error,"retry":retry,"audit":audit})
        save_progress()
        parent_pid=os.getppid()
        def running():
            return get_setting(db,"mega_enabled")=="1" and os.getppid()==parent_pid and get_setting(db,"root")==str(root)
        for i,b in enumerate(ready_books):
            if not running():break
            key=mega_book_key(b);record=records.get(key);mega_root_check(db,cfg)
            try:
                if retry and record and record["state"] in ("blocked","inflight"):
                    record=mega_recover_one(db,tree,root,b,record)
                if record and record["state"] in ("blocked","inflight"):
                    errors+=1
                elif record and record["state"]=="archived":
                    # Reappeared folder with the same inode: preserve archived copy.
                    errors+=1
                else:
                    if mega_sync_one(db,tree,root,b,record,quota,audit):uploaded+=1
            except (OSError,ManagerError) as exc:
                errors+=1
                if str(exc)==MEGA_QUOTA or isinstance(exc,MegaUnavailable):
                    run_error=str(exc);save_progress();break
                current=db.execute("SELECT state FROM mega_books WHERE book_key=?",(key,)).fetchone()
                if not current or current["state"] not in ("blocked","inflight"):
                    old=json.loads(record["files"]) if record else {}
                    mega_book_save(db,key,record["path"] if record else b["path"],record["handle"] if record else "",old,"error",str(exc) if isinstance(exc,ManagerError) else MEGA_ERROR)
            processed+=1
            save_progress()
            if time.monotonic()-last_quota>=30:
                try:quota=cli.quota();mega_save(db,"mega_quota",quota);last_quota=time.monotonic()
                except MegaUnavailable as exc:run_error=str(exc);save_progress();break
                except ManagerError:pass
            if progress:
                counts=db.execute("SELECT count(*),coalesce(sum(CASE WHEN state='done' THEN 1 ELSE 0 END),0) FROM mega_books WHERE state IN ('done','blocked','inflight','error')").fetchone()
                progress(dict(type="mega",processed=processed,total=total,uploaded=uploaded,errors=counts[0]-counts[1],confirmed=counts[1],quota=quota,book=b["title"]))
        # Missing books are archived only after two healthy scans at least 120s apart.
        # A missing mount, empty catalog, or mass disappearance never triggers moves.
        absent=[r for k,r in records.items() if k not in keys and r["state"]=="done"]
        if not retry and not run_error and running() and processed==total and books and len(absent)<=max(3,min(20,len(records)//10)):
            for r in absent:
                if not running():break
                mega_root_check(db,cfg);key=r["book_key"];oldparts=mega_parts(r["path"])
                candidate=root.joinpath(*PurePosixPath(r["path"]).parts)
                # A missing entire parent or a symlink is ambiguous, not a deletion.
                if not candidate.parent.is_dir() or any(p.is_symlink() for p in (candidate,candidate.parent,candidate.parent.parent)) or os.path.lexists(str(candidate)):
                    continue
                if not r["missing"]:
                    with db:db.execute("UPDATE mega_books SET missing=? WHERE book_key=?",(int(time.time()),key))
                    continue
                if time.time()-r["missing"]<120:continue
                try:
                    tree.check_root()
                    files=json.loads(r["files"]);src=("Library",)+oldparts
                    mega_remote_check(tree,src,r["handle"],files)
                    dest=("Deleted books",mega_token())+oldparts
                    tree.directory(dest[:-1],True)
                    mega_book_save(db,key,r["path"],r["handle"],files,"inflight",archive="/".join(dest))
                    tree.move(r["handle"],tree.directory(src[:-1]),src[-1],dest)
                    mega_book_save(db,key,r["path"],r["handle"],files,"archived",archive="/".join(dest))
                except (OSError,ManagerError):
                    with db:db.execute("UPDATE mega_books SET state='blocked',error=? WHERE book_key=?",(MEGA_REVIEW,key))
        # Reset absence observations whenever the original identity is present.
        with db:
            db.executemany("UPDATE mega_books SET missing=0 WHERE book_key=?",[(k,) for k in keys])
            if not run_error and processed==total:put_setting(db,"mega_last",now())
        if not run_error:
            try:mega_save(db,"mega_quota",cli.quota())
            except ManagerError:pass
        return mega_status(db)

def mega_restore(db,key,cli=None):
    with mega_lock(db):
        cfg=mega_config(db)
        if not cfg:raise ManagerError(MEGA_MISSING)
        root=mega_root_check(db,cfg);cli=cli or MegaCLI();tree=MegaTree(cli,cfg)
        r=db.execute("SELECT * FROM mega_books WHERE book_key=?",(key,)).fetchone()
        if not r or r["state"] not in ("done","archived"):raise ManagerError(MEGA_CONFLICT)
        files=json.loads(r["files"])
        parts=tuple(mega_component(x) for x in r["archive"].split("/")) if r["state"]=="archived" else ("Library",)+mega_parts(r["path"])
        if parts[0] not in ("Library","Deleted books"):raise ManagerError(MEGA_CONFLICT)
        mega_remote_check(tree,parts,r["handle"],files)
        target=locate(root,r["path"],exists=False)
        if os.path.lexists(str(target)):raise ManagerError("MEGA: папка книги уже существует. Восстановление не перезаписывает файлы.")
        parent=target.parent
        # Parent path may have been deleted. Recreate only within the chosen root.
        parent.mkdir(parents=True,exist_ok=True)
        locate(root,str(parent.relative_to(root)),depth=2)
        with tempfile.TemporaryDirectory(prefix=".bwm-mega-restore-",dir=str(parent)) as d:
            cli.get(r["handle"],d)
            children=list(Path(d).iterdir())
            if len(children)!=1 or children[0].is_symlink() or not children[0].is_dir():raise ManagerError(MEGA_ERROR)
            folder=children[0];actual={mega_component(p.name):p for p in folder.iterdir()}
            if set(actual)!=set(files) or len(list(folder.iterdir()))!=len(actual):raise ManagerError(MEGA_ERROR)
            for n,f in files.items():
                p=actual[n]
                if p.is_symlink() or not p.is_file() or p.stat().st_size!=f["size"] or hash_file(p).hex()!=f["sha"]:raise ManagerError(MEGA_ERROR)
            # Restore the original local names only after byte verification.
            originals={n:mega_original_name(n,f) for n,f in files.items()}
            if len(set(originals.values()))!=len(originals):raise ManagerError(MEGA_CONFLICT)
            for n,original in originals.items():
                if n!=original:
                    dest=folder/original
                    if os.path.lexists(str(dest)):raise ManagerError(MEGA_CONFLICT)
                    actual[n].rename(dest)
            mega_root_check(db,cfg);locate(root,r["path"],exists=False)
            if os.path.lexists(str(target)):raise ManagerError(MEGA_CONFLICT)
            if sys.platform=="darwin":rename_exclusive(folder,target)
            else:os.rename(folder,target) # tests only; native release uses exclusive rename
        if r["state"]=="archived":
            # Keep the archival record even if the filesystem happens to reuse an inode.
            with db:db.execute("UPDATE mega_books SET book_key=? WHERE book_key=?",("archive:"+mega_token(),key))
        if r["state"]=="done":
            # A restored active book now has a new inode. Keep its cloud link.
            restored=mega_identity(target)
            with db:db.execute("UPDATE mega_books SET book_key=?,missing=0 WHERE book_key=?",(restored,key))
        return {"path":r["path"]}


def sync_progress(payload):
    # Only JSON progress metadata, never session headers, file contents or URLs.
    print(json.dumps({"progressEvent":payload},ensure_ascii=False),flush=True)


def dispatch(db,a):
    load_formats(db)
    action=a.get("action")
    if action=="mega_status":return mega_status(db)
    if action=="mega_probe":return mega_probe(db)
    if action=="mega_connect":return mega_connect(db)
    if action=="mega_pause":
        with db:put_setting(db,"mega_enabled","0")
        return mega_status(db)
    if action=="mega_restart":
        with mega_lock(db):
            cfg=mega_config(db)
            if not cfg:raise ManagerError(MEGA_MISSING)
            mega_root_check(db,cfg);cli=MegaCLI()
            if cli.restart()!=cfg["account"]:raise ManagerError(MEGA_ACCOUNT)
            MegaTree(cli,cfg);mega_save(db,"mega_quota",cli.quota())
            summary=json.loads(get_setting(db,"mega_summary","{}"));summary["runError"]="";mega_save(db,"mega_summary",summary)
            return mega_status(db)
    if action=="mega_run":
        try:return mega_run(db,sync_progress if a.get("emitProgress") else None,audit=bool(a.get("audit")),retry=bool(a.get("retry")))
        except (OSError,ManagerError) as exc:
            summary=json.loads(get_setting(db,"mega_summary","{}"))
            summary["runError"]=str(exc) if isinstance(exc,ManagerError) else MEGA_ERROR
            mega_save(db,"mega_summary",summary)
            raise
    if action=="mega_restore":return mega_restore(db,a.get("key",""))
    if action=="mockup_settings":return mockup_settings(db)
    if action=="import_mockup_template":return import_mockup_template(db,a.get("source",""))
    if action=="required_formats":
        put_setting(db,"required_formats",json.dumps(validate_formats(a.get("formats"))));db.commit();return {}
    if action=="disconnect_site":
        with db:
            for k in ("sync_url","sync_key","sync_view","site_name","last_sync","admin_url"): db.execute("DELETE FROM settings WHERE key=?",(k,))
            db.execute("DELETE FROM online_books")
            db.execute("UPDATE book_state SET online_id=NULL")
        return {}
    if action in ("check_update","prepare_update"):
        from updater import check_update, prepare_update
        return check_update() if action=="check_update" else prepare_update(a,Path(db.execute("PRAGMA database_list").fetchone()[2]).parent)

    if action=="setup_inspect":return setup_inspect(a.get("source"),a.get("formats"),a.get("mode"))
    if action=="setup_apply":return setup_apply(db,a)
    if action=="setup_skip":
        with db:put_setting(db,"setup_done","1")
        return {}
    if action=="sync_probe":return sync_probe(db,a)
    if action=="sync_connect":return sync_connect(db,a)
    if action=="set_root": return {"root":set_root(db,a["source"])}
    if action=="scan": return scan(db)
    if action=="pdf_text_check":return pdf_text_check_run(db,a.get("path"))
    if action=="pdf_text_pause":
        paused=a.get("paused")
        if not isinstance(paused,bool):raise ManagerError("Некорректный выбор.")
        with db:put_setting(db,"pdf_text_paused","1" if paused else "0")
        return {"pdfTextPaused":paused}
    if action=="epub_branding_get":return branding_settings(db)
    if action=="epub_branding_save":return save_branding(db,a.get("branding"))
    if action in ("author_merge_plan","author_merge"):return author_merge(db,a,action=="author_merge")
    if action=="settings": return {"adminUrl":get_setting(db,"admin_url"),"name":get_setting(db,"site_name"),"url":get_setting(db,"sync_url"),"view":get_setting(db,"sync_view","published_books"),"hasKey":bool(get_setting(db,"sync_key")),"synced":get_setting(db,"last_sync")}
    if action=="sync_config": sync_config(db,a);return {}
    if action=="admin_config":return site_config(db,a)
    if action=="api_sync":return api_sync(db,SiteAPI(db,a),sync_progress if a.get("emitProgress") else None)
    if action=="publish_prepare":return publication_prepare(db,a)
    if action=="publish_prepare_batch":return publication_prepare_batch(db,a,sync_progress if a.get("emitProgress") else None)
    if action=="publish_authors":
        code=a.get("language")
        if code not in LANGS:raise ManagerError("Сайт поддерживает четыре языка: az, en, ru, tr.")
        authors=SiteAPI(db,a).entities("authors",code)
        return {"authors":authors,"unknownAuthorIds":[r["id"] for r in authors if norm(r["name"]) in UNKNOWN_AUTHORS]}
    if action=="publish_batch":return publication_batch(db,a,sync_progress if a.get("emitProgress") else None)
    if action=="publish_run":return publication_run(db,a,sync_progress if a.get("emitProgress") else None)
    if action=="history":return {"rows":[dict(r) for r in db.execute("SELECT * FROM operations ORDER BY id DESC LIMIT 100")]}
    if action=="undo_rename":return undo_rename(db)
    if action=="sync": return sync_remote(db)
    if action=="create":
        result=create_book(root_of(db),a);journal(db,"create",result["path"]);return result
    if action=="word_audit":
        return word_audit(root_of(db),a.get("paths"))
    if action=="auto_fix_plan":
        cache=ValidationCache(db)
        result=auto_fix_plan(root_of(db),a.get("paths"),a.get("code","all"),cache)
        cache.finish()
        return result
    if action=="auto_fix_apply":
        return auto_fix_apply(db,root_of(db),a.get("jobs"),a.get("code","all"))
    if action in ("correction_plan","correct_files"):
        root=root_of(db);plan,conflicts=correction_plan(root,a.get("paths"),a.get("code"))
        if action=="correction_plan":
            return {"count":len(plan),"changes":[[str(x.relative_to(root)),str(y.relative_to(root))] for x,y in plan[:100]],"conflicts":len(conflicts)}
        failures=list(conflicts);done=0
        for src,dst in plan:
            try:move_safe(src,dst);done+=1
            except (OSError,ManagerError):failures.append(str(src.relative_to(root)))
        return {"count":done,"failures":failures}
    if action in ("archive_plan","archive_export"):
        root=root_of(db);items=archive_selection(root,a.get("paths"),a.get("kinds"),bool(a.get("allFiles")))
        if action=="archive_plan":return {"count":len(items),"size":sum(p.stat().st_size for p in items)}
        return write_archive(root,items,a["target"])
    if action=="create_category":
        root=root_of(db); lang=clean_name(a.get("language"),"язык"); cat=clean_name(a.get("category"),"категория")
        language=locate(root,lang,depth=1); (language/cat).mkdir(exist_ok=False); return {}
    if action=="create_language":
        root=root_of(db); (root/clean_name(a.get("language"),"язык")).mkdir(exist_ok=False); return {}
    if action=="online_search":
        q=norm(a.get("query","")); rows=[dict(r) for r in db.execute("SELECT id,title,author,language FROM online_books")]
        folded=loose_title(q)
        return {"rows":[r for r in rows if not q or q in norm(r["title"]+" "+r["author"]+" "+r["language"]) or folded and folded in loose_title(r["title"]+" "+r["author"])] [:50]}
    if action=="export_backup":
        rows=[dict(r) for r in db.execute("SELECT id,priority,online_id FROM book_state")]
        return {"text":json.dumps({"version":1,"root":get_setting(db,"root"),"states":rows,"authorAliases":author_aliases(db,root_of(db)) if get_setting(db,"root") else []},ensure_ascii=False,indent=2)}
    if action=="import_backup":
        p=Path(a["source"])
        if p.stat().st_size>15*1024*1024: raise ManagerError("Слишком большой файл резервной копии.")
        obj=json.loads(p.read_text(encoding="utf-8"))
        if not isinstance(obj,dict) or obj.get("version")!=1 or not isinstance(obj.get("states"),list):
            raise ManagerError("Не распознана резервная копия сведений.")
        existing={b["id"] for b in scan(db)["books"]}
        records=[]
        for row in obj["states"]:
            if not isinstance(row,dict) or not isinstance(row.get("id"),str) or row.get("priority") not in ("high","normal","low"): raise ManagerError("Неверная запись резервной копии.")
            if row["id"] not in existing: continue
            # Only restore a link when its ID is present in the currently synced catalog.
            link=row.get("online_id")
            if link is not None and not isinstance(link,str): raise ManagerError("Неверная ссылка в копии.")
            if link and not db.execute("SELECT 1 FROM online_books WHERE id=?",(link,)).fetchone(): link=None
            records.append((row["id"],row["priority"],link))
        with db:
            db.executemany("INSERT INTO book_state(id,priority,online_id) VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET priority=excluded.priority,online_id=excluded.online_id",records)
        # Alias metadata is optional for backward compatibility.
        aliases=obj.get("authorAliases",[])
        if obj.get("root")==get_setting(db,"root") and isinstance(aliases,list):
            valid_languages={p.name for p in subdirs(root_of(db))}
            with db:
                for row in aliases[:10000]:
                    if not isinstance(row,dict) or row.get("language") not in valid_languages or not all(isinstance(row.get(k),str) and row[k].strip() and len(row[k])<=200 for k in ("alias","canonical")):continue
                    if row["alias"]!=row["canonical"]:
                        db.execute("INSERT OR IGNORE INTO author_aliases VALUES(?,?,?,?)",(str(root_of(db)),row["language"],author_name(row["alias"]),author_name(row["canonical"])))
        return {"count":len(records)}
    root,folder,b=get_book(db,a.get("path"),action in ("detail","manual_publication"))
    if action=="manual_publication":return manual_publication(db,root,b,a.get("published"))
    if action=="detail":
        description,warning=read_description(folder)
        b["description"]=description;b["descriptionWarning"]=warning
        state=db.execute("SELECT * FROM book_state WHERE id=?",(b["id"],)).fetchone()
        return {"book":b}
    if action=="open_folder": return {"openPath":str(folder)}
    if action=="open_file": return {"openPath":str(selected_file(folder,a["kind"]))}
    if action=="open_aux_word":
        p=next((p for p in additional_word_paths(folder) if p.name==a.get("name")),None)
        if p is None or not is_regular(p):raise ManagerError("Файл отсутствует или найдено несколько вариантов.")
        return {"openPath":str(p)}
    if action=="image": return {"data":thumb(selected_file(folder,a["kind"]),int(a.get("limit",400)))}
    if action=="save_description": return {"name":save_desc(folder,a.get("text"))}
    if action=="attach":
        name=move_ready(root,folder,a["kind"],a["source"],bool(a.get("replace",False)));journal(db,"attach",a["path"]);return {"name":name}
    if action=="ignore_warning":
        p=selected_file(folder,a["kind"]);result=inspect_file(p,p.stat().st_size)
        if result.get("severity")!="warning" or not result.get("issue") or a["kind"]=="epub":raise ManagerError("Это замечание нельзя игнорировать.")
        with db:db.execute("INSERT INTO ignored_warnings(path,stamp,issue) VALUES(?,?,?) ON CONFLICT(path) DO UPDATE SET stamp=excluded.stamp,issue=excluded.issue",(str(p),file_stamp(p),result["issue"]))
        return {}
    if action=="online_reconcile_plan":return online_reconcile(db,root,folder,b,a)
    if action=="online_reconcile":return online_reconcile(db,root,folder,b,a,True)
    if action=="rename_plan":
        parent=category_folder(root,a.get("language"),a.get("category")) if "language" in a else folder.parent
        target,changes=rename_plan(folder,a.get("title"),a.get("author"),parent)
        return {"old":str(folder.relative_to(root)),"new":str(target.relative_to(root)),"changes":[[x.name,y.name] for x,y in changes]}
    if action=="rename":
        parent=category_folder(root,a.get("language"),a.get("category"),create=True) if "language" in a else folder.parent
        return {"path":rename_logged(db,root,folder,a.get("title"),a.get("author"),parent)}
    if action=="mockup_edit_state":return mockup_edit_state(db,folder)
    if action=="preview_mockup_edit":return preview_mockup_edit(db,folder,a)
    if action=="replace_mockup":
        result=replace_mockup(db,folder,a);journal(db,"edit-mockup",a["path"]);return result
    if action=="create_mockup":
        result=create_mockup(db,folder);journal(db,"create-mockup",a["path"]);return result
    if action=="create_pdf":
        result=create_pdf(folder);journal(db,"create-pdf",a["path"]);return result
    if action=="check_site_word":return check_site_word(db,b)
    if action=="convert_word":
        done=convert_word(folder,a.get("stamp"))
        if done:journal(db,"convert",str(folder.relative_to(root)))
        return {"changed":done}
    if action=="trash_prepare":return {"trashPath":str(folder)}
    if action=="embed_cover":
        site=site_credit_settings(db,b["languageCode"])
        embed_cover_backup(folder,selected_file(folder,"epub"),selected_file(folder,"jpg"),site=site);journal(db,"cover",a["path"]);return {}
    if action=="priority":
        v=a.get("priority")
        if v not in ("high","normal","low"): raise ManagerError("Некорректный приоритет.")
        with db: db.execute("INSERT INTO book_state(id,priority) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET priority=excluded.priority",(b["id"],v))
        return {}
    if action=="link_online":
        rid=str(a.get("online_id") or "")
        if rid:
            remote=db.execute("SELECT language FROM online_books WHERE id=?",(rid,)).fetchone()
            if not remote:raise ManagerError("Книга не найдена в синхронизированном каталоге.")
            if lang_code(remote["language"])!=b["languageCode"]:raise ManagerError("Сначала сопоставьте книгу с сайтом на том же языке.")
            if db.execute("SELECT 1 FROM book_state WHERE online_id=? AND id<>?",(rid,b["id"])).fetchone():raise ManagerError("Книга сайта уже связана с другой локальной книгой.")
        with db: db.execute("INSERT INTO book_state(id,online_id) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET online_id=excluded.online_id",(b["id"],rid or None))
        return {}
    raise ManagerError("Неизвестное действие.")

def localized_result(result,language):
    from translations import translate
    def book(b):
        for f in b.get("files",{}).values():
            if f and f.get("issue"): f["issue"]=translate(f["issue"],language)
            if f and f.get("epubCheck") and f["epubCheck"].get("error"): f["epubCheck"]["error"]=translate(f["epubCheck"]["error"],language)
        b["warnings"]=[translate(x,language) for x in b.get("warnings",[])]
        for d in b.get("diagnostics",[]): d["message"]=translate(d["message"],language)
        if b.get("descriptionWarning"): b["descriptionWarning"]=translate(b["descriptionWarning"],language)
        if b.get("epubCheck") and b["epubCheck"].get("error"): b["epubCheck"]["error"]=translate(b["epubCheck"]["error"],language)
    if "book" in result: book(result["book"])
    for b in result.get("books",[]):book(b)
    for failure in result.get("failures",[])+result.get("items",[])+result.get("results",[])+result.get("errors",[]):
        if isinstance(failure,dict):
            for field in ("error","reason"):
                if failure.get(field):failure[field]=translate(failure[field],language)
    if result.get("runError"):result["runError"]=translate(result["runError"],language)
    if result.get("actual") and result.get("issue"):result["issue"]=translate(result["issue"],language)
    return result

def main():
    language="ru"
    try:
        data_dir=Path(sys.argv[1]).expanduser()
        a=json.load(sys.stdin)
        language=a.get("uiLanguage","ru")
        if a.get("action")=="pdf_text_check":
            try:os.nice(8)
            except (AttributeError,OSError):pass
        with contextlib.closing(catalog_state(data_dir)) as db:
            result=dispatch(db,a)
        print(json.dumps({"ok":True,**localized_result(result,language)},ensure_ascii=False))
    except Exception as e:
        from translations import translate
        print(json.dumps({"ok":False,"error":translate(str(e),language),"stopBatch":isinstance(e,WordBatchStop)},ensure_ascii=False))
if __name__=="__main__": main()
