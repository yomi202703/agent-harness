// _canvas-comment.js — コメントモード。
// 入力は上部常設バー(#propbar-comment)の単一フィールド(xlsx 式・ポップアップ廃止 → 増殖しない)。
// commenting=false の間は一切副作用を持たない。
(function(){
  if(!window.__ivy) return;
  var ivy = window.__ivy, canvas = ivy.canvas, stage = ivy.stage, comments = ivy.comments;
  var commenting = false, pending = null, rubber = null;
  var pins = []; // [{el, comment}]

  var seg = document.getElementById('propbar-comment');
  var ctx = document.getElementById('propbar-ctx');

  // 上部バーのコメント入力(1つだけ・常設)
  var input = document.createElement('input');
  input.type = 'text'; input.placeholder = 'この領域への意図をコメント(範囲を選ぶと有効)…'; input.disabled = true;
  var ok = document.createElement('button'); ok.type='button'; ok.textContent='確定'; ok.className='ok';
  var cancel = document.createElement('button'); cancel.type='button'; cancel.textContent='やめる'; cancel.className='cancel';
  seg.appendChild(document.createTextNode('')); // spacing noop
  seg.appendChild(input); seg.appendChild(ok); seg.appendChild(cancel);

  function positionPin(rec){ var cr=canvas.getBoundingClientRect();
    rec.el.style.left=(cr.left+rec.comment.x-10)+'px'; rec.el.style.top=(cr.top+rec.comment.y-10)+'px'; }
  function repositionPins(){ for(var i=0;i<pins.length;i++) positionPin(pins[i]); }
  function addPin(comment){ var pin=document.createElement('div'); pin.setAttribute('data-editor','');
    pin.title=comment.text; pin.style.cssText='position:fixed;width:20px;height:20px;border-radius:50%;background:#3a6ea5;color:#e8ecf3;font:11px/20px -apple-system,sans-serif;text-align:center;z-index:46;border:1px solid #3a465c;box-shadow:0 2px 6px rgba(0,0,0,.3);cursor:default';
    pin.textContent=String(pins.length+1); document.body.appendChild(pin);
    var rec={el:pin,comment:comment}; pins.push(rec); positionPin(rec); }

  function clearRubber(){ if(rubber&&rubber.parentNode) rubber.parentNode.removeChild(rubber); rubber=null; }
  function armInput(){ input.disabled=false; input.value=''; input.focus(); }
  function disarm(){ input.disabled=true; input.value=''; pending=null; clearRubber(); }

  ok.onclick = function(){
    if(!pending) return;
    var t = input.value.replace(/^\s+|\s+$/g,'');
    if(t){ var c={x:pending[0],y:pending[1],w:pending[2],h:pending[3],text:t}; comments.push(c); addPin(c); }
    disarm();
  };
  cancel.onclick = function(){ disarm(); };
  input.addEventListener('keydown', function(e){ if(e.key==='Enter'){ e.preventDefault(); ok.onclick(); } else if(e.key==='Escape'){ e.preventDefault(); disarm(); } });

  // 範囲ドラッグ(commenting 中のみ)。ポップアップは出さず、pending を上部バーに載せるだけ。
  function onPointerDown(e){
    if(!commenting) return;
    e.preventDefault(); e.stopPropagation();
    clearRubber();
    var cr=canvas.getBoundingClientRect(), sx=e.clientX-cr.left, sy=e.clientY-cr.top;
    rubber=document.createElement('div'); rubber.setAttribute('data-editor','');
    rubber.style.cssText='position:fixed;z-index:45;border:1px solid #3a6ea5;background:rgba(58,110,165,.15);pointer-events:none';
    document.body.appendChild(rubber);
    var box=[sx,sy,0,0];
    function place(){ rubber.style.left=(cr.left+box[0])+'px'; rubber.style.top=(cr.top+box[1])+'px'; rubber.style.width=box[2]+'px'; rubber.style.height=box[3]+'px'; }
    place();
    function move(ev){ var cx=ev.clientX-cr.left, cy=ev.clientY-cr.top; box=[Math.min(sx,cx),Math.min(sy,cy),Math.abs(cx-sx),Math.abs(cy-sy)]; place(); }
    function up(){ document.removeEventListener('pointermove',move,true); document.removeEventListener('pointerup',up,true);
      if(box[2]*box[3] < 120){ clearRubber(); return; }
      pending=[Math.round(box[0]),Math.round(box[1]),Math.round(box[2]),Math.round(box[3])]; armInput(); }
    document.addEventListener('pointermove',move,true); document.addEventListener('pointerup',up,true);
  }
  canvas.addEventListener('pointerdown', onPointerDown, true);
  stage.addEventListener('scroll', repositionPins);
  window.addEventListener('resize', repositionPins);

  window.__ivyComment = function(){
    commenting = !commenting;
    var btn=document.getElementById('cmode');
    if(commenting){ canvas.style.cursor='crosshair'; if(btn&&btn.classList) btn.classList.add('on');
      ivy.deselect(); seg.classList.add('show'); if(ctx) ctx.textContent='コメント'; }
    else { canvas.style.cursor=''; if(btn&&btn.classList) btn.classList.remove('on');
      seg.classList.remove('show'); disarm(); if(ctx) ctx.textContent='無選択'; }
  };
})();
