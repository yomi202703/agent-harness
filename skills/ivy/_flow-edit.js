/* _flow-edit.js — 任意の flow HTML(review 等の「読む文書」)に注入する編集層。
 * キャンバスではなく flow 用: 要素を選んでインライン文字編集・軽い restyle・範囲でなく
 * 要素アンカーの範囲コメント、undo、返す(編集層を剥がした素の HTML + コメント JSON)。
 * 注入するだけ(<script src="_flow-edit.js">)。既存ページの様式/strike 層とは名前空間(data-fe)で共存。
 * ES5・依存なし。返却物には data-fe を一切残さない。
 */
(function(){
  // 自分の script 要素も返却時に剥がす(中身に data-fe/fe-bar 文字列を含むため)
  if(document.currentScript) document.currentScript.setAttribute('data-fe','');
  // content root は自分のバー(body 直下)を含まない内側の容器を選ぶ(undo が bar を巻き込まないため)
  var root = document.querySelector('main') || document.querySelector('.wrap') || document.querySelector('.sheet') || document.body;
  var editing = true, mode = 'edit', sel = null, hov = null, comments = [], pins = [];
  var undoS = [], redoS = [], pending = null;

  // ---- 様式(data-fe・返却で剥がれる) ----
  var st = document.createElement('style'); st.setAttribute('data-fe','');
  st.textContent =
    'body{padding-top:52px !important}'+
    '#fe-bar{position:fixed;top:0;left:0;right:0;height:52px;z-index:99999;display:flex;align-items:center;gap:8px;padding:0 14px;'+
      'background:#1b2030;color:#e8ecf3;font:12px/1 -apple-system,"Hiragino Kaku Gothic ProN",Meiryo,sans-serif;border-bottom:1px solid #2c3446}'+
    '#fe-bar .ctx{color:#9aa5b8;min-width:64px}'+
    '#fe-bar .sp{flex:1}'+
    '#fe-bar button{color:#e8ecf3;background:#2c3446;border:1px solid #3a465c;border-radius:6px;padding:8px 10px;cursor:pointer;font:12px/1 inherit}'+
    '#fe-bar button:hover{background:#38445c} #fe-bar button.on{background:#3a6ea5;border-color:#3a6ea5} #fe-bar button.ret{background:#2e7d5b;border-color:#2e7d5b}'+
    '#fe-bar .seg{display:none;align-items:center;gap:6px} #fe-bar .seg.show{display:flex}'+
    '#fe-bar label{color:#9aa5b8} #fe-bar input[type=color]{width:30px;height:24px;padding:1px;border:1px solid #3a465c;background:#12161f;border-radius:5px;cursor:pointer}'+
    '#fe-bar .step{display:inline-flex;align-items:center;gap:2px} #fe-bar .step button{width:24px;height:24px;padding:0} #fe-bar .step .val{min-width:30px;text-align:center}'+
    '#fe-bar input[type=text]{flex:1;min-width:180px;background:#12161f;color:#e8ecf3;border:1px solid #3a465c;border-radius:5px;height:28px;padding:0 8px;font:13px/1 inherit;outline:none}'+
    '#fe-bar .mini{width:24px;height:24px;padding:0}'+
    '.fe-hov{outline:1.5px solid rgba(58,110,165,.5);outline-offset:1px}'+
    '.fe-sel{outline:2px solid #3a6ea5 !important;outline-offset:1px}'+
    '.fe-pin{position:fixed;z-index:99998;min-width:20px;height:20px;line-height:20px;text-align:center;background:#3a6ea5;color:#fff;'+
      'font:11px/20px -apple-system,sans-serif;border-radius:10px;padding:0 5px;cursor:default;box-shadow:0 2px 6px rgba(0,0,0,.3)}';
  document.head.appendChild(st);

  // ---- 上部バー ----
  var bar = document.createElement('div'); bar.id='fe-bar'; bar.setAttribute('data-fe','');
  function btn(txt,cls){ var b=document.createElement('button'); b.type='button'; b.textContent=txt; b.setAttribute('data-fe',''); if(cls)b.className=cls; return b; }
  function span(txt,cls){ var s=document.createElement('span'); if(txt)s.textContent=txt; if(cls)s.className=cls; s.setAttribute('data-fe',''); return s; }
  var ctx=span('無選択','ctx');
  var bUndo=btn('↶'), bRedo=btn('↷'), bComment=btn('コメント'), bReturn=btn('返す','ret');
  // restyle seg
  var seg=document.createElement('div'); seg.className='seg'; seg.setAttribute('data-fe','');
  var sizeVal=span('','val'), wVal=span('','val');
  var sizeM=btn('−'), sizeP=btn('+'), wM=btn('−'), wP=btn('+');
  var colIn=mkcolor(), bgIn=mkcolor(), bgX=btn('×','mini');
  function mkcolor(){ var i=document.createElement('input'); i.type='color'; i.setAttribute('data-fe',''); return i; }
  function stepBox(m,v,p){ var d=document.createElement('span'); d.className='step'; d.setAttribute('data-fe',''); d.appendChild(m); d.appendChild(v); d.appendChild(p); return d; }
  seg.appendChild(span('字','')); seg.appendChild(stepBox(sizeM,sizeVal,sizeP));
  seg.appendChild(span('太','')); seg.appendChild(stepBox(wM,wVal,wP));
  seg.appendChild(span('色','')); seg.appendChild(colIn);
  seg.appendChild(span('地','')); seg.appendChild(bgIn); seg.appendChild(bgX);
  // comment seg
  var cseg=document.createElement('div'); cseg.className='seg'; cseg.setAttribute('data-fe','');
  var cInput=document.createElement('input'); cInput.type='text'; cInput.placeholder='選んだ箇所への意図をコメント…'; cInput.disabled=true; cInput.setAttribute('data-fe','');
  var cOk=btn('確定','on'), cNo=btn('やめる');
  cseg.appendChild(cInput); cseg.appendChild(cOk); cseg.appendChild(cNo);

  bar.appendChild(span('flow 編集','')); bar.appendChild(bUndo); bar.appendChild(bRedo);
  bar.appendChild(ctx); bar.appendChild(seg); bar.appendChild(cseg);
  bar.appendChild(span('','sp')); bar.appendChild(bComment); bar.appendChild(bReturn);
  document.body.appendChild(bar);

  // ---- helpers ----
  function isChrome(el){ return !el || (el.closest && el.closest('#fe-bar')) || el.classList && el.classList.contains('fe-pin'); }
  function px(v){ return Math.round(parseFloat(v))||0; }
  function toHex(rgb){ if(!rgb)return '#000000'; var m=rgb.match(/\d+/g); if(!m)return '#000000'; return '#'+m.slice(0,3).map(function(n){return ('0'+(+n).toString(16)).slice(-2);}).join(''); }
  var TYPE=[11,12,12.5,13,14,15,17,20,22,24,28,32], WEIGHT=[300,400,500,600,700,800];
  function nearest(arr,v){ var b=0,d=1e9; for(var i=0;i<arr.length;i++){var e=Math.abs(arr[i]-v);if(e<d){d=e;b=i;}} return b; }
  function pathOf(el){ var segs=[]; while(el && el!==root){ var p=el.parentNode; if(!p)break; var idx=Array.prototype.indexOf.call(p.children,el); segs.unshift(idx); el=p; } return segs.join('.'); }
  function resolve(path){ var el=root, segs=path.split('.'); for(var i=0;i<segs.length;i++){ el=el.children[+segs[i]]; if(!el)return null; } return el; }

  // ---- 履歴 ----
  function snapshot(){ undoS.push(root.innerHTML); if(undoS.length>50)undoS.shift(); redoS=[]; }
  function restore(h){ root.innerHTML=h; deselect(); repositionPins(); }
  function undo(){ if(!undoS.length)return; redoS.push(root.innerHTML); restore(undoS.pop()); }
  function redo(){ if(!redoS.length)return; undoS.push(root.innerHTML); restore(redoS.pop()); }
  bUndo.onclick=undo; bRedo.onclick=redo;

  // ---- 選択 + restyle ----
  function refreshSeg(){ if(!sel)return; sizeVal.textContent=px(getComputedStyle(sel).fontSize);
    wVal.textContent=px(getComputedStyle(sel).fontWeight)||400;
    colIn.value=toHex(sel.style.color||getComputedStyle(sel).color);
    bgIn.value=sel.style.backgroundColor?toHex(sel.style.backgroundColor):'#ffffff'; }
  function select(el){ if(sel)sel.classList.remove('fe-sel'); sel=el; if(el){ el.classList.add('fe-sel');
    ctx.textContent='<'+el.tagName.toLowerCase()+'>'; seg.classList.add('show'); refreshSeg(); } }
  function deselect(){ if(sel)sel.classList.remove('fe-sel'); sel=null; seg.classList.remove('show'); if(mode==='edit')ctx.textContent='無選択'; }

  function stepSize(d){ if(!sel)return; snapshot(); var c=px(getComputedStyle(sel).fontSize); var v=TYPE[Math.max(0,Math.min(TYPE.length-1,nearest(TYPE,c)+d))]; sel.style.fontSize=v+'px'; sizeVal.textContent=v; }
  function stepW(d){ if(!sel)return; snapshot(); var c=px(getComputedStyle(sel).fontWeight)||400; var v=WEIGHT[Math.max(0,Math.min(WEIGHT.length-1,nearest(WEIGHT,c)+d))]; sel.style.fontWeight=v; wVal.textContent=v; }
  sizeM.onclick=function(){stepSize(-1);}; sizeP.onclick=function(){stepSize(1);};
  wM.onclick=function(){stepW(-1);}; wP.onclick=function(){stepW(1);};
  colIn.onchange=function(){ if(sel){snapshot(); sel.style.color=colIn.value;} };
  bgIn.onchange=function(){ if(sel){snapshot(); sel.style.backgroundColor=bgIn.value;} };
  bgX.onclick=function(){ if(sel){snapshot(); sel.style.backgroundColor='';} };

  // ---- hover / click / dblclick(capture でページ側 strike 層より先取り) ----
  document.addEventListener('mousemove',function(e){ if(!editing||mode!=='edit')return; var el=e.target;
    if(isChrome(el)){ if(hov){hov.classList.remove('fe-hov');hov=null;} return; }
    if(hov!==el){ if(hov)hov.classList.remove('fe-hov'); hov=el; hov.classList.add('fe-hov'); } },true);
  document.addEventListener('click',function(e){ if(!editing)return; var el=e.target; if(isChrome(el))return;
    if(mode==='comment'){ e.preventDefault(); e.stopPropagation(); armComment(el); return; }
    e.preventDefault(); e.stopPropagation(); if(hov){hov.classList.remove('fe-hov');hov=null;} select(el); },true);
  document.addEventListener('dblclick',function(e){ if(!editing||mode!=='edit')return; var el=e.target; if(isChrome(el))return;
    e.preventDefault(); e.stopPropagation(); snapshot(); el.setAttribute('contenteditable','true'); el.focus();
    function done(){ el.removeAttribute('contenteditable'); el.removeEventListener('blur',done); } el.addEventListener('blur',done); },true);

  // ---- コメント(要素アンカー・単一入力) ----
  function armComment(el){ pending=el; if(sel)sel.classList.remove('fe-sel'); sel=null; el.classList.add('fe-sel');
    ctx.textContent='コメント: <'+el.tagName.toLowerCase()+'>'; cInput.disabled=false; cInput.value=''; cInput.focus(); }
  function disarm(){ if(pending)pending.classList.remove('fe-sel'); pending=null; cInput.disabled=true; cInput.value=''; }
  cOk.onclick=function(){ if(!pending)return; var t=cInput.value.replace(/^\s+|\s+$/g,''); if(t){ var c={path:pathOf(pending),text:t}; comments.push(c); addPin(c,pending); } disarm(); };
  cNo.onclick=disarm;
  cInput.addEventListener('keydown',function(e){ if(e.key==='Enter'){e.preventDefault();cOk.onclick();} else if(e.key==='Escape'){e.preventDefault();disarm();} });

  function addPin(c,el){ var pin=document.createElement('div'); pin.className='fe-pin'; pin.setAttribute('data-fe',''); pin.title=c.text;
    pin.textContent=String(pins.length+1); document.body.appendChild(pin); var rec={el:pin,path:c.path}; pins.push(rec); positionPin(rec); }
  function positionPin(rec){ var t=resolve(rec.path); if(!t){rec.el.style.display='none';return;} var r=t.getBoundingClientRect();
    rec.el.style.display='block'; rec.el.style.left=(r.left-8)+'px'; rec.el.style.top=(r.top-8)+'px'; }
  function repositionPins(){ for(var i=0;i<pins.length;i++)positionPin(pins[i]); }
  window.addEventListener('scroll',repositionPins,true); window.addEventListener('resize',repositionPins);

  bComment.onclick=function(){ mode=(mode==='comment')?'edit':'comment'; bComment.classList.toggle('on',mode==='comment');
    if(mode==='comment'){ deselect(); cseg.classList.add('show'); ctx.textContent='コメント'; document.body.style.cursor='crosshair'; }
    else { disarm(); cseg.classList.remove('show'); ctx.textContent='無選択'; document.body.style.cursor=''; } };

  document.addEventListener('keydown',function(e){ var t=e.target, typing=t&&(t.tagName==='INPUT'||t.tagName==='TEXTAREA'||t.isContentEditable);
    if(typing){ if(e.key==='Escape')t.blur(); return; }
    if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='z'){ e.preventDefault(); if(e.shiftKey)redo(); else undo(); return; }
    if(e.key==='Escape'){ if(mode==='comment')bComment.onclick(); else deselect(); } });

  // ---- 返す(編集層を剥がし、コメントを JSON 同梱) ----
  bReturn.onclick=function(){
    deselect(); if(hov){hov.classList.remove('fe-hov');hov=null;}
    var clone=document.documentElement.cloneNode(true);
    Array.prototype.forEach.call(clone.querySelectorAll('[data-fe]'),function(n){n.remove();});
    Array.prototype.forEach.call(clone.querySelectorAll('.fe-hov,.fe-sel'),function(n){n.classList.remove('fe-hov','fe-sel');});
    Array.prototype.forEach.call(clone.querySelectorAll('[contenteditable]'),function(n){n.removeAttribute('contenteditable');});
    var b=clone.querySelector('body'); if(b){ b.style.paddingTop='';
      if(comments.length){ var s=document.createElement('script'); s.type='application/json'; s.id='ivy-comments'; s.textContent=JSON.stringify(comments); b.appendChild(s); } }
    var out='<!doctype html>\n<html'+(document.documentElement.getAttribute('lang')?' lang="'+document.documentElement.getAttribute('lang')+'"':'')+'>\n'+clone.innerHTML+'\n</html>\n';
    var a=document.createElement('a'); a.href=URL.createObjectURL(new Blob([out],{type:'text/html'})); a.download='review-編集済み.html'; a.click();
  };

  // 外部からの検証用フック
  window.__fe={ get sel(){return sel;}, comments:comments, select:select, deselect:deselect, undo:undo, snapshot:snapshot, root:root, pathOf:pathOf, resolve:resolve, setMode:function(m){ if((m==='comment')!==(mode==='comment'))bComment.onclick(); } };
})();
