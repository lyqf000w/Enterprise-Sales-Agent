"use strict";
const $ = id => document.getElementById(id);
const cases = JSON.parse($("records").textContent);
const names = {enterprise:"企业版",h5:"H5 专版",lite:"只读版"};
const results = {
  privacy:"解释资料用途",ask_use:"询问用途",ask_qty:"补充数量",collect:"补充联系资料",confirm_company:"确认公司全称",
  created:"完成模拟登记",updated:"更新需求",unchanged:"跳过重复登记",partial:"保留失败项",
  connected:"完成人工交接",existing_group:"复用已有服务群",knowledge:"回答知识问题",scope:"说明服务范围",
  contact:"提供人工入口",restricted:"限制供应",decline:"暂停跟进",ack:"礼貌收尾",greet:"正常问候",
  group_failed:"建群未成功",support:"进入故障排查",read_only:"只读问答",which:"明确咨询对象",
  reset:"重置记忆",compare:"比较机型",clarify:"澄清多项需求",pending_change:"保留原始事件",
  no_pending:"没有待补发事件",waiting:"等待客户确认",paused:"暂停收集"
};
const esc = s => String(s??"").replace(/[&<>"']/g,x=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[x]));
let selected=cases[0], step=Math.min(4,selected.steps.length-1), filter="", live=false, session="", busy=false;
const metrics = (main,label) => '<div class="metric"><strong>'+main+'</strong>'+label+'</div>';
const badge = (label,fail=false) => '<span class="pill'+(fail?" bad":"")+'">'+esc(label)+'</span>';
const row = (name,value) => "<dt>"+esc(name)+"</dt><dd>"+esc(value||"—")+"</dd>";
function list() {
  let key=$("filter").value.trim().toLowerCase();
  let shown=cases.filter(c=>(!filter||c.channel===filter)&&[c.id,c.role,c.title,c.goal,...c.steps.map(x=>x.query)].join(" ").toLowerCase().includes(key));
  $("count").textContent=shown.length+" / "+cases.length;
  $("tabs").innerHTML=Object.entries({"":"全部",...names}).map(([k,v])=>'<button data-tab="'+k+'" class="'+(k===filter?"on":"")+'">'+v+'</button>').join("");
  $("list").innerHTML=shown.map(c=>'<button data-case="'+c.id+'" class="'+(selected===c?"on":"")+'"><b>'+esc(c.title)+'</b><div class="sub"><span class="meta">'+c.id+'</span> · '+names[c.channel]+'<span>'+c.steps.length+' 轮</span></div></button>').join("")||'<p style="padding:12px">没有匹配场景</p>';
}
function render(expand=false) {
  const c=selected;
  $("casehead").innerHTML='<div class="row"><h2><span class="meta">'+c.id+'</span>'+esc(c.title)+'</h2>'+
    (live?badge("本机模拟"):badge(c.passed?"✓ 通过":"未通过",!c.passed))+'</div><p>'+esc(c.goal)+'</p>';
  const start=expand?0:Math.max(0,step-1);
  const earlier=start?'<button id="earlier">↑ 查看前 '+start+' 轮</button>':"";
  $("history").innerHTML=earlier+c.steps.slice(start,step+1).map((s,i)=>
    '<div class="pair"><div class="step">TURN '+String(start+i+1).padStart(2,"0")+
    (s.failure?" · 模拟 "+esc(s.failure)+" 失败":"")+'</div><div class="bubble user">'+esc(s.query)+
    '</div><div class="botline"><div class="avatar">S</div><div class="bubble bot">'+esc(s.reply)+'</div></div></div>').join("")||
    '<div class="botline"><div class="avatar">S</div><div class="bubble bot">想了解哪款产品？可试试“青屿 X4 的机架尺寸？”</div></div>';
  if($("earlier"))$("earlier").onclick=()=>render(true);
  requestAnimationFrame(()=>{$("history").scrollTop=expand?0:$("history").scrollHeight});
  $("prev").disabled=step<=0;
  $("next").disabled=step>=c.steps.length-1;
  $("track").innerHTML=live?"":c.steps.map((s,i)=>'<button data-step="'+i+'" aria-label="查看第 '+(i+1)+' 轮" class="'+(i===step?"on":i<step?"done":"")+'">'+(i+1)+'</button>').join("");
  $("round").textContent=(step+1)+" / "+c.steps.length+" 轮";
  const s=c.steps[step];
  if(!s){$("inspect").innerHTML='<p>发送第一条消息后，这里会显示决策和模拟回执。</p>';return}
  let st=s.state,n=st.need||{},p=st.profile||{};
  let contact=[p.company||(p.candidate?p.candidate+"（待确认）":""),p.name,p.kind?({landline:"座机",mobile:"手机",international:"海外电话"})[p.kind]:"",p.emails?.length?p.emails.length+" 个邮箱":""].filter(Boolean).join(" · ");
  let html='<div class="decision"><p>当前动作</p><h3>'+esc(results[s.result]||s.result)+'</h3><code>'+esc(s.path+' → '+s.result)+'</code></div>'+
    '<div class="block"><h3>会话记忆</h3><dl>'+row("咨询对象",st.item||st.product)+row("行业 / 用途",[n.industry,n.use].filter(Boolean).join(" · "))+row("数量",n.qty?(n.qty+(n.qty==="待定"?"":st.unit)):"")+row("联系资料",contact)+row("知识出处",s.evidence||"本轮未引用")+'</dl></div>';
  html+='<div class="block"><h3>模拟事件</h3>';
  if(!s.events.length)html+='<div class="empty">本轮没有执行推送或建群。</div>';
  for(const ev of s.events){
    html+='<div class="event"><span>'+({crm:"CRM",wecom:"企微",group:"服务群"})[ev.target]+' · '+({create:"新增",update:"更新",handoff:"人工交接"})[ev.kind]+'</span>'+
        badge(ev.status==="ok"?"模拟成功":"未送达",ev.status!=="ok")+'</div>';
    if(ev.summary)html+='<div class="note">'+esc(ev.summary)+'</div>';
  }
  $("inspect").innerHTML=html+'</div><details><summary>查看本轮数据</summary><pre>'+esc(JSON.stringify(s,null,2))+'</pre></details>';
  document.querySelector(".inspector").scrollTop=0;
}
function selectCase(c){
  selected=c;step=0;list();render();
}
window.addEventListener("resize",()=>{$("history").scrollTop=$("history").scrollHeight});
$("filter").oninput=list;
$("tabs").onclick=e=>{if(e.target.dataset.tab!==undefined){filter=e.target.dataset.tab;list();}};
$("list").onclick=e=>{
  let b=e.target.closest("button"); if(!b)return;
  let pos=$("list").scrollLeft;selectCase(cases.find(c=>c.id===b.dataset.case));$("list").scrollLeft=pos;
};
$("prev").onclick=()=>{if(step>0){step--;render()}};
$("next").onclick=()=>{if(step<selected.steps.length-1){step++;render()}};
$("track").onclick=e=>{if(e.target.dataset.step!==undefined){step=+e.target.dataset.step;render()}};
function resetChat(){
  session="";selected={id:"LIVE",title:names[$("channel").value],goal:"只使用合成数据。故障选择仅影响下一轮。",steps:[]};step=-1;
  $("query").value="";$("failure").value="";render();
}
function mode(isLive){
  if(busy)return;
  live=isLive;
  for(let id of ["browse","player"])$(id).hidden=live;
  for(let id of ["setup","send"])$(id).hidden=!live;
  $("chat").classList.toggle("on",live);$("replay").classList.toggle("on",!live);
  $("mode").textContent=live?"PLAYGROUND":"REPLAY";
  $("headline").textContent=live?"试一段自己的对话":"一笔销售线索是怎样形成的？";
  $("byline").textContent=live?"切换渠道会开启新会话。输入内容仅供演示，请勿填写真实个人资料。":"选择场景，逐轮查看助手的回复、记住的信息和触发的动作。全部使用虚构资料。";
  $("stats").innerHTML=live?badge("本机服务 · 模拟投递"):
    metrics(cases.filter(c=>c.passed).length+'<em> / '+cases.length+'</em>',"通过场景")+
    metrics(cases.reduce((n,c)=>n+c.steps.length,0),"对话轮次")+metrics(3,"渠道版本");
  if(live)resetChat();
  else{selected=cases[0];step=Math.min(4,selected.steps.length-1);filter="";$("filter").value="";list();$("list").scrollTop=0;render()}
}
$("replay").onclick=()=>mode(false);
$("chat").onclick=async()=>{
  if(live||busy)return;
  if(location.hostname!=="127.0.0.1"||location.protocol!=="http:"){ $("help").showModal();return; }
  try{
    let status=await (await fetch("/api/health")).json();
    if(status.delivery!=="simulated")throw Error();
    mode(true);
    if(status.mode==="loopback")$("stats").innerHTML=badge("已启用本地检索适配器");
  }catch{$("help").showModal()}
};
$("reset").onclick=resetChat;
$("channel").onchange=resetChat;
$("samples").innerHTML=["青屿 X4 支持离线吗？","采购青屿 X4 两台","竹舟测试有限公司 林安 team@example.invalid","重试","数量改为四台","请转人工","云笺支持 API 吗？"].map(q=>'<button>'+esc(q)+'</button>').join("");
$("samples").onclick=e=>{if(e.target.matches("button")){$("query").value=e.target.textContent;$("query").focus()}};
$("send").onsubmit=async e=>{
  e.preventDefault();
  const query=$("query").value.trim(), failure=$("failure").value;
  if(!query||busy)return;
  busy=true;
  const buttons=document.querySelectorAll("#setup button,#setup select,#send button,#send input");
  buttons.forEach(b=>b.disabled=true);
  try{
    let response=await fetch("/api/chat",{method:"POST",headers:{"Content-Type":"application/json"},
       body:JSON.stringify({query,failure,session,channel:$("channel").value,request_id:"turn_"+(selected.steps.length+1)})});
    const data=await response.json();
    if(!response.ok)throw Error(data.error||"本地服务异常");
    session=data.session;delete data.session;
    selected.steps.push({query,failure,...data});step=selected.steps.length-1;
    $("query").value="";$("failure").value="";render();
  }catch(err){$("casehead").querySelector("p").textContent="本轮未完成。"+err.message}
  finally{buttons.forEach(b=>b.disabled=false);busy=false;$("query").focus()}
};
mode(false);
