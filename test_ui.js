/* Test the real UI's pure filtering, progress and status logic without a browser. */
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
let src=fs.readFileSync(fs.existsSync(path.resolve(__dirname,"../Source/index.html"))?path.resolve(__dirname,"../Source/index.html"):path.resolve(__dirname,"index.html"),"utf8").match(/<script>([\s\S]+)<\/script>/)[1];
const mark='$("choose-root").onclick=()=>data.root?chooseRoot():setupWizard();';
assert(src.includes(mark));
src=src.replace(mark,'globalThis.logic={megaPhase,literalInputEvent,getResults,stateFilter,status,stats,size,esc,pLabel,manualBadge,filePresentation,auxiliaryWordRows,diagnosticMatch,catLabel,ready,groupFiles,authorSimilar,authorRows,authorSuggestions,canMakePDF,canEmbed,canMakeMockup,canEditMockup,publicationMatch,publicationCategoryMatch,batchPublicationProgress,splitAuthors};return;'+mark);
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

const completedOld={...a,ready:true,readyAt:"2020-01-01T00:00:00+00:00",online:{status:"unknown"}};
const completedNew={...n,ready:true,readyAt:"2026-12-24T00:00:00+00:00",online:{status:"unknown"}};
const manual={...completedNew,manualPublicationAt:"2026-12-24T01:00:00+00:00"};
assert.equal(c.getResults([a,r,n],{...opts,query:"История"}).length,0);
assert.equal(c.getResults([a,r,n],{...opts,query:"English"}).length,0);
assert.equal(c.getResults([a,r,n],{...opts,query:"Автор"}).length,1);
assert.equal(c.getResults([completedOld,completedNew],{...opts,filter:"recent-ready",sort:"completed"})[0].title,completedNew.title);
assert.equal(c.getResults([completedOld,manual],{...opts,filter:"publication-queue"}).length,1);
assert.equal(c.getResults([completedOld,manual],{...opts,filter:"manual-published"}).length,1);
assert.equal(c.getResults([{...completedOld,online:{status:"published"}}],{...opts,filter:"publication-queue"}).length,0);
assert.equal(c.canEmbed({files:{epub:{size:5},jpg:{size:5}},alternatives:{epub:["book.epub"],jpg:["book.jpg"]},epubCheck:{cover:true}}),true);
console.log("PASS: title/author-only search, recent readiness, publication queue and cover replacement.");

const missingMockup={files:{jpg:{size:123},png:null},alternatives:{jpg:["book.jpg"],png:[]}};
assert.equal(c.canMakeMockup(missingMockup),true);
assert.equal(c.canMakeMockup({...missingMockup,alternatives:{jpg:["a.jpg","b.jpg"],png:[]}}),false);
assert.equal(c.canMakeMockup({...missingMockup,alternatives:{jpg:["a.jpg"],png:["empty.png"]}}),false);
assert.equal(c.canMakeMockup({...missingMockup,files:{jpg:{size:123,issue:"Invalid"},png:null}}),false);
console.log("PASS: safe mockup creation availability.");

const editMockup={files:{jpg:{size:123},png:{size:100}},alternatives:{jpg:["book.jpg"],png:["book.png"]}};
assert.equal(c.canEditMockup(editMockup),true);
assert.equal(c.canEditMockup(missingMockup),false);
assert.equal(c.canEditMockup({...editMockup,alternatives:{jpg:["a.jpg"],png:["a.png","b.png"]}}),false);
assert.equal(c.canEditMockup({...editMockup,files:{jpg:{size:0},png:{size:100}}}),false);
console.log("PASS: manual mockup editing only for an unambiguous JPG and PNG.");

const authors=[{id:"1",name:"Nümunə Müəllif"},{id:"2",name:"Other"}];
assert.equal(c.publicationMatch(authors,"Nümunə Müəllif"),"1");
assert.equal(c.publicationMatch(authors,"Unknown"),"");
assert.equal(c.publicationMatch([...authors,{id:"3",name:"Nümunə Müəllif"}],"Nümunə Müəllif"),"");
function publicationRow(){const stage={},files={};return {dataset:{},stage,files,querySelector(sel){return sel===".publication-stage"?stage:files}}}
const j0=publicationRow(),j1=publicationRow(),bar={},count={};
const nodes={"publish-job-0":j0,"publish-job-1":j1,"publish-queue":{querySelectorAll(){return [j0,j1]}},"publish-queue-progress":bar,"publish-queue-count":count};
ctx.document.getElementById=id=>nodes[id];
c.batchPublicationProgress({index:0,stage:"files",files:{png:"done",pdf:"uploading",epub:"confirming",docx:"error"},completed:1,total:4});
assert.match(j0.files.innerHTML,/PNG · Готово/);
assert.match(j0.files.innerHTML,/DOCX · Ошибка/);
assert.equal(bar.value,0);
c.batchPublicationProgress({index:0,stage:"published"});
assert.equal(bar.value,1);
c.batchPublicationProgress({index:1,stage:"failed"});
assert.equal(j1.dataset.finished,"failed");
assert.equal(bar.value,2);
assert.equal(count.textContent,"2 / 2");
console.log("PASS: author selection avoids ambiguous names; separate book and file progress.");

const joint={...a,author:"A & B & C"};
assert.equal(c.getResults([joint],{...opts,author:"B"}).length,1);
assert.equal(c.getResults([joint],{...opts,author:"D"}).length,0);
assert.deepEqual(Array.from(c.splitAuthors("A and B & C")),["A","B","C"]);
assert.equal(c.authorRows([joint],joint.language).length,3);
assert.equal(c.stateFilter({...joint,online:{status:"published",differences:[{field:"author"}]}},"review"),true);
console.log("PASS: co-author filters and website differences.");

const ca=[{id:"ethics",name:"Этика/Нравственность"},{id:"history",name:"История"}];
assert.equal(c.publicationCategoryMatch(ca,"Этика : Нравственность"),"ethics");
assert.equal(c.publicationCategoryMatch([...ca,{id:"other",name:"Этика:Нравственность"}],"Этика : Нравственность"),"");
assert.equal(c.publicationCategoryMatch(ca,"Этика-Философия"),"");
assert.equal(c.getResults([a,r,n],{...opts,filter:"all",extra:"ready"}).length,2);
assert.equal(c.getResults([a,r,n],{...opts,sort:"title-desc"})[0].title,c.getResults([a,r,n],{...opts,sort:"title"})[2].title);
assert.equal(c.getResults([{...a,created:100},{...n,created:200}],{...opts,sort:"created"})[0].title,n.title);
assert.equal(c.getResults([{...n,ready:true},{...r,ready:false}],{...opts,filter:"ready-not-found"}).length,1);
console.log("PASS: scoped state filters, bidirectional sorting and unique category separator matching.");

const discrepancy={...n,online:{status:"published",differences:[{field:"category"}]}};
assert.equal((c.pLabel(discrepancy).match(/class="website-only pill/g)||[]).length,1);
assert.match(c.pLabel(discrepancy),/Опубликовано · сверить/);
assert.equal(c.manualBadge({...discrepancy,manualPublicationAt:"2026-12-26"}),"");
assert.match(c.manualBadge({...manual,online:{status:"not-found"}}),/Опубликовано вручную/);
console.log("PASS: clear nonduplicating publication badges.");

const partialPdf={size:100,canonical:true,pdfTextCheck:{status:"readable",pages:100,textPages:5}};
assert.equal(c.filePresentation(partialPdf,["book.pdf"],true).cls,"good");
assert.equal(c.filePresentation({...partialPdf,pdfTextCheck:{status:"no_text",pages:100,textPages:0}},["book.pdf"],true).cls,"bad");
assert.match(c.filePresentation(partialPdf,["book.pdf"],true).label,/5\/100/);
assert.equal(c.filePresentation({...partialPdf,pdfTextCheck:{status:"readable",pages:100,textPages:100}},["book.pdf"],true).cls,"good");
assert.equal(c.diagnosticMatch({diagnostics:[{code:"pdf_text"}]},"pdf_text"),true);
console.log("PASS: PDF text extraction warnings and page counts.");

const literalSearchSource=fs.readFileSync(path.resolve(__dirname,"../Source/index.html"),"utf8").match(/<input\b[^>]*\bid="search"[^>]*>/)[0];
for(const attr of ['autocorrect="off"','spellcheck="false"','autocomplete="off"','autocapitalize="none"','data-literal-input'])assert.ok(literalSearchSource.includes(attr));
const literalField={tagName:"INPUT",value:"dost",hasAttribute:name=>name==="data-literal-input"};
let canceled=false,stopped=false;
const send=(type,inputType,extra={})=>c.literalInputEvent({type,target:literalField,inputType,cancelable:true,isComposing:false,preventDefault(){canceled=true},stopImmediatePropagation(){stopped=true},...extra});
send("focusin");send("beforeinput","insertReplacementText");assert.equal(canceled,true);
send("beforeinput","insertReplacementText",{cancelable:false});literalField.value="Dostoyevsky";send("input","insertReplacementText");
assert.equal(literalField.value,"dost");assert.equal(stopped,true);
literalField.value="Dost Diyarı";send("input","insertText");assert.equal(literalField.value,"Dost Diyarı");
literalField.value="Müəllif";send("input","insertFromPaste");assert.equal(literalField.value,"Müəllif");
send("compositionstart");literalField.value="Əli";send("input","insertReplacementText",{isComposing:true});send("compositionend");assert.equal(literalField.value,"Əli");
const matches=[b("Dost Diyarı","","Azərbaycan","Ailə",6,"published",""),b("Dost Diyarının Yolçuları","","Azərbaycan","Ailə",6,"published","")];
assert.equal(c.getResults(matches,{...opts,query:"dost"}).length,2);
console.log("PASS: catalog search and metadata fields preserve literal text, paste and input composition.");

assert.equal(c.megaPhase({enabled:true,lastSync:"2027-01-01",pending:0,errors:[]},false,"copy"),"Копирование завершено");
assert.equal(c.megaPhase({enabled:true,lastSync:"2027-01-01",pending:0,errors:[{}]},false,"copy"),"Завершено с ошибками");
assert.equal(c.megaPhase({enabled:true,runError:"offline",pending:1},false,"copy"),"Копирование прервано");
assert.equal(c.megaPhase({enabled:false},false,"copy"),"На паузе");
assert.equal(c.megaPhase({enabled:true},true,"retry"),"Исправление ошибок…");
console.log("PASS: MEGA completion, paused, interrupted and repair states.");

assert.equal(c.auxiliaryWordRows({}),"");
assert(c.auxiliaryWordRows({additionalWordFiles:[{name:"<OCR>.docx",size:100}]}).includes("&lt;OCR&gt;.docx"));
console.log("PASS: additional Word files are displayed separately with escaped names.");
