/* Test the real UI's pure filtering, progress and status logic without a browser. */
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict"),path=require("node:path");
let src=fs.readFileSync(fs.existsSync(path.resolve(__dirname,"../Source/index.html"))?path.resolve(__dirname,"../Source/index.html"):path.resolve(__dirname,"index.html"),"utf8").match(/<script>([\s\S]+)<\/script>/)[1];
const mark='$("choose-root").onclick=chooseRoot;';
assert(src.includes(mark));
src=src.replace(mark,'globalThis.logic={getResults,stateFilter,status,stats,size,esc};return;'+mark);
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
assert.equal(c.getResults([a,r,n],{...opts,sort:"priority"})[0].title,a.title);
assert.equal(c.getResults([a,r,n],{...opts,sort:"progress"})[0].title,r.title);
assert.equal(c.stats([a,r,n]).published,1);
assert.equal(c.esc('<script>'),"&lt;script&gt;");
console.log("PASS: UI search, filters, readiness, status, sorting and escaping.");
