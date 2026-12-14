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
 $("loadTickets").hidden=$("qa").hidden=$("importTickets").hidden;
 $("eval").hidden=$("upload").hidden;
 $("audit").hidden=s.role!=="admin";
 $("evaluations").hidden=$("eval").hidden;
 document.querySelector("a[href='#evaluations']").hidden=$("eval").hidden;
 $("support").hidden=$("loadTickets").hidden;
 document.querySelector("a[href='#support']").hidden=$("loadTickets").hidden;
 document.querySelector(".check").hidden=$("loadTickets").hidden;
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
 p.replaceChildren();
 if (a.citations.length) el("strong","Похожий фрагмент. Проверьте тариф, срок и условия, прежде чем использовать его в ответе.",p);
 el("p",a.answer,p);el("small",a.model_profile+" · "+a.elapsed_ms+" мс",p);
 if(a.draft){el("strong","Черновик модели, сверьте с цитатой",p);el("p",a.draft.draft,p);}
 a.citations.forEach(c=>btn(c.title+" · "+c.locator+" · v"+c.version,p,async()=>{const s=await req("/citations/"+c.id);output("citation",s.title+"\n"+s.body);}));
});
const pageSize=16;
async function loadTickets(offset=0){
 const p=$("tickets"), tickets=await req("/tickets?limit="+(pageSize+1)+"&offset="+offset);
 p.replaceChildren(); $("ticket").replaceChildren();
 if (offset>0) btn("Назад",p,()=>loadTickets(Math.max(0,offset-pageSize)));
 tickets.slice(0,pageSize).forEach(t=>{
  const button=btn("#"+t.id,p,()=>showTicket(t.id));
  button.title=t.subject;
 });
 if(tickets.length>pageSize)btn("Дальше",p,()=>loadTickets(offset+pageSize));
 if(!tickets.length)el("p","Обращений пока нет.",p);
}
onForm("importTickets",async f=>{
 const r=await req("/tickets/import","POST",f,true);
 await loadTickets(Math.floor(r.offset/pageSize)*pageSize);
 await showTicket(r.first_id);
 status("Импортировано тикетов: "+r.imported+". Открыт первый: #"+r.first_id);
 $("importTickets").reset();
});
$("loadTickets").onclick=async()=>{try{await loadTickets();}catch(e){status(e.message);}};
async function showTicket(id){
 const t=await req("/tickets/"+id), p=$("ticket");p.replaceChildren();
 $("qa").elements.namedItem("id").value=id;
 el("h3","#"+id+" · "+t.subject,p);el("p",t.body,p);el("p","Версия "+t.version+" · "+t.status,p);
 if(t.feedback)el("p","Согласованный ответ: "+t.feedback,p);
 btn("Подготовить черновик",p,async()=>{
 p.querySelector(".pending")?.remove();
 const d=await req("/tickets/"+id+"/draft","POST",{}),draft=el("div","",p);
 draft.className="pending";
 el("p","Категория: "+d.category+" / "+d.priority+" · Изменение на согласование · "+d.reason,draft);
 el("small","Сопоставьте вопрос с условиями документа. Цитата не гарантирует, что правило применимо.",draft);
 el("p","Было: "+(d.before||"нет"),draft);el("p","Будет: "+d.after,draft);
 const source=d.citations[0];
 if(source){
    const ref=el("details","",draft);
    el("summary","Основание: "+source.title+" · "+source.locator+" · v"+source.version,ref);
    el("p",source.body,ref);
 }else el("p","У ответа нет подтверждающего источника. Нужна проверка оператором.",draft);
 btn("Подтвердить",draft,async()=>{
  const x=await req("/actions/"+d.id+"/approve","POST",{approve:true});
  await showTicket(id);
  const label=x.status==="approved"?"Изменение сохранено.":x.status==="stale_source"?"Источник изменился или больше недоступен. Черновик не сохранён в тикете. Сверьте новый регламент.":"Черновик устарел или уже обработан.";
  status(label);
  const receipt=el("p",label,p);receipt.setAttribute("role","status");receipt.className=x.status==="approved"?"saved":"blocked";
 });

 btn("Отклонить",draft,async()=>{await req("/actions/"+d.id+"/approve","POST",{approve:false});draft.remove();status("Черновик отклонён.");});
 });
}
onForm("qa",async f=>{const r=await req("/quality","POST",{id:+f.get("id"),sample:f.get("sample")});output("quality",r);});
$("eval").onclick=async()=>{try{
 status("Выполняю замеры…");const r=await req("/evaluations/run","POST",{});
 const {cases,...summary}=r;
 const positives=cases.filter(x=>x.kind==="answer"&&x.split==="test");
 const matched=positives.filter(x=>x.slug===x.found[0]&&x.expected_text_found).length;
 const unknown=cases.filter(x=>x.kind==="refuse");
 const p=$("scores");p.replaceChildren();
 el("h3",matched+" из "+positives.length+" · верный первый источник и фрагмент",p);
 el("p",unknown.filter(x=>!x.grounded).length+" из "+unknown.length+" · отказы на посторонних вопросах. Это не проверка похожих условий.",p);
 el("p","Попаданий из закрытой коллекции в тесте ролей: "+r.closed_collection_hits,p);
 const extra=el("details","",p);el("summary","Метрики прогона",extra);el("pre",JSON.stringify(summary,null,2),extra);
 const a=el("a","Скачать JSON отчёт",$("scores"));a.href="/evaluations/"+r.id;a.download="knowledgeops-eval.json";status("Оценка завершена: "+cases.length+" сценариев.");
}catch(e){status(e.message);}};
$("audit").onclick=async()=>{try{output("scores",await req("/audit"));}catch(e){status(e.message);}};
init().catch(e=>status(e.message));
