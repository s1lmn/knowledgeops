"use strict";
const $=id=>document.getElementById(id);
const el=(tag,label,root)=>{const n=document.createElement(tag);n.textContent=label;root?.append(n);return n;};
const status=s=>$("status").textContent=s;
async function req(url,method="GET",body,form=false){
 const resp=await fetch(url,{method,headers:body&&!form?{"Content-Type":"application/json"}:{},body:body?(form?body:JSON.stringify(body)):undefined});
 const d=await resp.json();if(!resp.ok)throw Error(typeof d.detail==="string"?d.detail:JSON.stringify(d.detail));return d;
}
const btn=(label,root,f)=>{const b=el("button",label,root);b.type="button";b.onclick=async()=>{try{await f();}catch(e){status(e.message);}};return b;};
const onForm=(id,f)=>$(id).onsubmit=async e=>{e.preventDefault();try{await f(new FormData($(id)));}catch(e){status(e.message);}};
const output=(name,value)=>{const p=$(name);p.replaceChildren();el("pre",typeof value==="string"?value:JSON.stringify(value,null,2),p);};
let currentRole="guest";
async function init(){
 const s=await req("/session");currentRole=s.role;$("role").value=s.role;$("token").hidden=s.synthetic_demo;
 $("upload").hidden=!["lead","admin"].includes(s.role);$("importTickets").hidden=!["operator","lead","admin"].includes(s.role);status("Доступ: "+s.role+(s.synthetic_demo?" · учебная область":""));
 await refreshDocs();
}
async function refreshDocs(){
 const d=await req("/documents"),p=$("documents");p.replaceChildren();
 if(!d.length)el("p","Документов пока нет.",p);
 for(const x of d){const a=el("article",x.title+" · v"+x.active_version+" · "+["публичный","внутренний","закрытый"][x.access],p);
 btn("Версии",a,async()=>output("citation",await req("/documents/"+x.slug+"/versions")));
 if(["lead","admin"].includes(currentRole)){btn("Переиндексировать",a,async()=>{await req("/documents/"+x.slug+"/reindex","POST");status("Версия переиндексирована.");await refreshDocs();});btn("Архивировать",a,async()=>{if(confirm("Удалить из активной базы?")){await req("/documents/"+x.slug,"DELETE");status("Источник убран из поиска.");await refreshDocs();}});}
 }
}
onForm("upload",async f=>{const d=await req("/documents","POST",f,true);status("Проиндексирована версия "+d.version);await refreshDocs();});
onForm("chat",async f=>{
 const p=$("response");p.replaceChildren();$("citation").replaceChildren();el("p","Ищу в доступных источниках…",p);
 let a;
 try{a=await req("/chat","POST",{question:f.get("question"),ai_draft:f.has("ai_draft")});}
 catch(e){p.replaceChildren();throw e;}
 p.replaceChildren();el("p",a.answer,p);el("small",a.model_profile+" · "+a.elapsed_ms+" мс",p);
 if(a.draft){el("strong","Черновик модели, сверьте с цитатой",p);el("p",a.draft.draft,p);}
 a.citations.forEach(c=>btn(c.title+" · "+c.locator+" · v"+c.version,p,async()=>{const s=await req("/citations/"+c.id);output("citation",s.title+"\n"+s.body);}));
});
onForm("importTickets",async f=>{const r=await req("/tickets/import","POST",f,true);status("Импортировано тикетов: "+r.imported);await $("loadTickets").onclick();});
$("loadTickets").onclick=async()=>{try{
 const p=$("tickets"), tickets=await req("/tickets");p.replaceChildren();
 tickets.slice(0,16).forEach(t=>btn("#"+t.id,p,()=>showTicket(t.id)));
}catch(e){status(e.message);}};
async function showTicket(id){
 const t=await req("/tickets/"+id), p=$("ticket");p.replaceChildren();
 el("h3",t.subject,p);el("p",t.body,p);el("p","Версия "+t.version+" · "+t.status,p);
 if(t.feedback)el("p","Согласованный ответ: "+t.feedback,p);
 btn("Подготовить черновик",p,async()=>{
 const d=await req("/tickets/"+id+"/draft","POST",{}),draft=el("div","",p);
 el("p","Категория: "+d.category+" / "+d.priority+" · Изменение на согласование · "+d.reason,draft);
 el("p","Было: "+(d.before||"нет"),draft);el("p","Будет: "+d.after,draft);
 btn("Подтвердить",draft,async()=>{const x=await req("/actions/"+d.id+"/approve","POST",{approve:true});status(x.status==="approved"?"Изменение сохранено.":"Черновик устарел или уже обработан.");await showTicket(id);});
 btn("Отклонить",draft,async()=>{await req("/actions/"+d.id+"/approve","POST",{approve:false});draft.remove();status("Черновик отклонён.");});
 });
}
onForm("qa",async f=>{const r=await req("/quality","POST",{id:+f.get("id"),sample:f.get("sample")});output("quality",r);});
$("eval").onclick=async()=>{try{
 status("Выполняю замеры…");const r=await req("/evaluations/run","POST",{});
 const {cases,...summary}=r;output("scores",summary);
 const a=el("a","Скачать JSON отчёт",$("scores"));a.href="/evaluations/"+r.id;a.download="knowledgeops-eval.json";status("Оценка завершена: "+cases.length+" сценариев.");
}catch(e){status(e.message);}};
$("audit").onclick=async()=>{try{output("scores",await req("/audit"));}catch(e){status(e.message);}};
init().catch(e=>status(e.message));
