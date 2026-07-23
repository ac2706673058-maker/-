// ============================================================
//  AI 聊天壳 · Cloudflare Worker 单文件版
//  - GET  /          → 手机聊天网页
//  - POST /api/chat  → 服务器端转发到 cavoti（密钥藏在这里，网页看不到）
//  部署：Cloudflare Dashboard → Workers & Pages → Create Worker
//        → 把本文件全部内容粘进编辑器 → Deploy
//  可选更安全：把下面的 KEY 删掉留空，改到 Settings → Variables 里
//        新建一个 Secret，名字填 CAVOTI_KEY，值填你的密钥。
// ============================================================

const UPSTREAM = "https://cavoti.com/v1/chat/completions";
const DEFAULT_KEY = "PUT_YOUR_KEY_HERE";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // ---- API 转发 ----
    if (url.pathname === "/api/chat") {
      if (request.method === "OPTIONS") {
        return new Response(null, { headers: cors() });
      }
      if (request.method !== "POST") {
        return new Response("Method Not Allowed", { status: 405, headers: cors() });
      }
      const key = (env && env.CAVOTI_KEY) ? env.CAVOTI_KEY : DEFAULT_KEY;
      const body = await request.text();
      let upstream;
      try {
        upstream = await fetch(UPSTREAM, {
          method: "POST",
          headers: {
            "Authorization": "Bearer " + key,
            "Content-Type": "application/json",
          },
          body,
        });
      } catch (e) {
        return new Response(JSON.stringify({ error: "连接上游失败: " + e }), {
          status: 502, headers: Object.assign({ "Content-Type": "application/json" }, cors()),
        });
      }
      const h = Object.assign({}, cors());
      h["Content-Type"] = upstream.headers.get("content-type") || "application/json";
      return new Response(upstream.body, { status: upstream.status, headers: h });
    }

    // ---- 网页 ----
    return new Response(PAGE, {
      headers: { "Content-Type": "text/html; charset=utf-8" },
    });
  },
};

function cors() {
  return {
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Methods": "POST, OPTIONS",
    "Access-Control-Allow-Headers": "Content-Type",
  };
}

const PAGE = `<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, viewport-fit=cover">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-status-bar-style" content="black-translucent">
<meta name="apple-mobile-web-app-title" content="AI 聊天">
<meta name="theme-color" content="#0b0b0f">
<title>AI 聊天</title>
<style>
  :root{
    --bg:#0b0b0f; --panel:#16161d; --panel2:#1e1e27; --line:#2a2a36;
    --text:#f2f2f5; --dim:#9a9aa8; --me:#0a84ff; --ai:#26262f; --accent:#0a84ff;
  }
  *{box-sizing:border-box; -webkit-tap-highlight-color:transparent;}
  html,body{height:100%;}
  body{
    margin:0; background:var(--bg); color:var(--text);
    font:16px/1.5 -apple-system,BlinkMacSystemFont,"SF Pro","PingFang SC","Microsoft YaHei",sans-serif;
    display:flex; flex-direction:column; height:100dvh; overflow:hidden;
  }
  header{
    display:flex; align-items:center; gap:10px; padding:calc(env(safe-area-inset-top) + 10px) 14px 10px;
    background:rgba(11,11,15,.85); backdrop-filter:blur(12px);
    border-bottom:1px solid var(--line); position:relative; z-index:5;
  }
  header .title{font-weight:600; font-size:16px;}
  header select{
    flex:1; min-width:0; background:var(--panel2); color:var(--text); border:1px solid var(--line);
    border-radius:10px; padding:8px 10px; font-size:14px; appearance:none;
  }
  .iconbtn{
    background:var(--panel2); border:1px solid var(--line); color:var(--text);
    width:38px; height:38px; border-radius:10px; font-size:17px; display:flex; align-items:center; justify-content:center;
  }
  main{flex:1; overflow-y:auto; padding:16px 12px 8px; -webkit-overflow-scrolling:touch;}
  .msg{display:flex; margin:10px 0; gap:8px;}
  .msg.me{justify-content:flex-end;}
  .bubble{
    max-width:82%; padding:10px 14px; border-radius:18px; word-wrap:break-word; overflow-wrap:anywhere;
    white-space:normal;
  }
  .me .bubble{background:var(--me); color:#fff; border-bottom-right-radius:5px;}
  .ai .bubble{background:var(--ai); color:var(--text); border-bottom-left-radius:5px;}
  .bubble pre{
    background:#0d0d12; border:1px solid var(--line); border-radius:10px; padding:10px;
    overflow-x:auto; margin:8px 0; font-size:13px;
  }
  .bubble code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:.92em;}
  .bubble :not(pre) > code{background:#0d0d12; padding:1px 5px; border-radius:5px;}
  .reason{
    font-size:13px; color:var(--dim); border-left:2px solid var(--line); padding:4px 0 4px 10px; margin:0 0 8px;
    white-space:pre-wrap;
  }
  .reason .lbl{font-size:11px; opacity:.7; display:block; margin-bottom:2px;}
  .empty{color:var(--dim); text-align:center; margin-top:22vh; font-size:15px; line-height:2;}
  footer{
    padding:8px 10px calc(env(safe-area-inset-bottom) + 8px);
    border-top:1px solid var(--line); background:rgba(11,11,15,.9); backdrop-filter:blur(12px);
  }
  .inputrow{display:flex; align-items:flex-end; gap:8px;}
  textarea{
    flex:1; resize:none; background:var(--panel2); color:var(--text); border:1px solid var(--line);
    border-radius:20px; padding:10px 14px; font-size:16px; max-height:130px; line-height:1.4; font-family:inherit;
  }
  .send{
    width:40px; height:40px; flex:none; border:none; border-radius:50%; background:var(--accent); color:#fff;
    font-size:18px; display:flex; align-items:center; justify-content:center;
  }
  .send:disabled{opacity:.4;}
  .sheet{
    position:fixed; inset:0; background:rgba(0,0,0,.5); display:none; z-index:20;
    align-items:flex-end; justify-content:center;
  }
  .sheet.on{display:flex;}
  .sheetbox{
    width:100%; max-width:520px; background:var(--panel); border-radius:18px 18px 0 0;
    padding:18px 18px calc(env(safe-area-inset-bottom) + 18px); border:1px solid var(--line);
  }
  .sheetbox h3{margin:0 0 12px; font-size:16px;}
  .sheetbox label{display:block; font-size:13px; color:var(--dim); margin:12px 0 6px;}
  .sheetbox textarea, .sheetbox input{
    width:100%; background:var(--panel2); color:var(--text); border:1px solid var(--line);
    border-radius:10px; padding:10px; font-size:14px; font-family:inherit;
  }
  .sheetbtns{display:flex; gap:10px; margin-top:16px;}
  .sheetbtns button{flex:1; padding:11px; border-radius:10px; border:1px solid var(--line); background:var(--panel2); color:var(--text); font-size:15px;}
  .sheetbtns .danger{color:#ff6b6b;}
  .typing::after{content:"▍"; animation:blink 1s steps(2) infinite;}
  @keyframes blink{50%{opacity:0;}}
</style>
</head>
<body>
  <header>
    <span class="title">AI</span>
    <select id="model"></select>
    <button class="iconbtn" id="newBtn" title="新对话">＋</button>
    <button class="iconbtn" id="setBtn" title="设置">⚙</button>
  </header>

  <main id="log">
    <div class="empty" id="empty">开始聊天吧 👋<br><span style="font-size:13px;opacity:.7">顶部可切换模型 · ＋ 开新对话</span></div>
  </main>

  <footer>
    <div class="inputrow">
      <textarea id="input" rows="1" placeholder="发消息…"></textarea>
      <button class="send" id="sendBtn">↑</button>
    </div>
  </footer>

  <div class="sheet" id="sheet">
    <div class="sheetbox">
      <h3>设置</h3>
      <label>系统提示词（可选，决定 AI 的角色/风格）</label>
      <textarea id="sys" rows="3" placeholder="例如：你是一个说话简洁的中文助手"></textarea>
      <label>温度 <span id="tempVal"></span>（越高越随性，0–2）</label>
      <input id="temp" type="range" min="0" max="2" step="0.1">
      <div class="sheetbtns">
        <button class="danger" id="clearBtn">清空对话</button>
        <button id="closeBtn">完成</button>
      </div>
    </div>
  </div>

<script>
(function(){
  var MODELS = [
    ["常用", ["gpt-5.6","claude-sonnet-5","deepseek-v4-pro","gpt-5.6-mini"]],
    ["GPT",   ["gpt-5.6","gpt-5.6-luna","gpt-5.6-sol","gpt-5.6-terra","gpt-5.5","gpt-5.4","gpt-5.4-mini"]],
    ["Claude",["claude-sonnet-5","claude-opus-4-8","claude-opus-4-7","claude-opus-4-6","claude-sonnet-4-6","claude-haiku-4-5"]],
    ["DeepSeek",["deepseek-v4-pro","deepseek-v4-flash"]],
    ["其他",  ["glm-5.2","glm-5.1","kimi-k2.7-code","kimi-k2.6","qwen3.7-plus","qwen3.6-27b","minimax-m3","mimo-v2.5-pro"]]
  ];
  var BT = String.fromCharCode(96);

  var log=document.getElementById("log"), input=document.getElementById("input"),
      sendBtn=document.getElementById("sendBtn"), modelSel=document.getElementById("model"),
      emptyEl=document.getElementById("empty"), sheet=document.getElementById("sheet"),
      sysEl=document.getElementById("sys"), tempEl=document.getElementById("temp"), tempVal=document.getElementById("tempVal");

  // 填充模型下拉（去重）
  var seen={};
  for(var g=0;g<MODELS.length;g++){
    var og=document.createElement("optgroup"); og.label=MODELS[g][0];
    var list=MODELS[g][1];
    for(var i=0;i<list.length;i++){
      var o=document.createElement("option"); o.value=list[i]; o.textContent=list[i];
      og.appendChild(o);
    }
    modelSel.appendChild(og);
  }

  // 读存档
  var msgs = load("cavoti_msgs", []);
  var busy=false;
  modelSel.value = localStorage.getItem("cavoti_model") || "gpt-5.6";
  if(!modelSel.value) modelSel.value="gpt-5.6";
  sysEl.value = localStorage.getItem("cavoti_sys") || "";
  tempEl.value = localStorage.getItem("cavoti_temp") || "0.7";
  tempVal.textContent = tempEl.value;

  function load(k,d){ try{ return JSON.parse(localStorage.getItem(k)) || d; }catch(e){ return d; } }
  function save(){ localStorage.setItem("cavoti_msgs", JSON.stringify(msgs)); }

  modelSel.onchange=function(){ localStorage.setItem("cavoti_model", modelSel.value); };
  tempEl.oninput=function(){ tempVal.textContent=tempEl.value; localStorage.setItem("cavoti_temp",tempEl.value); };
  sysEl.oninput=function(){ localStorage.setItem("cavoti_sys", sysEl.value); };

  document.getElementById("setBtn").onclick=function(){ sheet.classList.add("on"); };
  document.getElementById("closeBtn").onclick=function(){ sheet.classList.remove("on"); };
  sheet.onclick=function(e){ if(e.target===sheet) sheet.classList.remove("on"); };
  document.getElementById("clearBtn").onclick=function(){ msgs=[]; save(); render(); sheet.classList.remove("on"); };
  document.getElementById("newBtn").onclick=function(){ msgs=[]; save(); render(); };

  // 自动增高
  input.addEventListener("input", function(){
    input.style.height="auto"; input.style.height=Math.min(input.scrollHeight,130)+"px";
  });
  input.addEventListener("keydown", function(e){
    if((e.metaKey||e.ctrlKey) && e.key==="Enter"){ e.preventDefault(); send(); }
  });
  sendBtn.onclick=send;

  function esc(s){ return s.replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;"); }
  function md(text){
    var parts=text.split(BT+BT+BT), out="";
    for(var i=0;i<parts.length;i++){
      if(i%2===1){
        var seg=parts[i], nl=seg.indexOf("\\n");
        var code = nl>=0 ? seg.slice(nl+1) : seg;
        out += "<pre><code>"+esc(code)+"</code></pre>";
      } else {
        var t=esc(parts[i]);
        t=t.replace(new RegExp(BT+"([^"+BT+"]+)"+BT,"g"), "<code>$1</code>");
        t=t.replace(/\\*\\*([^*]+)\\*\\*/g, "<strong>$1</strong>");
        t=t.replace(/\\n/g, "<br>");
        out+=t;
      }
    }
    return out;
  }

  function render(){
    log.innerHTML="";
    if(msgs.length===0){ log.appendChild(emptyEl); return; }
    for(var i=0;i<msgs.length;i++) addBubble(msgs[i].role, msgs[i].content, msgs[i].reasoning);
    scroll();
  }
  function addBubble(role, content, reasoning){
    var wrap=document.createElement("div"); wrap.className="msg "+(role==="user"?"me":"ai");
    var b=document.createElement("div"); b.className="bubble";
    if(reasoning){
      var r=document.createElement("div"); r.className="reason";
      r.innerHTML="<span class='lbl'>思考</span>"+esc(reasoning);
      b.appendChild(r);
    }
    var c=document.createElement("div"); c.className="content";
    c.innerHTML = role==="user" ? esc(content).replace(/\\n/g,"<br>") : md(content||"");
    b.appendChild(c); wrap.appendChild(b); log.appendChild(wrap);
    return {content:c, reason:reasoning?b.querySelector(".reason"):null, bubble:b, wrap:wrap};
  }
  function scroll(){ log.scrollTop=log.scrollHeight; }

  async function send(){
    if(busy) return;
    var text=input.value.trim(); if(!text) return;
    input.value=""; input.style.height="auto";
    if(emptyEl.parentNode) emptyEl.remove();

    msgs.push({role:"user", content:text}); save();
    addBubble("user", text); scroll();

    // 构造请求消息
    var payload=[];
    if(sysEl.value.trim()) payload.push({role:"system", content:sysEl.value.trim()});
    for(var i=0;i<msgs.length;i++) payload.push({role:msgs[i].role, content:msgs[i].content});

    busy=true; sendBtn.disabled=true;
    var ui=addBubble("assistant",""); ui.content.classList.add("typing"); scroll();
    var content="", reasoning="";

    try{
      var res=await fetch("/api/chat",{
        method:"POST", headers:{"Content-Type":"application/json"},
        body:JSON.stringify({ model:modelSel.value, messages:payload, stream:true, temperature:parseFloat(tempEl.value) })
      });
      if(!res.ok){
        var errtxt=await res.text();
        ui.content.classList.remove("typing");
        ui.content.innerHTML="<span style='color:#ff6b6b'>出错 "+res.status+"："+esc(errtxt.slice(0,300))+"</span>";
        busy=false; sendBtn.disabled=false; return;
      }
      var reader=res.body.getReader(), dec=new TextDecoder(), buf="";
      while(true){
        var r=await reader.read(); if(r.done) break;
        buf+=dec.decode(r.value,{stream:true});
        var lines=buf.split("\\n"); buf=lines.pop();
        for(var j=0;j<lines.length;j++){
          var line=lines[j].trim();
          if(!line || line.indexOf("data:")!==0) continue;
          var data=line.slice(5).trim();
          if(data==="[DONE]") continue;
          try{
            var obj=JSON.parse(data);
            var d=obj.choices && obj.choices[0] && obj.choices[0].delta;
            if(!d) continue;
            if(d.reasoning_content){
              reasoning+=d.reasoning_content;
              if(!ui.reason){
                var rr=document.createElement("div"); rr.className="reason";
                rr.innerHTML="<span class='lbl'>思考</span>";
                ui.bubble.insertBefore(rr, ui.content); ui.reason=rr;
              }
              ui.reason.innerHTML="<span class='lbl'>思考</span>"+esc(reasoning);
            }
            if(d.content){
              content+=d.content;
              ui.content.innerHTML=md(content);
            }
            scroll();
          }catch(e){}
        }
      }
      ui.content.classList.remove("typing");
      if(!content && !reasoning){ ui.content.innerHTML="<span style='color:var(--dim)'>（无内容返回）</span>"; }
      msgs.push({role:"assistant", content:content, reasoning:reasoning}); save();
    }catch(e){
      ui.content.classList.remove("typing");
      ui.content.innerHTML="<span style='color:#ff6b6b'>网络错误："+esc(String(e))+"</span>";
    }
    busy=false; sendBtn.disabled=false;
  }

  render();
})();
</script>
</body>
</html>`;
