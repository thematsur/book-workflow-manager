/* Test the real UI's pure filtering, progress and status logic without a browser. */
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
let src=fs.readFileSync(fs.existsSync(path.resolve(__dirname,"../Source/index.html"))?path.resolve(__dirname,"../Source/index.html"):path.resolve(__dirname,"index.html"),"utf8").match(/<script>([\s\S]+)<\/script>/)[1];
const mark='$("choose-root").onclick=chooseRoot;';
assert(src.includes(mark));
src=src.replace(mark,'globalThis.logic={getResults,stateFilter,status,stats,size,esc,filePresentation,diagnosticMatch,catLabel,ready,groupFiles,authorSimilar,authorRows,authorSuggestions,canMakePDF};return;'+mark);
const ctx={window:{},document:{getElementById:()=>({})}};vm.createContext(ctx);vm.runInContext(src,ctx);const c=ctx.logic;
const types=["pdf","docx","epub","jpg","png","txt"];
function b(title,author,language,category,p,online,priority){return {title,author,language,category,present:p,online:{status:online},priority,modified:0,files:Object.fromEntries(types.map((k,i)=>[k,i<p?{size:100}:null]))};}
const a=b("Ailə nümunəsi","Nümunə Müəllif","Azərbaycan","Ailə",6,"published","high"),r=b("Test","Author","English","Test",4,"not-found","low"),n=b("Книга","Автор","Русский","История",6,"not-found","normal");
const opts={query:"",filter:"all",lang:"",category:"",author:"",priority:"",missing:"",sort:"title"};
assert.equal(c.getResults([a,r,n],{...opts,query:"ailə"}).length,1);
assert.equal(c.getResults([a,r,n],{...opts,filter:"ready"}).length,2);
assert.equal(c.getResults([a,r,n],{...opts,filter:"ready-not-found"})[0].title,n.title);
assert.equal(c.getResults([a,r,n],{...opts,missing:"txt"})[0].title,r.title);
assert.equal(c.getResults([a,r,n],{...opts,lang:"Русский",category:"История"})[0].title,n.title);
assert.equal(c.getResults([a,r,n],{...opts,sort:"progress"})[0].title,r.title);
assert.equal(c.getResults([a,r,n],{...opts,sort:"progress"})[0].title,r.title);
assert.equal(c.stats([a,r,n]).published,1);
assert.equal(c.esc('<script>'),"&lt;script&gt;");
a.warnings=["PDF: warning"];r.warnings=[];n.duplicate=true;
assert.equal(c.stats([a,r,n]).issues,2);
assert.equal(c.getResults([a,r,n],{...opts,filter:"issues"}).length,2);
assert.equal(c.filePresentation(null,[],true).cls,"missing");
assert.equal(c.filePresentation(null,[],false).cls,"optional");
assert.equal(c.filePresentation(null,["a.pdf","b.pdf"],true).cls,"bad");
assert.equal(c.filePresentation({size:45,issue:"",canonical:true},["a.pdf"],true).cls,"good");
assert.equal(c.filePresentation({size:45,issue:"",canonical:false},["a.pdf"],true).cls,"bad");
assert.equal(c.filePresentation({size:45,issue:"Invalid PDF",canonical:true},["a.pdf"],true).cls,"bad");
assert.equal(c.filePresentation({size:0,issue:"",canonical:true},["a.pdf"],true).cls,"bad");
a.ready=false;a.diagnostics=[{code:"extension"}];r.ready=true;r.diagnostics=[{code:"name"}];
assert.equal(c.getResults([a,r,n],{...opts,filter:"ready"})[0].title,r.title);
assert.equal(c.getResults([a,r,n],{...opts,issue:"extension"})[0].title,a.title);
assert.equal(c.getResults([a,r,n],{...opts,sort:"category"}).length,3);
assert.equal(c.filePresentation({size:100,issue:"test",severity:"error",canonical:true},["a"],true).cls,"invalid");
assert.equal(c.filePresentation({size:100,issue:"test",severity:"warning",ignored:true,canonical:true},["a"],true).cls,"good");
console.log("PASS: UI search, filters, readiness, status, sorting and escaping.");

const grouped=c.groupFiles([{name:"Book - Writer.pdf",source:"a"},{name:"Book - Writer.docx",source:"b"},{name:"Other.epub",source:"c"}],"English","Literature");
assert.equal(grouped.length,2);assert.equal(grouped[0].title,"Book");assert.equal(grouped[0].author,"Writer");assert.equal(grouped[0].files.length,2);assert.equal(grouped[1].author,"");
assert.equal(c.groupFiles([{name:"Book.doc",source:"a"},{name:"Book.docx",source:"b"}],"English","Literature").length,2);
console.log("PASS: batch file grouping and author extraction.");

assert.equal(c.authorSimilar("Мухаммед Хусейн Табатабаи","Мохаммед Хусейн Табатабаи"),true);
assert.equal(c.authorSimilar("Мухаммед Хусейн Табатабаи","Али Хаменеи"),false);
assert.equal(c.authorSimilar("Faiq Vəlioğlu","Faiq Vəlioğlu"),true);
const authRows=c.authorRows([{author:"Мухаммед Хусейн",language:"Русский"},{author:"Мухаммед Хусейн",language:"Русский"},{author:"Мухаммед Хусейн",language:"English"}],"Русский");
assert.equal(authRows.length,1);assert.equal(authRows[0].count,2);
assert.equal(c.authorSuggestions("Совсем другой вариант","Русский",authRows,[{language:"Русский",alias:"Совсем другой вариант",canonical:"Мухаммед Хусейн"}])[0].name,"Мухаммед Хусейн");
console.log("PASS: author similarity, grouping, aliases and language isolation.");

const missingPDF={files:{pdf:null,docx:{size:123,actualFormat:"docx"}},alternatives:{pdf:[],docx:["book.docx"]}};
assert.equal(c.canMakePDF(missingPDF),true);
assert.equal(c.canMakePDF({...missingPDF,alternatives:{pdf:["empty.pdf"],docx:["book.docx"]}}),false);
assert.equal(c.canMakePDF({...missingPDF,alternatives:{pdf:[],docx:["a.doc","b.docx"]}}),false);
assert.equal(c.canMakePDF({...missingPDF,files:{pdf:null,docx:{size:123,actualFormat:"rtf"}}}),false);
assert.equal(c.canMakePDF({...missingPDF,files:{pdf:null,docx:{size:123,actualFormat:"doc"}}}),true);
console.log("PASS: PDF creation availability.");
