"use strict";
// Two fixed support questions, one policy update and a finite decision log.
// There is deliberately no backend, model call, local storage or message delivery.
const $=id=>document.getElementById(id);
let en=false;
const t=(ru,eng)=>en?eng:ru;
let source, proposal, result, events, alternate, faqChecked;
function start(){
  source=1;proposal=0;result="open";events=["open"];alternate=false;faqChecked=false;
}
const rule=v=>t("Возврат за неиспользованную подписку запрашивается в течение ","A refund for an unused subscription can be requested within ")+
  '<mark>'+(v===1?'7':'3')+t(v===1?" календарных дней":" календарных дней"," calendar days")+'</mark>'+t(" с даты оплаты."," of payment.");
const control=(key,label,primary=false,active=null)=>'<button data-action="'+key+'" class="'+(primary?'primary':'')+'"'+(active===null?'':' aria-pressed="'+active+'"')+'>'+label+'</button>';
function log(key){if(events.length<7&&!events.includes(key)) events.push(key)}
function render(focus){
  const done=result==="saved", stale=result==="blocked";
  document.documentElement.lang=en?'en':'ru';
  $('lang').textContent=t("EN","RU");
  $('lang').setAttribute("aria-label",t("Switch to English","Переключить на русский"));
  $('reset').textContent=t("Сбросить","Reset");
  $('subtitle').textContent=t("Northline Cloud · Служба поддержки","Northline Cloud · Support desk");
  $('title').textContent=t("Пока ответ ждал согласования","While a reply awaits review");
  $('inbox').textContent=t("Два похожих вопроса","Two similar questions");
  $('questions').innerHTML=control("policy",t("Срок возврата","Request window"),false,!alternate)+control("bank",t("Срок зачисления","Bank timing"),false,alternate);
  $('query').textContent=alternate?t("Когда деньги придут на счёт после подтверждения возврата?","When will the money reach my account after the refund is approved?"):
    t("За сколько дней можно запросить возврат за неиспользованную подписку?","How long do I have to request a refund for an unused subscription?");
  $('draft').dataset.state=result;
  $('draft').innerHTML=(!alternate&&(proposal||done))?'<span class="tag">'+
    (done?t("Сохранено в тикете","Saved in ticket"):t("Черновик","Draft"))+' · #2 / v'+(done?2:proposal)+'</span><p>'+rule(done?2:proposal)+'</p>':"";
  let actions="",status="",mode="";
  if(alternate){
    if(!faqChecked){
      actions=control("check",t("Проверить основание","Check policy"),true);
      status=t("Срок подачи заявки и срок перевода денег могут отличаться.","The request deadline and payout time are different facts.");
    } else {
      mode="blocked";status=t("Нет подтверждения. Регламент задаёт срок подачи заявки, но не срок зачисления. Вопрос остаётся у оператора.","Not supported. The policy specifies a request deadline, not bank processing time. A human must check.");
      actions=control("return",t("Вернуться к заявке","Back to request"));
    }
  } else if(done){
    mode="saved";status=t("Согласован текст по v2. Тикет #2 обновлён один раз. Клиенту ничего не отправлено.","Reply reviewed against v2. Ticket #2 updated once. Nothing was sent to the customer.");
    actions=control("other",t("Проверить второй вопрос","Check the other question"));
  } else if(stale){
    mode="blocked";status=t("Согласование остановлено. Срок сократился с 7 до 3 дней. Старый текст не записан в тикет.","Approval blocked. The deadline changed from 7 to 3 days. The stale text was not saved.");
    actions=control("draft",t("Обновить черновик","Refresh draft"),true);
  } else if(!proposal){
    actions=control("draft",t("Подготовить черновик","Prepare draft"),true);
    status=t("Сначала подготовьте ответ по текущему документу. Затем измените срок и проверьте, что произойдёт при согласовании.","Start a draft, then change the policy to see what happens at approval.");
  } else if(source===1){
    actions=control("revise",t("Изменить срок на 3 дня","Change deadline to 3 days"),true);
    status=t("Пока оператор читает черновик, руководитель обновляет регламент. Разыграйте смену версии.","Simulate a policy revision while the ticket is still in review.");
  } else {
    actions=control("approve",t("Согласовать ответ","Approve reply"),true);
    status=proposal===1?t("Документ обновлён. Попробуйте согласовать исходный черновик.","Policy updated. Try approving the original draft."):
      t("Сверьте цитату и подтвердите новую версию. Решение принимает человек.","Compare the citation and confirm the revised wording. A human makes the decision.");
  }
  $('actions').innerHTML=actions;
  $('status').dataset.mode=mode;$('status').textContent=status;
  $('sourceTitle').textContent=t("Действующая инструкция","Current policy");
  $('document').textContent=t("Возврат подписки","Subscription refunds");
  $('version').textContent="v"+source;
  $('excerpt').innerHTML=rule(source);
  $('locator').textContent=source===1?t("§1 · База знаний / refund","§1 · Knowledge base / refund"):t("Условия возврата · refund-v2.md","Refund policy · refund-v2.md");
  $('historyTitle').textContent=t("История проверки","Review history");
  const logs={
    open:t("Открыт тикет #2","Ticket #2 opened"),draft1:t("Черновик по v1","Draft based on v1"),
    revised:t("Опубликовано правило v2 в примере","Demo policy revised to v2"),
    blocked:t("Отклонён устаревший ответ","Stale approval blocked"),draft2:t("Новый черновик по v2","Fresh draft based on v2"),
    saved:t("Решение оператора сохранено","Operator decision saved"),refused:t("Срок зачисления не подтверждён","Bank processing time unknown")
  };
  $('history').innerHTML=events.map((event,i)=>'<li><span>0'+(i+1)+'</span>'+logs[event]+'</li>').join('');
  $('safety').textContent=t("Два вымышленных вопроса в памяти вкладки. Это пример согласования, без запуска модели, сервера или отправки ответов.","Two fictional questions in tab memory. This simulates review, not a live model, backend or messaging service.");
  $('proofTitle').textContent=t("Что проверено в приложении","What the local app verified");
  $('proof').textContent=t("В локальном приложении поиск учитывает роль, а SQLite проверяет версию источника и тикета при записи. Из двух одновременных согласований сохранилось одно. Точность на реальных обращениях не измерялась.","In the local app, retrieval respects roles and SQLite checks document and ticket versions in the write transaction. Only one of two simultaneous approvals committed. Real customer accuracy was not measured.");
  if(focus) document.querySelector(focus)?.focus({preventScroll:true});
}
$('lang').onclick=()=>{en=!en;render()};
$('reset').onclick=()=>{start();render()};
document.addEventListener("click",e=>{
  const action=e.target.closest('button')?.dataset.action;
  if(!action) return;
  if(action==="bank"||action==="other")alternate=true;
  else if(action==="policy"||action==="return")alternate=false;
  else if(alternate&&action==="check"){faqChecked=true;log("refused")}
  else if(!alternate&&action==="draft"&&result!=="saved"&&!proposal){
    proposal=source;result="pending";log("draft"+source);
  } else if(!alternate&&action==="revise"&&proposal===1&&source===1){
    source=2;log("revised");
  } else if(!alternate&&action==="approve"&&source===2&&proposal){
    result=proposal===source?"saved":"blocked";log(result);proposal=0;
  }
  render("#actions button");
});
start();render();
