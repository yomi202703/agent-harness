/* _canvas-panel-commands.js
 * 委譲ステップ: プロパティパネル(単一選択時)/ コマンドパレット(⌘K)/ ショートカット一覧(?)。
 * window.__ivy が定義済みの状態で _proto-canvas.html から data-editor 付きで読み込まれる自己完結スクリプト。
 * ES5 のみ・依存は window.__ivy と標準 DOM のみ。
 */
(function(){
  var ivy = window.__ivy;
  if(!ivy) return;

  // ---- design tokens ----
  var COL_BG = '#1b2030', COL_FG = '#e8ecf3', COL_BORDER = '#3a465c', COL_ACCENT = '#3a6ea5';
  var FONT_SIZES = [12,12.5,13,15,17,20,22,24,28,30,34,40];
  var FONT_WEIGHTS = [300,400,500,600,700,800];
  var FONTS = [
    { label:'標準', value:'' },
    { label:'明朝', value:'"Hiragino Mincho ProN","Yu Mincho",serif' },
    { label:'丸ゴシック', value:'"Hiragino Maru Gothic ProN",sans-serif' },
    { label:'等幅', value:'ui-monospace,"SF Mono",Menlo,monospace' }
  ];

  // ---- little DOM helper ----
  function el(tag, attrs, kids){
    var n = document.createElement(tag);
    if(attrs){ for(var k in attrs){ if(!attrs.hasOwnProperty(k)) continue;
      if(k==='style') n.setAttribute('style', attrs[k]);
      else if(k==='text') n.textContent = attrs[k];
      else n.setAttribute(k, attrs[k]);
    } }
    if(kids){ for(var i=0;i<kids.length;i++){ if(kids[i]) n.appendChild(kids[i]); } }
    return n;
  }

  function nearestIndex(arr, val){
    var bi=0, bd=Infinity;
    for(var i=0;i<arr.length;i++){ var d=Math.abs(arr[i]-val); if(d<bd){ bd=d; bi=i; } }
    return bi;
  }

  function rgbToHex(str){
    if(!str) return '#000000';
    if(str.charAt(0)==='#') return str.length===4
      ? '#'+str.charAt(1)+str.charAt(1)+str.charAt(2)+str.charAt(2)+str.charAt(3)+str.charAt(3)
      : str;
    var m = /rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/.exec(str);
    if(!m) return '#000000';
    function h(n){ n = parseInt(n,10).toString(16); return n.length<2 ? '0'+n : n; }
    return '#'+h(m[1])+h(m[2])+h(m[3]);
  }

  // ---- shared chrome style (data-editor の <style> ── export で剥がれる) ----
  var styleTag = el('style', { 'data-editor':'' });
  styleTag.textContent =
    '.ivy-panel,.ivy-modal-backdrop{font:13px/1.4 -apple-system,"Hiragino Kaku Gothic ProN",Meiryo,sans-serif;color:'+COL_FG+'}' +
    '.ivy-panel{position:fixed;z-index:60;display:none;background:'+COL_BG+';border:1px solid '+COL_BORDER+';border-radius:8px;' +
      'padding:10px;width:220px;box-shadow:0 6px 24px rgba(0,0,0,.35)}' +
    '.ivy-panel .row{display:flex;align-items:center;gap:6px;margin-bottom:8px}' +
    '.ivy-panel .row:last-child{margin-bottom:0}' +
    '.ivy-panel label{width:56px;flex:none;color:#9aa5b8;font-size:12px}' +
    '.ivy-panel select,.ivy-panel input[type=color]{flex:1;background:#2c3446;color:'+COL_FG+';border:1px solid '+COL_BORDER+';border-radius:5px;height:26px}' +
    '.ivy-panel select{padding:0 4px}' +
    '.ivy-panel input[type=color]{padding:1px;cursor:pointer}' +
    '.ivy-panel .step{display:flex;align-items:center;gap:4px;flex:1}' +
    '.ivy-panel .step button{flex:none;width:22px;height:22px;line-height:1;background:#2c3446;color:'+COL_FG+';border:1px solid '+COL_BORDER+';border-radius:5px;cursor:pointer}' +
    '.ivy-panel .step button:hover{background:#38445c}' +
    '.ivy-panel .step .val{flex:1;text-align:center;font-size:12px}' +
    '.ivy-panel .clearbg{flex:none;background:#2c3446;color:'+COL_FG+';border:1px solid '+COL_BORDER+';border-radius:5px;height:26px;padding:0 8px;cursor:pointer}' +
    '.ivy-modal-backdrop{position:fixed;inset:0;z-index:80;display:none;background:rgba(10,12,18,.55);align-items:flex-start;justify-content:center;padding-top:120px}' +
    '.ivy-modal{background:'+COL_BG+';border:1px solid '+COL_BORDER+';border-radius:10px;width:420px;max-height:60vh;overflow:auto;box-shadow:0 12px 40px rgba(0,0,0,.45)}' +
    '.ivy-modal input[type=text]{width:100%;box-sizing:border-box;background:#2c3446;color:'+COL_FG+';border:none;border-bottom:1px solid '+COL_BORDER+';' +
      'border-radius:10px 10px 0 0;padding:12px 14px;font:14px/1.4 inherit;outline:none}' +
    '.ivy-modal ul{list-style:none;margin:0;padding:6px}' +
    '.ivy-modal li{padding:8px 10px;border-radius:6px;cursor:pointer;font-size:13px}' +
    '.ivy-modal li.on{background:'+COL_ACCENT+'}' +
    '.ivy-modal .cheat-row{display:flex;justify-content:space-between;gap:16px;padding:6px 14px}' +
    '.ivy-modal .cheat-row kbd{background:#2c3446;border:1px solid '+COL_BORDER+';border-radius:4px;padding:2px 6px;font:11px/1 ui-monospace,monospace}' +
    '.ivy-modal .cheat-title{padding:12px 14px 4px;font-weight:600}' +
    '.ivy-modal-empty{padding:14px;color:#9aa5b8;font-size:13px}';
  document.head.appendChild(styleTag);

  function typing(e){
    var t = e.target;
    return !!(t && (t.tagName==='INPUT' || t.tagName==='TEXTAREA' || t.isContentEditable));
  }

  // ============================================================
  // 1. プロパティパネル(選択がちょうど1個の時だけ)
  // ============================================================
  var curTarget = null;

  var fontSel = el('select');
  for(var fi=0; fi<FONTS.length; fi++){
    fontSel.appendChild(el('option', { value: FONTS[fi].value, text: FONTS[fi].label }));
  }
  fontSel.onchange = function(){
    if(!curTarget) return;
    ivy.snapshot();
    curTarget.style.fontFamily = fontSel.value;
  };

  var sizeVal = el('span', { 'class':'val' });
  var sizeMinus = el('button', { type:'button', text:'−' });
  var sizePlus = el('button', { type:'button', text:'+' });
  function currentFontSize(t){
    var px = parseFloat(t.style.fontSize);
    if(isNaN(px)) px = parseFloat(getComputedStyle(t).fontSize) || 15;
    return px;
  }
  function stepFontSize(dir){
    if(!curTarget) return;
    var cur = currentFontSize(curTarget);
    var idx = nearestIndex(FONT_SIZES, cur) + dir;
    if(idx < 0) idx = 0;
    if(idx > FONT_SIZES.length-1) idx = FONT_SIZES.length-1;
    ivy.snapshot();
    curTarget.style.fontSize = FONT_SIZES[idx] + 'px';
    refreshPanelValues();
  }
  sizeMinus.onclick = function(){ stepFontSize(-1); };
  sizePlus.onclick = function(){ stepFontSize(1); };

  var weightVal = el('span', { 'class':'val' });
  var weightMinus = el('button', { type:'button', text:'−' });
  var weightPlus = el('button', { type:'button', text:'+' });
  function currentFontWeight(t){
    var w = parseInt(t.style.fontWeight, 10);
    if(isNaN(w)) w = parseInt(getComputedStyle(t).fontWeight, 10) || 400;
    return w;
  }
  function stepFontWeight(dir){
    if(!curTarget) return;
    var cur = currentFontWeight(curTarget);
    var idx = nearestIndex(FONT_WEIGHTS, cur) + dir;
    if(idx < 0) idx = 0;
    if(idx > FONT_WEIGHTS.length-1) idx = FONT_WEIGHTS.length-1;
    ivy.snapshot();
    curTarget.style.fontWeight = FONT_WEIGHTS[idx];
    refreshPanelValues();
  }
  weightMinus.onclick = function(){ stepFontWeight(-1); };
  weightPlus.onclick = function(){ stepFontWeight(1); };

  var colorInput = el('input', { type:'color' });
  colorInput.onchange = function(){
    if(!curTarget) return;
    ivy.snapshot();
    curTarget.style.color = colorInput.value;
  };

  var bgInput = el('input', { type:'color' });
  bgInput.onchange = function(){
    if(!curTarget) return;
    ivy.snapshot();
    curTarget.style.backgroundColor = bgInput.value;
  };
  var bgClear = el('button', { type:'button', 'class':'clearbg', text:'消す' });
  bgClear.onclick = function(){
    if(!curTarget) return;
    ivy.snapshot();
    curTarget.style.backgroundColor = '';
  };

  var panel = el('div', { 'class':'ivy-panel', 'data-editor':'' }, [
    el('div', { 'class':'row' }, [ el('label', { text:'フォント' }), fontSel ]),
    el('div', { 'class':'row' }, [ el('label', { text:'文字サイズ' }),
      el('div', { 'class':'step' }, [ sizeMinus, sizeVal, sizePlus ]) ]),
    el('div', { 'class':'row' }, [ el('label', { text:'太さ' }),
      el('div', { 'class':'step' }, [ weightMinus, weightVal, weightPlus ]) ]),
    el('div', { 'class':'row' }, [ el('label', { text:'文字色' }), colorInput ]),
    el('div', { 'class':'row' }, [ el('label', { text:'背景' }), bgInput, bgClear ])
  ]);
  document.body.appendChild(panel);

  function refreshPanelValues(){
    if(!curTarget) return;
    fontSel.value = curTarget.style.fontFamily || '';
    sizeVal.textContent = Math.round(currentFontSize(curTarget)*10)/10 + 'px';
    weightVal.textContent = String(currentFontWeight(curTarget));
    var cs = getComputedStyle(curTarget);
    colorInput.value = rgbToHex(curTarget.style.color || cs.color);
    var bg = curTarget.style.backgroundColor;
    bgInput.value = bg ? rgbToHex(bg) : '#ffffff';
  }

  function positionPanel(){
    if(!curTarget || panel.style.display === 'none') return;
    // 選択物の隣ではなく画面右端に固定ドック(PPT 式・コンテンツと重ならない)
    panel.style.right = '12px';
    panel.style.left = 'auto';
    panel.style.top = '68px';
  }

  function showPanel(t){
    curTarget = t;
    refreshPanelValues();
    panel.style.display = 'block';
    positionPanel();
  }
  function hidePanel(){
    curTarget = null;
    panel.style.display = 'none';
  }

  ivy.onSelect(function(targets){
    if(targets.length === 1) showPanel(targets[0]);
    else hidePanel();
  });

  if(ivy.stage) ivy.stage.addEventListener('scroll', positionPanel);
  window.addEventListener('resize', positionPanel);
  window.addEventListener('scroll', positionPanel, true);

  // ============================================================
  // 2. コマンドパレット(⌘K)
  // ============================================================
  var commands = [
    { label:'複製', run:function(){ ivy.dup(); } },
    { label:'削除', run:function(){ ivy.del(); } },
    { label:'前面へ', run:function(){ ivy.zorder(1); } },
    { label:'背面へ', run:function(){ ivy.zorder(-1); } },
    { label:'元に戻す', run:function(){ ivy.undo(); } },
    { label:'やり直す', run:function(){ ivy.redo(); } },
    { label:'選択解除', run:function(){ ivy.deselect(); } }
  ];

  var paletteBackdrop = el('div', { 'class':'ivy-modal-backdrop', 'data-editor':'' });
  var paletteBox = el('div', { 'class':'ivy-modal' });
  var paletteInput = el('input', { type:'text', placeholder:'コマンドを検索…' });
  var paletteList = el('ul');
  paletteBox.appendChild(paletteInput);
  paletteBox.appendChild(paletteList);
  paletteBackdrop.appendChild(paletteBox);
  document.body.appendChild(paletteBackdrop);

  var paletteFiltered = commands.slice();
  var paletteActive = 0;

  function renderPalette(){
    var q = paletteInput.value.toLowerCase();
    paletteFiltered = commands.filter(function(c){ return c.label.toLowerCase().indexOf(q) >= 0; });
    if(paletteActive >= paletteFiltered.length) paletteActive = Math.max(0, paletteFiltered.length-1);
    paletteList.innerHTML = '';
    if(!paletteFiltered.length){
      paletteList.appendChild(el('div', { 'class':'ivy-modal-empty', text:'該当なし' }));
      return;
    }
    for(var i=0;i<paletteFiltered.length;i++){
      (function(i){
        var li = el('li', { text: paletteFiltered[i].label });
        if(i === paletteActive) li.className = 'on';
        li.onmousemove = function(){ if(paletteActive !== i){ paletteActive = i; renderPalette(); } };
        li.onclick = function(){ runPaletteActive(); };
        paletteList.appendChild(li);
      })(i);
    }
  }

  function runPaletteActive(){
    var c = paletteFiltered[paletteActive];
    closePalette();
    if(c) c.run();
  }

  function openPalette(){
    paletteInput.value = '';
    paletteActive = 0;
    renderPalette();
    paletteBackdrop.style.display = 'flex';
    setTimeout(function(){ paletteInput.focus(); }, 0);
  }
  function closePalette(){
    paletteBackdrop.style.display = 'none';
  }
  function paletteOpen(){ return paletteBackdrop.style.display === 'flex'; }

  paletteInput.oninput = function(){ paletteActive = 0; renderPalette(); };
  paletteInput.addEventListener('keydown', function(e){
    if(e.key === 'ArrowDown'){ e.preventDefault(); paletteActive = Math.min(paletteActive+1, paletteFiltered.length-1); renderPalette(); }
    else if(e.key === 'ArrowUp'){ e.preventDefault(); paletteActive = Math.max(paletteActive-1, 0); renderPalette(); }
    else if(e.key === 'Enter'){ e.preventDefault(); runPaletteActive(); }
    else if(e.key === 'Escape'){ e.preventDefault(); closePalette(); }
  });
  paletteBackdrop.addEventListener('mousedown', function(e){ if(e.target === paletteBackdrop) closePalette(); });

  window.__ivyPalette = function(){
    if(paletteOpen()) closePalette(); else openPalette();
  };

  // ============================================================
  // 3. ショートカット一覧(?)
  // ============================================================
  var cheatItems = [
    ['つかむ', '移動'],
    ['ハンドル', 'リサイズ・回転'],
    ['ダブルクリック', '文字編集'],
    ['Ctrl', 'スナップ一時解除'],
    ['空白ドラッグ', '範囲選択'],
    ['矢印', '1px移動(Shift+矢印で10px)'],
    ['Del', '削除'],
    ['⌘D', '複製'],
    ['⌘Z / ⇧⌘Z', '元に戻す / やり直す'],
    ['[ / ]', '背面へ / 前面へ'],
    ['⌘K', 'コマンド']
  ];

  var cheatBackdrop = el('div', { 'class':'ivy-modal-backdrop', 'data-editor':'' });
  var cheatBox = el('div', { 'class':'ivy-modal' });
  cheatBox.appendChild(el('div', { 'class':'cheat-title', text:'ショートカット' }));
  for(var ci=0; ci<cheatItems.length; ci++){
    cheatBox.appendChild(el('div', { 'class':'cheat-row' }, [
      el('span', { text: cheatItems[ci][1] }),
      el('kbd', { text: cheatItems[ci][0] })
    ]));
  }
  cheatBackdrop.appendChild(cheatBox);
  document.body.appendChild(cheatBackdrop);

  function cheatOpen(){ return cheatBackdrop.style.display === 'flex'; }
  window.__ivyCheat = function(){
    cheatBackdrop.style.display = cheatOpen() ? 'none' : 'flex';
  };
  cheatBackdrop.addEventListener('mousedown', function(e){ if(e.target === cheatBackdrop) cheatBackdrop.style.display = 'none'; });

  // ============================================================
  // グローバルキーボード(⌘K/Ctrl+K・?)── 入力中は無視
  // ============================================================
  window.addEventListener('keydown', function(e){
    if(typing(e)) return;
    if((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k'){ e.preventDefault(); window.__ivyPalette(); return; }
    if(e.key === 'Escape'){ if(paletteOpen()) closePalette(); if(cheatOpen()) cheatBackdrop.style.display = 'none'; return; }
    if(e.key === '?'){ e.preventDefault(); window.__ivyCheat(); return; }
  });
})();
