/* gate-bridge ── worker の decision gate を grill 木に「live で実らせる」注入層。
   決着 2026-07-09(owner: ADE は AI が使う前提・人は ivy の view だけ): worker が詰まって上げた質問を
   人の面(この木)に出し、⌥クリックの刺しで答えさせ、main が畳んで gate resolve で worker に返す。
   view ≠ truth ── 真実は daemon の台帳(decision_gates)。この層は 15秒ポーリングの窓で、
   木の HTML には何も書き込まない(gate が resolve されれば消える)。
   v1 の範囲: same-origin(:8090 = ivy 自身の view)のみ。他 repo の view server では fetch が落ちて黙る。
   canonical はこのファイル ── view には rebake が <!-- ivy:gate-bridge --> マーカーへ焼き込む。 */
(function(){
  'use strict';
  if (window.__ivyGateBridge) return;   // 二重注入ガード
  window.__ivyGateBridge = true;

  var BOX_ID = 'ivyGateBridge';

  function esc(s){
    return String(s == null ? '' : s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
  }

  function render(gates){
    var main = document.querySelector('main') || document.body;
    var box = document.getElementById(BOX_ID);
    if (!gates.length){ if (box) box.remove(); return; }
    if (!box){
      box = document.createElement('div');
      box.id = BOX_ID;
      box.style.cssText = 'margin:14px 0 18px;border:1.5px solid rgba(245,158,11,.6);border-radius:12px;' +
        'padding:12px 16px;background:rgba(245,158,11,.06)';
      main.insertBefore(box, main.firstElementChild ? main.firstElementChild.nextSibling : null);
    }
    var h = '<div style="font-weight:700;font-size:13px;margin-bottom:2px">🐋 worker の質問(live・' + gates.length + '件)</div>' +
      '<div style="font-size:11px;color:#8a6d1a;margin-bottom:8px">走行中の worker が詰まって上げた gate。' +
      '答えを範囲選択して ⌥クリックで刺すと、main が畳んで worker に返します(この節は台帳の窓 ── resolve されると消える)。</div>';
    gates.forEach(function(g){
      var opts = g.options;
      if (typeof opts === 'string'){ try { opts = JSON.parse(opts); } catch(e){} }
      h += '<div data-k="gate-' + esc(g.id) + '" style="border-top:1px dashed rgba(245,158,11,.4);padding:8px 0 4px">' +
        '<div style="font-size:13px;line-height:1.55"><b>[' + esc(g.id) + ']</b> ' + esc(g.question) + '</div>' +
        (opts && opts.length ? '<div style="font-size:12px;color:#666;margin-top:2px">選択肢: ' + esc(Array.isArray(opts) ? opts.join(' / ') : opts) + '</div>' : '') +
        '<div style="font-size:11px;color:#999;margin-top:2px">task ' + esc(g.task_id || g.taskId || '') + '</div></div>';
    });
    box.innerHTML = h;
  }

  function tick(){
    fetch('/api/ade/gates?status=pending').then(function(r){ return r.json(); }).then(function(j){
      render(j.gates || []);
    }).catch(function(){ /* 別 origin / daemon 停止 ── 黙る(v1 の設計) */ });
    setTimeout(tick, 15000);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', tick);
  else tick();
})();
