// _canvas-comment.js — S4: コメントモード(委譲ステップ)。
// window.__ivy(canvas/stage/comments)にコメント機能を足す自己完結スクリプト。
// commenting フラグが false の間は一切副作用を持たない。
(function(){
  if(!window.__ivy) return;
  var ivy = window.__ivy, canvas = ivy.canvas, stage = ivy.stage, comments = ivy.comments;
  var commenting = false;
  var pins = []; // [{el:HTMLElement, comment:{x,y,w,h,text}}]

  function styleBtn(btn, accent){
    btn.setAttribute('data-editor','');
    btn.style.font = '12px/1 -apple-system,sans-serif';
    btn.style.color = '#e8ecf3';
    btn.style.background = accent ? '#3a6ea5' : '#2c3446';
    btn.style.border = '1px solid ' + (accent ? '#3a6ea5' : '#3a465c');
    btn.style.borderRadius = '4px';
    btn.style.padding = '6px 10px';
    btn.style.cursor = 'pointer';
  }

  function positionPin(rec){
    var cr = canvas.getBoundingClientRect();
    rec.el.style.left = (cr.left + rec.comment.x - 10) + 'px';
    rec.el.style.top = (cr.top + rec.comment.y - 10) + 'px';
  }

  function repositionPins(){
    for(var i=0;i<pins.length;i++) positionPin(pins[i]);
  }

  function addPin(comment){
    var n = pins.length + 1;
    var pin = document.createElement('div');
    pin.setAttribute('data-editor','');
    pin.title = comment.text;
    pin.style.position = 'fixed';
    pin.style.width = '20px';
    pin.style.height = '20px';
    pin.style.borderRadius = '50%';
    pin.style.background = '#3a6ea5';
    pin.style.color = '#e8ecf3';
    pin.style.font = '11px/20px -apple-system,sans-serif';
    pin.style.textAlign = 'center';
    pin.style.zIndex = '46';
    pin.style.border = '1px solid #3a465c';
    pin.style.boxShadow = '0 2px 6px rgba(0,0,0,.3)';
    pin.style.cursor = 'default';
    pin.textContent = String(n);
    document.body.appendChild(pin);
    var rec = {el:pin, comment:comment};
    pins.push(rec);
    positionPin(rec);
  }

  function openNoteInput(x, y, w, h, clientX, clientY){
    var wrap = document.createElement('div');
    wrap.setAttribute('data-editor','');
    wrap.style.position = 'fixed';
    wrap.style.left = clientX + 'px';
    wrap.style.top = clientY + 'px';
    wrap.style.zIndex = '60';
    wrap.style.background = '#1b2030';
    wrap.style.color = '#e8ecf3';
    wrap.style.border = '1px solid #3a465c';
    wrap.style.borderRadius = '6px';
    wrap.style.padding = '8px';
    wrap.style.boxShadow = '0 6px 20px rgba(0,0,0,.3)';
    wrap.style.font = '13px/1.4 -apple-system,sans-serif';

    var ta = document.createElement('textarea');
    ta.setAttribute('data-editor','');
    ta.rows = 3;
    ta.cols = 24;
    ta.placeholder = 'コメント';
    ta.style.display = 'block';
    ta.style.background = '#2c3446';
    ta.style.color = '#e8ecf3';
    ta.style.border = '1px solid #3a465c';
    ta.style.borderRadius = '4px';
    ta.style.padding = '6px';
    ta.style.marginBottom = '6px';
    ta.style.font = 'inherit';
    wrap.appendChild(ta);

    var row = document.createElement('div');
    row.setAttribute('data-editor','');
    row.style.display = 'flex';
    row.style.gap = '6px';
    row.style.justifyContent = 'flex-end';
    wrap.appendChild(row);

    var ok = document.createElement('button');
    ok.type = 'button';
    ok.textContent = '確定';
    styleBtn(ok, true);
    row.appendChild(ok);

    var cancel = document.createElement('button');
    cancel.type = 'button';
    cancel.textContent = 'やめる';
    styleBtn(cancel, false);
    row.appendChild(cancel);

    document.body.appendChild(wrap);
    ta.focus();

    function close(){ if(wrap.parentNode) wrap.parentNode.removeChild(wrap); }
    ok.onclick = function(){
      var text = ta.value;
      close();
      if(!text || !text.replace(/^\s+|\s+$/g,'')) return;
      var comment = {x:x, y:y, w:w, h:h, text:text};
      comments.push(comment);
      addPin(comment);
    };
    cancel.onclick = function(){ close(); };
  }

  function onPointerDown(e){
    if(!commenting) return;
    e.preventDefault();
    e.stopPropagation();
    var cr = canvas.getBoundingClientRect();
    var startX = e.clientX - cr.left, startY = e.clientY - cr.top;

    var rubber = document.createElement('div');
    rubber.setAttribute('data-editor','');
    rubber.style.position = 'fixed';
    rubber.style.zIndex = '45';
    rubber.style.border = '1px solid #3a6ea5';
    rubber.style.background = 'rgba(58,110,165,.15)';
    rubber.style.pointerEvents = 'none';
    document.body.appendChild(rubber);

    var box = [startX, startY, 0, 0];
    function place(){
      rubber.style.left = (cr.left + box[0]) + 'px';
      rubber.style.top = (cr.top + box[1]) + 'px';
      rubber.style.width = box[2] + 'px';
      rubber.style.height = box[3] + 'px';
    }
    place();

    function move(ev){
      var cx = ev.clientX - cr.left, cy = ev.clientY - cr.top;
      var l = Math.min(startX, cx), t = Math.min(startY, cy);
      box = [l, t, Math.abs(cx - startX), Math.abs(cy - startY)];
      place();
    }
    function up(ev){
      document.removeEventListener('pointermove', move, true);
      document.removeEventListener('pointerup', up, true);
      if(rubber.parentNode) rubber.parentNode.removeChild(rubber);
      openNoteInput(box[0], box[1], box[2], box[3], ev.clientX, ev.clientY);
    }
    document.addEventListener('pointermove', move, true);
    document.addEventListener('pointerup', up, true);
  }

  canvas.addEventListener('pointerdown', onPointerDown, true);
  stage.addEventListener('scroll', repositionPins);
  window.addEventListener('resize', repositionPins);

  window.__ivyComment = function(){
    commenting = !commenting;
    var btn = document.getElementById('cmode');
    if(commenting){
      canvas.style.cursor = 'crosshair';
      if(btn && btn.classList) btn.classList.add('on');
    } else {
      canvas.style.cursor = '';
      if(btn && btn.classList) btn.classList.remove('on');
    }
  };
})();
