"""单文件学习游戏生成：5 种玩法 × 4 种皮肤，全部内联、0 外链、断网可玩、440px 可操作。"""
from __future__ import annotations

import html
import json

SKIN_VARS = {
    "starry": {"bg": "#0b1026", "bg2": "#1a2148", "panel": "#161d40", "text": "#eef0ff",
               "sub": "#9aa3d6", "accent": "#7c5cff", "accent2": "#38bdf8", "ok": "#34d399",
               "bad": "#fb7185", "line": "#2a3360"},
    "aurora": {"bg": "#041c1c", "bg2": "#0b3b36", "panel": "#0e2c29", "text": "#e8fff8",
               "sub": "#8fc9bd", "accent": "#2dd4bf", "accent2": "#a3e635", "ok": "#4ade80",
               "bad": "#f472b6", "line": "#1c4a44"},
    "sunset": {"bg": "#1f1020", "bg2": "#3b1d2e", "panel": "#2a1622", "text": "#fff3e8",
               "sub": "#e0b8a4", "accent": "#fb923c", "accent2": "#f43f5e", "ok": "#4ade80",
               "bad": "#ff6b81", "line": "#4b2638"},
    "candy": {"bg": "#fff5fb", "bg2": "#ffe3f1", "panel": "#ffffff", "text": "#3b1d3b",
              "sub": "#9a6b8f", "accent": "#ec4899", "accent2": "#a855f7", "ok": "#10b981",
              "bad": "#ef4444", "line": "#f3c6e3"},
}

COMMON_CSS = """
*{box-sizing:border-box;-webkit-tap-highlight-color:transparent}
html,body{margin:0;padding:0}
body{font-family:"Microsoft YaHei","PingFang SC",system-ui,sans-serif;background:
radial-gradient(1200px 600px at 20% 0%,var(--bg2),var(--bg) 60%);color:var(--text);
min-height:100vh;display:flex;justify-content:center;align-items:flex-start;padding:14px}
.wrap{width:100%;max-width:440px}
.head{display:flex;justify-content:space-between;align-items:center;margin-bottom:10px;gap:8px}
.title{font-size:15px;font-weight:700;line-height:1.3}
.badge{font-size:11px;color:var(--sub);border:1px solid var(--line);border-radius:999px;padding:3px 9px;white-space:nowrap}
.card{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px;box-shadow:0 12px 30px rgba(0,0,0,.18)}
.meta{display:flex;justify-content:space-between;font-size:12px;color:var(--sub);margin-bottom:8px;gap:8px}
.bar{height:6px;border-radius:99px;background:var(--line);overflow:hidden;margin-bottom:12px}
.bar>i{display:block;height:100%;width:0;background:linear-gradient(90deg,var(--accent),var(--accent2));transition:width .25s}
.q{font-size:16px;line-height:1.55;font-weight:600;margin:6px 0 12px}
.opts{display:grid;gap:9px}
.opt{display:flex;gap:8px;align-items:center;width:100%;text-align:left;background:var(--bg2);color:var(--text);
border:1px solid var(--line);border-radius:12px;padding:11px 12px;font-size:14px;line-height:1.45;cursor:pointer;transition:.15s}
.opt:active{transform:scale(.99)}
.opt .k{flex:0 0 22px;height:22px;border-radius:50%;display:grid;place-items:center;font-size:12px;font-weight:700;
background:var(--accent);color:#fff}
.opt.correct{border-color:var(--ok);background:rgba(52,211,153,.16)}
.opt.wrong{border-color:var(--bad);background:rgba(251,113,133,.16)}
.opt:disabled{cursor:default;opacity:.92}
.fb{font-size:13px;line-height:1.5;color:var(--sub);margin-top:10px;min-height:20px}
.fb.ok{color:var(--ok)} .fb.no{color:var(--bad)}
.btn{display:inline-block;border:0;border-radius:12px;padding:11px 16px;font-size:14px;font-weight:700;cursor:pointer;
background:linear-gradient(90deg,var(--accent),var(--accent2));color:#fff}
.btn.ghost{background:transparent;border:1px solid var(--line);color:var(--text)}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.center{text-align:center}
.big{font-size:34px;font-weight:800;margin:6px 0}
.small{font-size:12px;color:var(--sub)}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:8px}
.pill{cursor:pointer;border-radius:12px;padding:10px;font-size:13px;line-height:1.45;border:1px solid var(--line);
background:var(--bg2);color:var(--text);text-align:left;min-height:54px}
.pill.sel{border-color:var(--accent);box-shadow:0 0 0 2px rgba(124,92,255,.28)}
.pill.done{opacity:.45;pointer-events:none;border-color:var(--ok)}
.pill.bad{border-color:var(--bad);animation:shake .3s}
@keyframes shake{25%{transform:translateX(-4px)}75%{transform:translateX(4px)}}
.cards{display:grid;grid-template-columns:repeat(2,1fr);gap:9px}
.flip{perspective:700px;height:92px;cursor:pointer}
.flip .in{position:relative;width:100%;height:100%;transform-style:preserve-3d;transition:transform .4s}
.flip.open .in{transform:rotateY(180deg)}
.face{position:absolute;inset:0;backface-visibility:hidden;border-radius:12px;border:1px solid var(--line);
display:flex;align-items:center;justify-content:center;text-align:center;padding:8px;font-size:12.5px;line-height:1.35}
.face.front{background:linear-gradient(135deg,var(--accent),var(--accent2));color:#fff;font-size:18px;font-weight:800}
.face.back{background:var(--panel);color:var(--text);transform:rotateY(180deg)}
.flip.done .face.back{border-color:var(--ok);box-shadow:inset 0 0 0 2px rgba(52,211,153,.5)}
.flashcard{position:relative;min-height:170px;border-radius:16px;border:1px solid var(--line);background:var(--bg2);
display:flex;align-items:center;justify-content:center;text-align:center;padding:18px;cursor:pointer;font-size:15px;line-height:1.55}
.flashcard .side{display:none;width:100%}
.flashcard.show-front .front{display:block} .flashcard.show-back .back{display:block}
.flashcard .hint{position:absolute;bottom:8px;left:0;right:0;font-size:11px;color:var(--sub)}
.cube-stage{height:150px;display:grid;place-items:center;perspective:600px;margin-bottom:6px}
.cube{width:82px;height:82px;position:relative;transform-style:preserve-3d;animation:spin 9s linear infinite}
@keyframes spin{from{transform:rotateX(-18deg) rotateY(0)}to{transform:rotateX(-18deg) rotateY(360deg)}}
.cube span{position:absolute;inset:0;display:grid;place-items:center;font-size:13px;font-weight:800;color:#fff;
background:linear-gradient(135deg,rgba(124,92,255,.9),rgba(56,189,248,.85));border:1px solid rgba(255,255,255,.35);border-radius:8px}
.cube .f1{transform:translateZ(41px)} .cube .f2{transform:rotateY(90deg) translateZ(41px)}
.cube .f3{transform:rotateY(180deg) translateZ(41px)} .cube .f4{transform:rotateY(-90deg) translateZ(41px)}
.cube .f5{transform:rotateX(90deg) translateZ(41px)} .cube .f6{transform:rotateX(-90deg) translateZ(41px)}
"""


def _skin_css(skin: str) -> str:
    v = SKIN_VARS.get(skin, SKIN_VARS["starry"])
    return ":root{" + ";".join(f"--{k}:{val}" for k, val in v.items()) + "}"


def _esc(s):
    return html.escape(str(s), quote=True)


def build_game_html(game: dict, title: str = "启思学习游戏", skin: str = None) -> str:
    skin = skin or game.get("skin", "starry")
    gtype = game.get("game_type", "quiz_rush")
    payload = game.get("payload") or {}
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    data = data.replace("</", "<\\/")
    head = (f"<div class='head'><div class='title'>{_esc(title)}</div>"
            f"<span class='badge'>{_esc(game.get('skin', skin))} · {_esc(gtype)}</span></div>")
    if gtype == "quiz_rush":
        body = """
<div class="card">
  <div class="meta"><span id="prog">第 1 / 4 题</span><span>得分 <b id="score">0</b> · 连击 <b id="combo">0</b> · <span id="timer">15</span>s</span></div>
  <div class="bar"><i id="bar"></i></div>
  <div class="q" id="q"></div>
  <div class="opts" id="opts"></div>
  <div class="fb" id="fb"></div>
</div>
"""
        js = r"""
const DATA = __DATA__;
const $ = id => document.getElementById(id);
let idx=0, score=0, combo=0, maxCombo=0, lock=false, timeLeft=15, timerId=null;
function start(){
  idx=0;score=0;combo=0;maxCombo=0;lock=false;
  render();
}
function render(){
  clearInterval(timerId);
  if(idx>=DATA.items.length){ return finish(); }
  const it=DATA.items[idx];
  $('prog').textContent=`第 ${idx+1} / ${DATA.items.length} 题`;
  $('score').textContent=score; $('combo').textContent=combo;
  $('q').textContent=it.q; $('fb').textContent=''; $('fb').className='fb';
  $('bar').style.width=((idx)/DATA.items.length*100)+'%';
  const opts=$('opts'); opts.innerHTML='';
  it.options.forEach((o,i)=>{
    const b=document.createElement('button'); b.className='opt';
    b.innerHTML=`<span class="k">${'ABCD'[i]}</span><span>${o}</span>`;
    b.onclick=()=>choose(i,b); opts.appendChild(b);
  });
  lock=false; timeLeft=15; $('timer').textContent=timeLeft;
  timerId=setInterval(()=>{ timeLeft--; $('timer').textContent=timeLeft;
    if(timeLeft<=0){ clearInterval(timerId); if(!lock) timeout(); } },1000);
}
function lockAll(){ [...document.querySelectorAll('.opt')].forEach(b=>b.disabled=true); lock=true; }
function choose(i,btn){
  if(lock) return; clearInterval(timerId); lockAll();
  const it=DATA.items[idx];
  const all=[...document.querySelectorAll('.opt')];
  all[it.answer].classList.add('correct');
  if(i===it.answer){
    combo++; maxCombo=Math.max(maxCombo,combo); score+=10+Math.min(combo,6)*2;
    $('fb').className='fb ok'; $('fb').textContent='答对了！'+it.explain;
  }else{
    btn.classList.add('wrong'); combo=0;
    $('fb').className='fb no'; $('fb').textContent='答错了，正确答案是 '+'ABCD'[it.answer]+'。'+it.explain;
  }
  $('score').textContent=score; $('combo').textContent=combo;
  setTimeout(()=>{ idx++; render(); }, 2600);
}
function timeout(){
  lockAll(); const it=DATA.items[idx]; combo=0;
  [...document.querySelectorAll('.opt')][it.answer].classList.add('correct');
  $('fb').className='fb no'; $('fb').textContent='超时！正确答案是 '+'ABCD'[it.answer]+'。'+it.explain;
  setTimeout(()=>{ idx++; render(); }, 2600);
}
function finish(){
  $('q').textContent='本轮结束'; $('opts').innerHTML=''; $('fb').textContent=''; $('bar').style.width='100%';
  const total=DATA.items.length*10;
  $('q').innerHTML=`<div class="center"><div class="big">${score}<span style="font-size:14px"> 分</span></div><div class="small">满分 ${total} · 最高连击 ${maxCombo}</div></div>`;
  const b=document.createElement('button'); b.className='btn'; b.textContent='再来一局'; b.onclick=start;
  $('opts').appendChild(b);
}
start();
"""
    elif gtype == "cube3d":
        body = """
<div class="card">
  <div class="cube-stage"><div class="cube">
    <span class="f1">栈</span><span class="f2">队列</span><span class="f3">LIFO</span>
    <span class="f4">FIFO</span><span class="f5">?</span><span class="f6">3D</span>
  </div></div>
  <div class="meta"><span id="prog">第 1 / 4 题</span><span>得分 <b id="score">0</b></span></div>
  <div class="q" id="q"></div>
  <div class="opts" id="opts"></div>
  <div class="fb" id="fb"></div>
</div>
"""
        js = r"""
const DATA = __DATA__;
const $ = id => document.getElementById(id);
let idx=0, score=0, lock=false;
function render(){
  if(idx>=DATA.items.length) return finish();
  const it=DATA.items[idx];
  $('prog').textContent=`第 ${idx+1} / ${DATA.items.length} 题`;
  $('score').textContent=score; $('q').textContent=it.q; $('fb').textContent=''; $('fb').className='fb';
  const opts=$('opts'); opts.innerHTML='';
  it.options.forEach((o,i)=>{
    const b=document.createElement('button'); b.className='opt';
    b.innerHTML=`<span class="k">${'ABCD'[i]}</span><span>${o}</span>`;
    b.onclick=()=>choose(i,b); opts.appendChild(b);
  });
  lock=false;
}
function choose(i,btn){
  if(lock) return; lock=true;
  const it=DATA.items[idx]; const all=[...document.querySelectorAll('.opt')];
  all.forEach(b=>b.disabled=true); all[it.answer].classList.add('correct');
  if(i===it.answer){ score+=10; $('fb').className='fb ok'; $('fb').textContent='答对了！'+it.explain; }
  else { btn.classList.add('wrong'); $('fb').className='fb no'; $('fb').textContent='答错了，正确答案是 '+'ABCD'[it.answer]+'。'+it.explain; }
  $('score').textContent=score;
  setTimeout(()=>{ idx++; render(); }, 2400);
}
function finish(){
  $('q').innerHTML=`<div class="center"><div class="big">${score}<span style="font-size:14px"> 分</span></div><div class="small">3D 立体答题完成</div></div>`;
  $('opts').innerHTML=''; $('fb').textContent='';
  const b=document.createElement('button'); b.className='btn'; b.textContent='再来一局';
  b.onclick=()=>{ idx=0; score=0; render(); }; $('opts').appendChild(b);
}
render();
"""
    elif gtype == "match":
        body = """
<div class="card">
  <div class="meta"><span>把左侧术语与右侧释义配对</span><span>已配对 <b id="done">0</b>/<b id="total">4</b></span></div>
  <div class="grid2">
    <div id="left" style="display:grid;gap:8px"></div>
    <div id="right" style="display:grid;gap:8px"></div>
  </div>
  <div class="fb" id="fb">先点一个术语，再点它的释义</div>
</div>
"""
        js = r"""
const DATA = __DATA__;
const $ = id => document.getElementById(id);
const pairs = DATA.pairs.map((p,i)=>({...p,id:i}));
const shuffle = a => a.map(v=>[Math.random(),v]).sort((x,y)=>x[0]-y[0]).map(x=>x[1]);
let selTerm=null, selDef=null, done=0, lock=false;
function render(){
  const L=$('left'), R=$('right'); L.innerHTML=''; R.innerHTML='';
  shuffle(pairs).forEach(p=>{
    const b=document.createElement('button'); b.className='pill'; b.dataset.id=p.id; b.textContent=p.term;
    b.onclick=()=>pickTerm(b); L.appendChild(b);
  });
  shuffle(pairs).forEach(p=>{
    const b=document.createElement('button'); b.className='pill'; b.dataset.id=p.id; b.textContent=p.def;
    b.onclick=()=>pickDef(b); R.appendChild(b);
  });
  $('total').textContent=pairs.length;
}
function pickTerm(b){ if(lock||b.classList.contains('done')) return;
  if(selTerm) selTerm.classList.remove('sel');
  selTerm=b; b.classList.add('sel'); tryPair();
}
function pickDef(b){ if(lock||b.classList.contains('done')) return;
  if(selDef) selDef.classList.remove('sel');
  selDef=b; b.classList.add('sel'); tryPair();
}
function tryPair(){
  if(!selTerm||!selDef) return;
  const a=selTerm, b=selDef; selTerm=null; selDef=null;
  if(a.dataset.id===b.dataset.id){
    a.classList.remove('sel'); b.classList.remove('sel');
    a.classList.add('done'); b.classList.add('done'); done++;
    $('done').textContent=done; $('fb').className='fb ok'; $('fb').textContent='配对正确！';
    if(done===pairs.length){ $('fb').className='fb ok'; $('fb').textContent='全部配对完成，太棒了！'; }
  }else{
    lock=true; a.classList.add('bad'); b.classList.add('bad'); $('fb').className='fb no'; $('fb').textContent='不匹配，再想想';
    setTimeout(()=>{ a.classList.remove('bad','sel'); b.classList.remove('bad','sel'); lock=false; },520);
  }
}
render();
"""
    elif gtype == "memory":
        body = """
<div class="card">
  <div class="meta"><span>翻牌记忆：找出术语与释义的配对</span><span>步数 <b id="moves">0</b> · 已配对 <b id="done">0</b>/<b id="total">4</b></span></div>
  <div class="cards" id="cards"></div>
  <div class="fb" id="fb"></div>
</div>
"""
        js = r"""
const DATA = __DATA__;
const $ = id => document.getElementById(id);
const pairs = DATA.pairs.map((p,i)=>({...p,id:i}));
const shuffle = a => a.map(v=>[Math.random(),v]).sort((x,y)=>x[0]-y[0]).map(x=>x[1]);
let cards=[], first=null, second=null, lock=false, moves=0, done=0;
function init(){
  cards=[]; pairs.forEach(p=>{ cards.push({id:p.id,label:p.term}); cards.push({id:p.id,label:p.def}); });
  cards=shuffle(cards); moves=0; done=0; first=null; second=null; lock=false;
  $('moves').textContent=0; $('done').textContent=0; $('total').textContent=pairs.length; $('fb').textContent='';
  const box=$('cards'); box.innerHTML='';
  cards.forEach((c,i)=>{
    const d=document.createElement('div'); d.className='flip'; d.dataset.id=c.id; d.dataset.i=i;
    d.innerHTML=`<div class="in"><div class="face front">?</div><div class="face back">${c.label}</div></div>`;
    d.onclick=()=>flip(d); box.appendChild(d);
  });
}
function flip(el){
  if(lock||el.classList.contains('open')||el.classList.contains('done')) return;
  el.classList.add('open');
  if(!first){ first=el; return; }
  second=el; moves++; $('moves').textContent=moves; lock=true;
  if(first.dataset.id===second.dataset.id){
    first.classList.add('done'); second.classList.add('done'); done++;
    $('done').textContent=done; $('fb').className='fb ok';
    $('fb').textContent = done===pairs.length ? '全部配对完成！' : '配对正确！';
    first=null; second=null; lock=false;
  }else{
    $('fb').className='fb no'; $('fb').textContent='不匹配，翻回去再记一下';
    setTimeout(()=>{ first.classList.remove('open'); second.classList.remove('open'); first=null; second=null; lock=false; },800);
  }
}
init();
"""
    else:  # flash
        body = """
<div class="card">
  <div class="meta"><span>抽认卡：先回想，再翻面核对</span><span>已掌握 <b id="known">0</b>/<b id="total">4</b></span></div>
  <div class="bar"><i id="bar"></i></div>
  <div class="flashcard show-front" id="card">
    <div class="side front" id="front"></div>
    <div class="side back" id="back"></div>
    <div class="hint">点击卡片翻面</div>
  </div>
  <div class="row" style="margin-top:12px">
    <button class="btn" id="next">下一个</button>
    <button class="btn ghost" id="again">再练一次</button>
  </div>
  <div class="fb" id="fb"></div>
</div>
"""
        js = r"""
const DATA = __DATA__;
const $ = id => document.getElementById(id);
const pairs = DATA.pairs;
let idx=0, known=new Set();
function render(){
  if(idx>=pairs.length) idx=0;
  const p=pairs[idx];
  $('front').textContent=p.term; $('back').textContent=p.def;
  const card=$('card'); card.classList.remove('show-back'); card.classList.add('show-front');
  $('known').textContent=known.size; $('total').textContent=pairs.length;
  $('bar').style.width=(known.size/pairs.length*100)+'%';
  $('fb').textContent='';
}
$('card').onclick=()=>{
  const c=$('card');
  if(c.classList.contains('show-front')){ c.classList.remove('show-front'); c.classList.add('show-back'); }
  else { c.classList.remove('show-back'); c.classList.add('show-front'); }
};
$('next').onclick=()=>{ known.add(idx); $('fb').className='fb ok'; $('fb').textContent='标记为已掌握'; idx++; render(); };
$('again').onclick=()=>{ idx++; render(); };
render();
"""
    return ("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1,maximum-scale=1'>"
            f"<title>{_esc(title)}</title><style>{_skin_css(skin)}{COMMON_CSS}</style></head><body>"
            f"<div class='wrap'>{head}{body}<div class='small center' style='margin-top:10px'>"
            f"启思 · 单文件离线学习游戏</div></div>"
            "<script>" + js.replace("__DATA__", data) + "</script></body></html>")
