/* _canvas-kit.js — ブロック追加パレット(window.__ivyAdd)
 * window.__ivy(moveable/選択/履歴 API)とキャンバス DOM のみに依存する自己完結スクリプト。
 * ここで足す DOM は全て data-editor 付き(export でまるごと剥がれる)。
 */
(function(){
  var PALETTE_ID = 'ivy-add-palette';

  var ITEMS = [
    { label:'見出し(大)', className:'blk h1', text:'見出し' },
    { label:'小見出し',   className:'blk h2', text:'小見出し' },
    { label:'段落',       className:'blk p',  text:'本文をここに' },
    { label:'数値タイル', className:'blk tile', html:'<div class="num">00</div><div class="cap">ラベル</div>', width:240 },
    { label:'コールアウト', className:'blk callout', text:'補足', width:360 },
    { label:'表', className:'blk table', width:420, html:'<table><thead><tr><th>項目</th><th>値</th></tr></thead><tbody><tr><td>行1</td><td>00</td></tr><tr><td>行2</td><td>00</td></tr></tbody></table>' }
  ];

  function onKeydown(e){
    if(e.key==='Escape'){ e.preventDefault(); closePalette(); }
  }
  function onOutside(e){
    var el=document.getElementById(PALETTE_ID);
    if(el && !el.contains(e.target)){ closePalette(); }
  }

  function closePalette(){
    var el=document.getElementById(PALETTE_ID);
    if(el && el.parentNode){ el.parentNode.removeChild(el); }
    document.removeEventListener('keydown', onKeydown, true);
    document.removeEventListener('pointerdown', onOutside, true);
  }

  // 80,80 から開始し、既存 .blk のどれかと ±8px 以内で重なる限り +28,+28 ずつずらして空きを探す
  function findOpenSpot(){
    var x=80, y=80;
    var existing = window.__ivy.blocks();
    function occupied(px,py){
      for(var i=0;i<existing.length;i++){
        var p = window.__ivy.parseXY(existing[i]);
        if(Math.abs(p[0]-px)<=8 && Math.abs(p[1]-py)<=8) return true;
      }
      return false;
    }
    while(occupied(x,y)){ x+=28; y+=28; }
    return [x,y];
  }

  function addBlock(item){
    var ivy = window.__ivy;
    ivy.snapshot();
    var el = document.createElement('div');
    el.className = item.className;
    if(item.html){ el.innerHTML = item.html; } else { el.textContent = item.text; }
    if(item.width){ el.style.width = item.width+'px'; }
    var spot = findOpenSpot();
    ivy.setXY(el, spot[0], spot[1]);
    ivy.canvas.appendChild(el);
    ivy.select(el);
    ivy.guidelines();
    ivy.mv.updateRect();
    closePalette();
  }

  function openPalette(){
    closePalette(); // 既に開いていれば畳んでから作り直す

    var btn = document.getElementById('add');
    var panel = document.createElement('div');
    panel.id = PALETTE_ID;
    panel.setAttribute('data-editor','');
    panel.style.cssText =
      'position:fixed;z-index:60;min-width:180px;background:#1b2030;color:#e8ecf3;'+
      'border:1px solid #3a465c;border-radius:8px;box-shadow:0 8px 24px rgba(0,0,0,.35);'+
      'font:13px/1.4 -apple-system,"Hiragino Kaku Gothic ProN",Meiryo,sans-serif;padding:6px;';

    if(btn){
      var r = btn.getBoundingClientRect();
      panel.style.top = (r.bottom+6)+'px';
      panel.style.right = (window.innerWidth - r.right)+'px';
    } else {
      panel.style.top='64px'; panel.style.right='16px';
    }

    ITEMS.forEach(function(item){
      var opt = document.createElement('div');
      opt.setAttribute('data-editor','');
      opt.textContent = item.label;
      opt.style.cssText = 'padding:8px 10px;border-radius:5px;cursor:pointer;color:#e8ecf3;';
      opt.addEventListener('mouseenter', function(){ opt.style.background = '#3a6ea5'; });
      opt.addEventListener('mouseleave', function(){ opt.style.background = 'transparent'; });
      opt.addEventListener('click', function(e){ e.stopPropagation(); addBlock(item); });
      panel.appendChild(opt);
    });

    document.body.appendChild(panel);
    document.addEventListener('keydown', onKeydown, true);
    // このクリック自体を「枠外クリック」と誤検知しないよう、次 tick で外側監視を張る
    setTimeout(function(){ document.addEventListener('pointerdown', onOutside, true); }, 0);
  }

  window.__ivyAdd = openPalette;
})();
