"""Local catalog backend for Book Workflow Manager. No external packages."""
import base64
import contextlib
import copy
import csv
import datetime as dt
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unicodedata
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile

BASE_FORMATS = {"pdf": (".pdf",), "docx": (".docx", ".doc"), "epub": (".epub",),
           "jpg": (".jpg", ".jpeg"), "png": (".png",), "txt": (".txt",)}
FORMATS = dict(BASE_FORMATS)
REQUIRED = tuple(BASE_FORMATS)
APP_VERSION = "1.3.0"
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

def now():
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

def norm(s):
    s = unicodedata.normalize("NFC", str(s or "")).replace("İ", "i").replace("ı", "i").casefold()
    s = re.sub(r"[\W_]+", " ", s, flags=re.UNICODE)
    return " ".join(s.split())

def lang_code(s):
    n = norm(s)
    for code, aliases in LANGS.items():
        if n in {norm(a) for a in aliases}:
            return code
    return n

def split_name(s):
    parts = re.split(r"\s+[-–—]\s+", s)
    return (" - ".join(parts[:-1]), parts[-1]) if len(parts)>1 else (s, "")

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
        return sorted((p for p in path.iterdir() if not p.name.startswith(".") and not p.is_symlink()), key=lambda x:norm(x.name))
    except OSError as e:
        raise ManagerError("Не удалось прочитать папку: " + str(path) + " — " + str(e))

def subdirs(path):
    return [p for p in children(path) if p.is_dir()]

def file_matches(folder):
    groups = {k:[] for k in FORMATS}
    for p in children(folder):
        if p.is_file():
            for typ, ext in FORMATS.items():
                if p.suffix.lower() in ext:
                    groups[typ].append(p)
                    break
    return groups

def same_name(a,b):
    return unicodedata.normalize("NFC",a)==unicodedata.normalize("NFC",b)

def choose_file(folder, paths):
    if not paths: return None
    exact = [p for p in paths if same_name(p.stem,folder.name)]
    if len(exact)==1: return exact[0]
    similar = [p for p in paths if norm(p.stem)==norm(folder.name)]
    return similar[0] if len(similar)==1 else (paths[0] if len(paths)==1 else None)

VALIDATION_VERSION=1
class ValidationCache:
    """Only diagnostics, never book content, are kept in the local catalog."""
    def __init__(self,db):
        self.db=db
        self.entries={r["path"]:(r["stamp"],r["result"]) for r in db.execute("SELECT path,stamp,result FROM validation_cache")}
        self.changes=[]
        self.seen=set()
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
    def finish(self,prune=False):
        if not self.changes and not prune:return
        with self.db:
            self.db.executemany("INSERT INTO validation_cache(path,stamp,result) VALUES(?,?,?) ON CONFLICT(path) DO UPDATE SET stamp=excluded.stamp,result=excluded.result",self.changes)
            if prune:
                self.db.executemany("DELETE FROM validation_cache WHERE path=?",((key,) for key in self.entries.keys()-self.seen))

def inspect_file(p,size):
    """Bounded format checks; not a full document renderer or forensic validator."""
    issue=""
    epub_check=None
    ext=p.suffix.lower()
    if not size: issue="Пустой файл"
    else:
        try:
            with p.open("rb") as f:
                sig=f.read(2048)
                if ext==".pdf":
                    # Some readable PDF generators insert whitespace or BOM before the header.
                    if not re.search(rb"%PDF-[0-9]+\.[0-9]+",sig[:1024]):
                        issue="Не обнаружен заголовок PDF"
                    else:
                        f.seek(max(0,size-65536))
                        if b"%%EOF" not in f.read(65536): issue="Не найден завершающий маркер PDF"
                elif ext==".doc" and not sig.startswith(bytes.fromhex("D0CF11E0A1B11AE1")):
                    issue="Необычный заголовок DOC"
                elif ext==".jpg" or ext==".jpeg":
                    if not sig.startswith(b"\xff\xd8\xff"): issue="Не обнаружена сигнатура JPEG"
                elif ext==".png" and (not sig.startswith(b"\x89PNG\r\n\x1a\n") or sig[12:16]!=b"IHDR"):
                    issue="Не обнаружена сигнатура PNG"
            if ext==".docx":
                with zipfile.ZipFile(p) as z:
                    if "word/document.xml" not in z.namelist(): issue="DOCX не содержит word/document.xml"
                    elif z.getinfo("word/document.xml").file_size<=2*1024*1024:
                        ET.fromstring(z.read("word/document.xml"))
            elif ext==".epub":
                epub_check=epub_info(p)
                if epub_check.get("error"): issue="Не удалось прочитать структуру EPUB: "+epub_check["error"]
                elif not epub_check.get("cover"): issue="В EPUB не обнаружена обозначенная обложка"
            elif ext==".txt":
                if size>MAX_TEXT: issue="TXT слишком большой для встроенного редактора."
                elif not p.read_text(encoding="utf-8-sig").strip(): issue="Описание пустое"
        except UnicodeDecodeError:
            issue="TXT не в UTF-8. Откройте исходный файл в редакторе."
        except (OSError,ValueError,zipfile.BadZipFile,ET.ParseError,RuntimeError,KeyError) as e:
            issue="Не удалось прочитать структуру файла: "+str(e)
    return {"issue":issue,"epubCheck":epub_check}

def file_info(folder,p,deep=False,cache=None):
    st=p.stat()
    result=cache.check(p,st) if cache is not None else inspect_file(p,st.st_size) if deep else {"issue":"" if st.st_size else "Пустой файл","epubCheck":None}
    return {"name":p.name,"size":st.st_size,"modified":st.st_mtime_ns,
            "issue":result["issue"],"epubCheck":result.get("epubCheck"),"canonical":same_name(p.stem,folder.name)}

def book_record(root, folder, deep=False,cache=None):
    rel = folder.relative_to(root)
    lang, cat, folder_name = rel.parts
    title, author = split_name(folder_name)
    groups = file_matches(folder)
    files, alternatives, warnings = {},{},[]
    if not author: warnings.append("Автор не указан в названии папки")
    for k, paths in groups.items():
        chosen = choose_file(folder,paths)
        files[k] = file_info(folder,chosen,deep,cache) if chosen else None
        alternatives[k] = [p.name for p in paths]
        if len(paths)>1: warnings.append(k.upper()+": несколько файлов")
        if not paths and k in REQUIRED: warnings.append(k.upper()+": обязательный файл отсутствует")
        if chosen and files[k]["issue"]: warnings.append(k.upper()+": "+files[k]["issue"])
        if any(not same_name(p.stem,folder_name) for p in paths): warnings.append(k.upper()+": имя отличается от папки")
    present=sum(1 for k in REQUIRED if files[k] and files[k]["size"]>0)
    st=folder.stat()
    return {"path":str(rel),"id":str(st.st_dev)+":"+str(st.st_ino),"folder":folder_name,
            "title":title,"author":author,"language":lang,"languageCode":lang_code(lang),
            "category":cat,"files":files,"alternatives":alternatives,"warnings":warnings,
            "present":present,"total":len(REQUIRED),"progress":round(100*present/len(REQUIRED)),"modified":st.st_mtime,
            "epubCheck":files["epub"].get("epubCheck") if files.get("epub") else None}

def catalog_state(data_dir):
    data_dir.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(str(data_dir/"catalog.sqlite3"),timeout=15)
    db.row_factory=sqlite3.Row
    db.executescript("""
      CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS book_state(id TEXT PRIMARY KEY, priority TEXT NOT NULL DEFAULT 'normal', online_id TEXT);
      CREATE TABLE IF NOT EXISTS online_books(id TEXT PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL, language TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS validation_cache(path TEXT PRIMARY KEY, stamp TEXT NOT NULL, result TEXT NOT NULL);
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

def online_index(db):
    rows=[dict(r) for r in db.execute("SELECT id,title,author,language FROM online_books")]
    by_id={r["id"]:r for r in rows}; by_title={}
    for r in rows:
        by_title.setdefault((lang_code(r["language"]),norm(r["title"])),[]).append(r)
    return by_id,by_title

def online_status(b,state,idx,synced):
    if not synced: return {"status":"unknown","candidates":[]}
    by_id,by_title=idx
    manual=(state or {}).get("online_id")
    if manual:
        return {"status":"published","id":manual,"candidates":[]} if manual in by_id else {"status":"review","candidates":[]}
    candidates=by_title.get((b["languageCode"],norm(b["title"])),[])
    exact=[r for r in candidates if norm(r["author"])==norm(b["author"])]
    if len(exact)==1 and b["author"]:
        return {"status":"published","id":exact[0]["id"],"candidates":[]}
    if candidates: return {"status":"review","candidates":candidates[:20]}
    return {"status":"not-found","candidates":[]}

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

def scan(db):
    load_formats(db)
    meta={"formats":list(FORMATS),"requiredFormats":list(REQUIRED),"integration":{"connected":bool(get_setting(db,"sync_url")),"name":get_setting(db,"site_name")}}
    root=get_setting(db,"root")
    if not root: return {"root":"","books":[],"languages":[],"synced":get_setting(db,"last_sync"),**meta}
    root=root_of(db)
    states={r["id"]:dict(r) for r in db.execute("SELECT * FROM book_state")}
    idx=online_index(db); synced=get_setting(db,"last_sync")
    books=[]; hierarchy=[]; errors=[];cache=ValidationCache(db)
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
                    b["online"]=online_status(b,state,idx,synced)
                    books.append(b)
                except (OSError,ManagerError) as e: errors.append(str(e))
        hierarchy.append({"name":lang.name,"categories":categories})
    cache.finish(prune=not errors)
    counts={}
    for b in books:
        key=(b["languageCode"],norm(b["title"]),norm(b["author"]))
        counts[key]=counts.get(key,0)+1
    for b in books:
        key=(b["languageCode"],norm(b["title"]),norm(b["author"]))
        b["duplicate"]=counts[key]>1
    return {"root":str(root),"books":books,"languages":hierarchy,"synced":synced,"errors":errors,**meta}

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

def rename_plan(folder,title,author):
    name=book_name(title,author); target=folder.with_name(name)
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
    # Case-only rename on case-insensitive volumes needs an intermediate name.
    if dst.exists():
        tmp=src.with_name(".bookworkflow-rename-"+os.urandom(8).hex())
        src.rename(tmp)
        try: tmp.rename(dst)
        except Exception:
            tmp.rename(src); raise
    else: src.rename(dst)

def rename_book(folder,title,author):
    target,changes=rename_plan(folder,title,author)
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

def epub_info(path):
    try:
        with zipfile.ZipFile(path) as z:
            opf,p,m,manifest,_=epub_package(z)
            c=current_cover(m,manifest)
            if c is None: return {"cover":False}
            f=safe_zip_path(str(PurePosixPath(opf).parent),c.get("href",""))
            return {"cover":f in z.namelist() and z.getinfo(f).file_size>0,"type":c.get("media-type","")}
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

def embed_cover(epub,jpg):
    jpg_data=jpg.read_bytes()
    if not jpg_data.startswith(b"\xff\xd8\xff") or len(jpg_data)>30*1024*1024:
        raise ManagerError("Выберите корректную JPEG-обложку до 30 МБ.")
    fd,tmp=tempfile.mkstemp(prefix=".bookworkflow-epub-",suffix=".epub",dir=str(epub.parent)); os.close(fd)
    try:
        with zipfile.ZipFile(epub) as src:
            if "META-INF/signatures.xml" in src.namelist(): raise ManagerError("Подписанный EPUB не изменяется.")
            if any(x.flag_bits & 1 for x in src.infolist()): raise ManagerError("Зашифрованный EPUB не поддерживается.")
            opf,package,metadata,manifest,spine=epub_package(src)
            cover=current_cover(metadata,manifest)
            version=package.get("version","2.0")
            base=str(PurePosixPath(opf).parent)
            updates={}
            if cover is not None:
                target=safe_zip_path(base,cover.get("href",""))
                media=cover.get("media-type","")
                if target not in src.namelist(): raise ManagerError("Существующая обложка отсутствует в EPUB.")
                if media=="image/jpeg": updates[target]=jpg_data
                elif media=="image/png": updates[target]=jpeg_as_png(jpg)
                else: raise ManagerError("Существующая обложка имеет неподдерживаемый тип "+media+". Файл не изменён.")
            else:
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
            if check.infolist()[0].filename!="mimetype" or not epub_info(Path(tmp)).get("cover"): raise ManagerError("Проверка обложки не пройдена.")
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

def sync_config(db,args):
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
    if (get_setting(db,"sync_url"),get_setting(db,"sync_view","published_books")) != (url,view):
        db.execute("DELETE FROM online_books")
        db.execute("UPDATE book_state SET online_id=NULL")
        put_setting(db,"last_sync","")
    put_setting(db,"site_name",str(args.get("name",get_setting(db,"site_name"))).strip()[:100]);put_setting(db,"sync_url",url);put_setting(db,"sync_key",key);put_setting(db,"sync_view",view);db.commit()
    return True

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        raise ManagerError("Переадресация API запрещена.")

def sync_remote(db):
    url=get_setting(db,"sync_url"); key=get_setting(db,"sync_key"); view=get_setting(db,"sync_view","published_books")
    if not url or not key: raise ManagerError("Сначала настройте подключение.")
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
    with db:
        db.execute("DELETE FROM online_books")
        db.executemany("INSERT INTO online_books VALUES(?,?,?,?)",rows)
        put_setting(db,"last_sync",now())
    return {"count":len(rows),"synced":get_setting(db,"last_sync")}

def dispatch(db,a):
    load_formats(db)
    action=a.get("action")
    if action=="required_formats":
        put_setting(db,"required_formats",json.dumps(validate_formats(a.get("formats"))));db.commit();return {}
    if action=="disconnect_site":
        with db:
            for k in ("sync_url","sync_key","sync_view","site_name","last_sync"): db.execute("DELETE FROM settings WHERE key=?",(k,))
            db.execute("DELETE FROM online_books")
            db.execute("UPDATE book_state SET online_id=NULL")
        return {}
    if action in ("check_update","prepare_update"):
        from updater import check_update, prepare_update
        return check_update() if action=="check_update" else prepare_update(a,Path(db.execute("PRAGMA database_list").fetchone()[2]).parent)

    if action=="set_root": return {"root":set_root(db,a["source"])}
    if action=="scan": return scan(db)
    if action=="settings": return {"name":get_setting(db,"site_name"),"url":get_setting(db,"sync_url"),"view":get_setting(db,"sync_view","published_books"),"hasKey":bool(get_setting(db,"sync_key")),"synced":get_setting(db,"last_sync")}
    if action=="sync_config": sync_config(db,a);return {}
    if action=="sync": return sync_remote(db)
    if action=="create":
        root=root_of(db); lang=clean_name(a.get("language"),"язык"); category=clean_name(a.get("category"),"категория")
        cat=locate(root,lang+"/"+category,depth=2)
        dst=cat/book_name(a.get("title"),a.get("author"))
        dst.mkdir(exist_ok=False)
        return {"path":str(dst.relative_to(root))}
    if action=="create_category":
        root=root_of(db); lang=clean_name(a.get("language"),"язык"); cat=clean_name(a.get("category"),"категория")
        language=locate(root,lang,depth=1); (language/cat).mkdir(exist_ok=False); return {}
    if action=="create_language":
        root=root_of(db); (root/clean_name(a.get("language"),"язык")).mkdir(exist_ok=False); return {}
    if action=="online_search":
        q=norm(a.get("query","")); rows=[dict(r) for r in db.execute("SELECT id,title,author,language FROM online_books")]
        return {"rows":[r for r in rows if not q or q in norm(r["title"]+" "+r["author"]+" "+r["language"])][:50]}
    if action=="export_backup":
        rows=[dict(r) for r in db.execute("SELECT id,priority,online_id FROM book_state")]
        return {"text":json.dumps({"version":1,"root":get_setting(db,"root"),"states":rows},ensure_ascii=False,indent=2)}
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
        return {"count":len(records)}
    root,folder,b=get_book(db,a.get("path"),action=="detail")
    if action=="detail":
        description,warning=read_description(folder)
        b["description"]=description;b["descriptionWarning"]=warning
        state=db.execute("SELECT * FROM book_state WHERE id=?",(b["id"],)).fetchone()
        return {"book":b}
    if action=="open_folder": return {"openPath":str(folder)}
    if action=="open_file": return {"openPath":str(selected_file(folder,a["kind"]))}
    if action=="image": return {"data":thumb(selected_file(folder,a["kind"]),int(a.get("limit",400)))}
    if action=="save_description": return {"name":save_desc(folder,a.get("text"))}
    if action=="attach": return {"name":copy_ready(folder,a["kind"],a["source"],bool(a.get("replace",False)))}
    if action=="rename_plan":
        target,changes=rename_plan(folder,a.get("title"),a.get("author"))
        return {"old":folder.name,"new":target.name,"changes":[[x.name,y.name] for x,y in changes]}
    if action=="rename":
        target=rename_book(folder,a.get("title"),a.get("author"));return {"path":str(target.relative_to(root))}
    if action=="embed_cover":
        embed_cover(selected_file(folder,"epub"),selected_file(folder,"jpg"));return {}
    if action=="priority":
        v=a.get("priority")
        if v not in ("high","normal","low"): raise ManagerError("Некорректный приоритет.")
        with db: db.execute("INSERT INTO book_state(id,priority) VALUES(?,?) ON CONFLICT(id) DO UPDATE SET priority=excluded.priority",(b["id"],v))
        return {}
    if action=="link_online":
        rid=str(a.get("online_id") or "")
        if rid and not db.execute("SELECT 1 FROM online_books WHERE id=?",(rid,)).fetchone(): raise ManagerError("Книга не найдена в синхронизированном каталоге.")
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
        if b.get("descriptionWarning"): b["descriptionWarning"]=translate(b["descriptionWarning"],language)
        if b.get("epubCheck") and b["epubCheck"].get("error"): b["epubCheck"]["error"]=translate(b["epubCheck"]["error"],language)
    if "book" in result: book(result["book"])
    for b in result.get("books",[]):book(b)
    return result

def main():
    language="ru"
    try:
        data_dir=Path(sys.argv[1]).expanduser()
        a=json.load(sys.stdin)
        language=a.get("uiLanguage","ru")
        with contextlib.closing(catalog_state(data_dir)) as db:
            result=dispatch(db,a)
        print(json.dumps({"ok":True,**localized_result(result,language)},ensure_ascii=False))
    except Exception as e:
        from translations import translate
        print(json.dumps({"ok":False,"error":translate(str(e),language)},ensure_ascii=False))
if __name__=="__main__": main()
