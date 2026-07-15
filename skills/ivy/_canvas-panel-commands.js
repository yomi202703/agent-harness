/* _canvas-panel-commands.js
 * プロパティ編集 = 上部常設バー(#propbar-props)にインライン(xlsx 式・ポップアップ廃止)。
 * ⌘K コマンドパレット(キー表示つき)/ ? ショートカット一覧はモーダル。
 * window.__ivy 定義済みで data-editor 付き load。ES5・依存は window.__ivy と標準 DOM のみ。
 */
(function(){
  var ivy = window.__ivy;
  if(!ivy) return;

  var COL_BG='#232a3a', COL_FG='#e8ecf3', COL_BORDER='#3a465c', COL_ACCENT='#3a6ea5';
  var FONT_SIZES=[12,12.5,13,15,17,20,22,24,28,30,34,40];
  var FONT_WEIGHTS=[300,400,500,600,700,800];
  var FONTS=[
    {label:'標準', value:''},
    {label:'明朝', value:'"Hiragino Mincho ProN","Yu Mincho",serif'},
    {label:'丸ゴ', value:'"Hiragino Maru Gothic ProN",sans-serif'},
    {label:'等幅', value:'ui-monospace,"SF Mono",Menlo,monospace'}
  ];
  function el(tag,attrs,kids){ var n=document.createElement(tag);
    if(attrs) for(var k in attrs){ if(!attrs.hasOwnProperty(k))continue;
      if(k==='style')n.setAttribute('style',attrs[k]); else if(k==='text')n.textContent=attrs[k]; else n.setAttribute(k,attrs[k]); }
    if(kids) for(var i=0;i<kids.length;i++) if(kids[i]) n.appendChild(kids[i]); return n; }
  function nearestIndex(arr,val){ var bi=0,bd=Infinity; for(var i=0;i<arr.length;i++){var d=Math.abs(arr[i]-val); if(d<bd){bd=d;bi=i;}} return bi; }
  function rgbToHex(str){ if(!str)return '#000000'; if(str.charAt(0)==='#') return str.length===4?'#'+str.charAt(1)+str.charAt(1)+str.charAt(2)+str.charAt(2)+str.charAt(3)+str.charAt(3):str;
    var m=/rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)/.exec(str); if(!m)return '#000000';
    function h(n){n=parseInt(n,10).toString(16); return n.length<2?'0'+n:n;} return '#'+h(m[1])+h(m[2])+h(m[3]); }
  function typing(e){ var t=e.target; return !!(t&&(t.tagName==='INPUT'||t.tagName==='TEXTAREA'||t.isContentEditable)); }

  // ===== モーダル様式(パレット/一覧) =====
  var styleTag=el('style',{'data-editor':''});
  styleTag.textContent=
    '.ivy-modal-backdrop{position:fixed;inset:0;z-index:80;display:none;background:rgba(10,12,18,.55);align-items:flex-start;justify-content:center;padding-top:120px;font:13px/1.4 -apple-system,sans-serif;color:'+COL_FG+'}'+
    '.ivy-modal{background:'+COL_BG+';border:1px solid '+COL_BORDER+';border-radius:10px;width:440px;max-height:60vh;overflow:auto;box-shadow:0 12px 40px rgba(0,0,0,.45)}'+
    '.ivy-modal input[type=text]{width:100%;box-sizing:border-box;background:#2c3446;color:'+COL_FG+';border:none;border-bottom:1px solid '+COL_BORDER+';border-radius:10px 10px 0 0;padding:12px 14px;font:14px/1.4 inherit;outline:none}'+
    '.ivy-modal ul{list-style:none;margin:0;padding:6px}'+
    '.ivy-modal li{display:flex;justify-content:space-between;align-items:center;gap:16px;padding:8px 12px;border-radius:6px;cursor:pointer;font-size:13px}'+
    '.ivy-modal li.on{background:'+COL_ACCENT+'}'+
    '.ivy-modal kbd{background:#2c3446;border:1px solid '+COL_BORDER+';border-radius:4px;padding:2px 6px;font:11px/1 ui-monospace,monospace;color:#c7d0df}'+
    '.ivy-modal li.on kbd{background:rgba(0,0,0,.2)}'+
    '.ivy-modal .cheat-title{padding:12px 14px 4px;font-weight:600;color:#9aa5b8}'+
    '.ivy-modal-empty{padding:14px;color:#9aa5b8;font-size:13px}';
  document.head.appendChild(styleTag);

  // ===== プロパティ segment(上部バー) =====
  var seg=document.getElementById('propbar-props');
  var ctx=document.getElementById('propbar-ctx');
  var curTarget=null;

  var fontSel=el('select');
  FONTS.forEach(function(f){ fontSel.appendChild(el('option',{value:f.value,text:f.label})); });
  fontSel.onchange=function(){ if(curTarget){ ivy.snapshot(); curTarget.style.fontFamily=fontSel.value; } };

  function curSize(t){ var px=parseFloat(t.style.fontSize); if(isNaN(px)) px=parseFloat(getComputedStyle(t).fontSize)||15; return px; }
  function curWeight(t){ var w=parseInt(t.style.fontWeight,10); if(isNaN(w)) w=parseInt(getComputedStyle(t).fontWeight,10)||400; return w; }
  var sizeVal=el('span',{'class':'val'}), weightVal=el('span',{'class':'val'});
  function stepSize(d){ if(!curTarget)return; ivy.snapshot(); var i=Math.max(0,Math.min(FONT_SIZES.length-1,nearestIndex(FONT_SIZES,curSize(curTarget))+d)); curTarget.style.fontSize=FONT_SIZES[i]+'px'; refresh(); ivy.mv.updateRect(); }
  function stepWeight(d){ if(!curTarget)return; ivy.snapshot(); var i=Math.max(0,Math.min(FONT_WEIGHTS.length-1,nearestIndex(FONT_WEIGHTS,curWeight(curTarget))+d)); curTarget.style.fontWeight=FONT_WEIGHTS[i]; refresh(); }
  var sm=el('button',{type:'button',text:'−'}), sp=el('button',{type:'button',text:'+'}); sm.onclick=function(){stepSize(-1);}; sp.onclick=function(){stepSize(1);};
  var wm=el('button',{type:'button',text:'−'}), wp=el('button',{type:'button',text:'+'}); wm.onclick=function(){stepWeight(-1);}; wp.onclick=function(){stepWeight(1);};

  var colorIn=el('input',{type:'color'}); colorIn.onchange=function(){ if(curTarget){ ivy.snapshot(); curTarget.style.color=colorIn.value; } };
  var bgIn=el('input',{type:'color'}); bgIn.onchange=function(){ if(curTarget){ ivy.snapshot(); curTarget.style.backgroundColor=bgIn.value; } };
  var bgClr=el('button',{type:'button','class':'mini',text:'×',title:'背景を消す'}); bgClr.onclick=function(){ if(curTarget){ ivy.snapshot(); curTarget.style.backgroundColor=''; } };

  seg.appendChild(el('label',{text:'フォント'})); seg.appendChild(fontSel);
  seg.appendChild(el('label',{text:'字'})); seg.appendChild(el('span',{'class':'step'},[sm,sizeVal,sp]));
  seg.appendChild(el('label',{text:'太'})); seg.appendChild(el('span',{'class':'step'},[wm,weightVal,wp]));
  seg.appendChild(el('label',{text:'文字色'})); seg.appendChild(colorIn);
  seg.appendChild(el('label',{text:'背景'})); seg.appendChild(bgIn); seg.appendChild(bgClr);

  function refresh(){ if(!curTarget)return; fontSel.value=curTarget.style.fontFamily||'';
    sizeVal.textContent=Math.round(curSize(curTarget)*10)/10; weightVal.textContent=String(curWeight(curTarget));
    var cs=getComputedStyle(curTarget); colorIn.value=rgbToHex(curTarget.style.color||cs.color);
    bgIn.value=curTarget.style.backgroundColor?rgbToHex(curTarget.style.backgroundColor):'#ffffff'; }

  ivy.onSelect(function(targets){
    if(targets.length===1){ curTarget=targets[0]; refresh(); seg.classList.add('show');
      ctx.textContent='<'+curTarget.tagName.toLowerCase()+'>'; }
    else { curTarget=null; seg.classList.remove('show');
      ctx.textContent = targets.length>1 ? (targets.length+' 個選択') : '無選択'; }
  });

  // ===== ⌘K コマンドパレット(キー表示つき) =====
  var commands=[
    {label:'複製', key:'⌘D', run:function(){ivy.dup();}},
    {label:'削除', key:'Del', run:function(){ivy.del();}},
    {label:'前面へ', key:']', run:function(){ivy.zorder(1);}},
    {label:'背面へ', key:'[', run:function(){ivy.zorder(-1);}},
    {label:'元に戻す', key:'⌘Z', run:function(){ivy.undo();}},
    {label:'やり直す', key:'⇧⌘Z', run:function(){ivy.redo();}},
    {label:'選択解除', key:'Esc', run:function(){ivy.deselect();}}
  ];
  var pBack=el('div',{'class':'ivy-modal-backdrop','data-editor':''});
  var pBox=el('div',{'class':'ivy-modal'});
  var pIn=el('input',{type:'text',placeholder:'コマンドを検索…'});
  var pList=el('ul'); pBox.appendChild(pIn); pBox.appendChild(pList); pBack.appendChild(pBox); document.body.appendChild(pBack);
  var pShown=commands.slice(), pSel=0;
  function pRender(){ var q=pIn.value.toLowerCase(); pShown=commands.filter(function(c){return c.label.toLowerCase().indexOf(q)>=0;});
    if(pSel>=pShown.length)pSel=Math.max(0,pShown.length-1); pList.innerHTML='';
    if(!pShown.length){ pList.appendChild(el('div',{'class':'ivy-modal-empty',text:'該当なし'})); return; }
    pShown.forEach(function(c,i){ var li=el('li',{},[el('span',{text:c.label}), el('kbd',{text:c.key})]);
      if(i===pSel)li.className='on'; li.onmousemove=function(){ if(pSel!==i){pSel=i;pRender();} }; li.onclick=function(){pRun();}; pList.appendChild(li); }); }
  function pRun(){ var c=pShown[pSel]; pClose(); if(c)c.run(); }
  function pOpen(){ pIn.value=''; pSel=0; pRender(); pBack.style.display='flex'; setTimeout(function(){pIn.focus();},0); }
  function pClose(){ pBack.style.display='none'; }
  function pIsOpen(){ return pBack.style.display==='flex'; }
  pIn.oninput=function(){ pSel=0; pRender(); };
  pIn.addEventListener('keydown',function(e){ if(e.key==='ArrowDown'){e.preventDefault();pSel=Math.min(pSel+1,pShown.length-1);pRender();}
    else if(e.key==='ArrowUp'){e.preventDefault();pSel=Math.max(pSel-1,0);pRender();}
    else if(e.key==='Enter'){e.preventDefault();pRun();} else if(e.key==='Escape'){e.preventDefault();pClose();} });
  pBack.addEventListener('mousedown',function(e){ if(e.target===pBack)pClose(); });
  window.__ivyPalette=function(){ if(pIsOpen())pClose(); else pOpen(); };

  // ===== ? ショートカット一覧 =====
  var cheatItems=[
    ['クリック','選択'],['つかむ','移動'],['ハンドル','リサイズ・回転'],['ダブルクリック','文字編集'],
    ['Ctrl','スナップ一時解除'],['空白ドラッグ','範囲選択'],['矢印 / ⇧矢印','1px / 10px 移動'],
    ['Del','削除'],['⌘D','複製'],['⌘Z / ⇧⌘Z','元に戻す / やり直す'],['[ / ]','背面 / 前面'],['⌘K','コマンド']
  ];
  var cBack=el('div',{'class':'ivy-modal-backdrop','data-editor':''});
  var cBox=el('div',{'class':'ivy-modal'}); cBox.appendChild(el('div',{'class':'cheat-title',text:'ショートカット'}));
  var cUl=el('ul'); cheatItems.forEach(function(r){ cUl.appendChild(el('li',{},[el('span',{text:r[1]}),el('kbd',{text:r[0]})])); });
  cBox.appendChild(cUl); cBack.appendChild(cBox); document.body.appendChild(cBack);
  function cIsOpen(){ return cBack.style.display==='flex'; }
  window.__ivyCheat=function(){ cBack.style.display=cIsOpen()?'none':'flex'; };
  cBack.addEventListener('mousedown',function(e){ if(e.target===cBack)cBack.style.display='none'; });

  // ===== グローバルキー(⌘K・?) =====
  window.addEventListener('keydown',function(e){
    if(typing(e)) return;
    if((e.metaKey||e.ctrlKey)&&e.key.toLowerCase()==='k'){ e.preventDefault(); window.__ivyPalette(); return; }
    if(e.key==='Escape'){ if(pIsOpen())pClose(); if(cIsOpen())cBack.style.display='none'; return; }
    if(e.key==='?'){ e.preventDefault(); window.__ivyCheat(); return; }
  });
})();
