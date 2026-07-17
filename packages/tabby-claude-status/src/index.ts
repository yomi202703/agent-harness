import { NgModule, Injectable, Inject, Injector, Component, Input, ViewChild, ViewContainerRef, ChangeDetectorRef } from '@angular/core'
import { CommonModule } from '@angular/common'
import { AppService, ProfilesService, PlatformService, ToolbarButtonProvider, HotkeyProvider, HotkeysService, ConfigProvider, SplitTabComponent, TabsService, TabRecoveryService } from 'tabby-core'
import { Subject } from 'rxjs'

// Node builtins (Tabby renderer has node integration)
const fs = require('fs')
const os = require('os')
const path = require('path')

// クロスファイル契約(bugs/README「要注意」): STATE_DIR と TABBY_PANE_PID(下の ENV_PRELUDE)は
// フック(~/.local/bin/tabby-claude-hook)側にも別リテラルで二重定義されている。片方だけ変えると
// 無言で壊れる。どちらかを触るときは必ず両方を同時に直す。
const STATE_DIR = path.join(os.homedir(), '.tabby-claude-state')
const POLL_MS = 1500
const CTRL_U = String.fromCharCode(21)  // 行全削除

const PLUS_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 448 512"><path fill="currentColor" d="M256 80c0-17.7-14.3-32-32-32s-32 14.3-32 32V224H48c-17.7 0-32 14.3-32 32s14.3 32 32 32H192V432c0 17.7 14.3 32 32 32s32-14.3 32-32V288H400c17.7 0 32-14.3 32-32s-14.3-32-32-32H256V80z"/></svg>'

// child が parent と同一、または parent 配下にあるか
function isUnder (child: string, parent: string): boolean {
  if (child === parent) { return true }
  const base = parent.endsWith('/') ? parent : parent + '/'
  return child.startsWith(base)
}

// flagCwd を配下に含むタブ cwd のうち、最も深い(最長一致)ものを返す。無ければ null。
// legacy cwd フォールバック(env を持たない旧ペイン)専用。numeric=pid が主経路。
function nearestCwd (flagCwd: string, tabCwds: string[]): string | null {
  let best: string | null = null
  for (const c of tabCwds) {
    if (isUnder(flagCwd, c) && (best === null || c.length > best.length)) { best = c }
  }
  return best
}

// 全ペイン共通の env 焼きプレリュード。TABBY_PANE_PID=$$ はこの zsh(node-pty が直接 spawn した
// プロセス。$$ = その pid = pane.session.pty.getPID() と同値)を env に焼き、後で手起動する
// claude→フックへ継承させる。フックはこれをフラグのファイル名キーにするので「どのペインが
// 終わったか」をペイン単位で識別できる(同 cwd の別ペインでも 1 枚だけ光らせられる)。
// exec /bin/zsh -i は pid を保持する(exec はプロセスを置換し pid を変えない)ので、以降の
// インタラクティブシェルおよびそこで起動される claude が同一 pid=TABBY_PANE_PID を継ぐ。
const ENV_PRELUDE = 'printf "\\033[3J\\033[2J\\033[H"; export TABBY_PANE_PID=$$; '

// cwd だけ workspace を継承した「素の zsh ペイン」プロファイル。claude を焼かない。
// ＋ボタン / ＋ペインの唯一のプロファイル。TABBY_PANE_PID は焼くので、後から手で `claude` を
// 立てても完了で光る(glow は「claude を焼いたか」でなく「claude が完了したか」=フラグ存在で
// 駆動する)。claude を一度も立てなければフックが発火せずフラグゼロで暗いまま。
function buildPlainProfile (dir: string, name: string): any {
  const cmd = ENV_PRELUDE + 'exec /bin/zsh -i'
  return {
    id: 'local:custom:' + name,
    type: 'local',
    name,
    group: 'workspaces',
    icon: 'fas fa-terminal',
    options: {
      command: '/bin/zsh',
      args: ['-i', '-c', cmd],
      cwd: dir,
    },
  }
}

// ───────────────────────────────────────────────────────────────────────────
// ClaudeStatusService: 完了検知の一次ロジック。フラグ読取り / pid キャッシュ / 既読化 /
// stale-prune / litPids 計算 / tab-header 集約 glow を持つ。ペイン切替ボタンの glow は
// isPaneLit(pane) を各 WorkspaceTabComponent が bind して描画する(このサービスは pid→lit の
// 真実を持つだけ)。update$ は毎 tick 発火し、コンポーネントが markForCheck するトリガ。
// ───────────────────────────────────────────────────────────────────────────
@Injectable()
export class ClaudeStatusService {
  update$ = new Subject()

  private active: any = null
  private glowEls = new Set<any>()   // 現在 glow を当てている tab-header 要素
  private panePid = new WeakMap<any, { pty: any, pid: number }>()  // ペイン -> {pty, pid}。pty 同一性で cache 失効
  private pidInFlight = new WeakSet<any>()        // getPID() 解決待ちのペイン(二重発行抑止)
  private litPids = new Set<number>()             // 直近 tick で点灯すべき pid 集合(isPaneLit の元)

  constructor (@Inject(AppService) private app: any) {
    const guard = (name: string, fn: () => void): void => {
      try { fn() } catch (e) { console.error('[claude-status] status setup failed:', name, e) }
    }
    guard('glow-style', () => { this.injectGlowStyle() })
    guard('tick-interval', () => { setInterval(() => this.tick(), POLL_MS) })
    guard('activeTabChange', () => {
      this.active = this.app.activeTab || null
      this.app.activeTabChange$.subscribe((tab: any) => {
        this.active = tab
        // タブ切替=そのタブの見えているペインの既読化。即 tick して反映。
        this.tick()
      })
    })
    console.log('[claude-status] ClaudeStatusService ran (2-tier workspace/pane model).')
  }

  // ペイン切替ボタンの glow 判定: そのペインの pid が litPids にあるか。
  isPaneLit (pane: any): boolean {
    const pid = this.cachedPid(pane)
    return pid != null && this.litPids.has(pid)
  }

  // ── フラグ / pid 基盤(旧 module から逐語移設。B04/B05/B06/B09/B13 のガードを保持)──

  private flagEntries (): { file: string, cwd: string }[] {
    let files: string[]
    try { files = fs.readdirSync(STATE_DIR) } catch (e) { return [] }
    const out: { file: string, cwd: string }[] = []
    for (const f of files) {
      if (f.charAt(0) === '.') { continue }   // アトミック書き込みの一時ファイル(.tmp.*)等を無視
      try {
        const cwd = String(fs.readFileSync(path.join(STATE_DIR, f), 'utf8')).trim()
        if (cwd) { out.push({ file: f, cwd }) }
      } catch (e) { /* noop */ }
    }
    return out
  }

  private panesOf (tab: any): any[] {
    return tab && typeof tab.getAllTabs === 'function' ? tab.getAllTabs() : (tab ? [tab] : [])
  }

  private cwdsOf (tab: any): string[] {
    const out: string[] = []
    for (const p of this.panesOf(tab)) {
      const cwd = p && p.profile && p.profile.options && p.profile.options.cwd
      if (cwd) { out.push(cwd) }
    }
    return out
  }

  private ptyOf (pane: any): any {
    const sess = pane && pane.session
    return (sess && sess.pty) || null
  }

  // ペイン -> その pty(zsh)の pid を WeakMap にキャッシュ。getPID() は async なので tick からは
  // 直接待たず、未取得なら裏で解決してキャッシュへ入れる(次 tick で照合)。cache は pty 同一性も
  // 持つ: restore/reconnect で同 pane に別 session.pty が入ると pid が変わるため、pty 差替なら
  // 失効させ再解決する(stale pid 誤マッチ防止 = B06)。
  private ensurePid (pane: any): void {
    const pty = this.ptyOf(pane)
    if (!pty || typeof pty.getPID !== 'function') { return }
    const rec = this.panePid.get(pane)
    if (rec && rec.pty === pty) { return }              // 現 pty で解決済み
    if (rec && rec.pty !== pty) { this.panePid.delete(pane) }  // pty 差し替え -> 失効
    if (this.pidInFlight.has(pane)) { return }
    this.pidInFlight.add(pane)
    Promise.resolve()
      .then(() => pty.getPID())
      .then((pid: any) => {
        if (typeof pid === 'number' && pid > 0 && this.ptyOf(pane) === pty) {
          this.panePid.set(pane, { pty, pid })
        }
      })
      .catch(() => { /* セッション未確立等。次 tick で再試行 */ })
      .then(() => { this.pidInFlight.delete(pane) })
  }

  private cachedPid (pane: any): number | null {
    const rec = this.panePid.get(pane)
    if (!rec || rec.pty !== this.ptyOf(pane)) { return null }
    return rec.pid
  }

  // glow 用スタイルを一度だけ head に注入。tab-header(=左サイドバー/上部タブバー)の集約 glow
  // と、ペイン切替ボタンの glow が共有する @keyframes claude-glow を定義する。ボタン側の
  // animation ルールは WorkspaceTabComponent の styles で当てる(keyframes 名はグローバル)。
  // customTitle / tab.color は一切書き換えない(B10: タイトル/色の残骸を作らない)。
  private injectGlowStyle (): void {
    if (document.getElementById('claude-glow-style')) { return }
    const c = '255,95,86'   // ATTN_COLOR(#ff5f56)の rgb
    const style = document.createElement('style')
    style.id = 'claude-glow-style'
    style.textContent =
      '@keyframes claude-glow {' +
      '  0%,100% { box-shadow: 0 0 0 2px rgba(' + c + ',.9), 0 0 10px 2px rgba(' + c + ',.5); }' +
      '  50%     { box-shadow: 0 0 0 2px rgba(' + c + ',1), 0 0 22px 7px rgba(' + c + ',.85); }' +
      '}' +
      'tab-header.claude-attn {' +
      '  position: relative;' +
      '  z-index: 5;' +
      '  border-radius: 6px;' +
      '  animation: claude-glow 1.4s ease-in-out infinite;' +
      '}'
    document.head.appendChild(style)
  }

  // tab-header 要素と app.tabs のマッピングガード。DOM 順=app.tabs 順を暗黙前提にするので、
  // header の表示テキストに tab のタイトルが含まれるかで健全性を検証する。不一致なら誤点灯を
  // 避けるため false(+呼び出し側で warn)。タイトルが空なら比較材料が無いので許可。
  private headerMatchesTab (el: any, tab: any): boolean {
    const t = String((tab && (tab.customTitle || tab.title)) || '').trim()
    if (!t) { return true }
    const txt = String((el && el.textContent) || '')
    return txt.indexOf(t) !== -1
  }

  private setHeaderGlow (el: any, on: boolean): void {
    if (!el || !el.classList) { return }
    if ((el.__claudeGlow === true) === on) { return }
    el.classList.toggle('claude-attn', on)
    el.__claudeGlow = on
  }

  // アクティブタブで「今見えているペイン」の集合。2階層モデルでは表示は常に1枚なので、
  // 既読化は見えているペイン(getFocusedTab)だけに絞る。これにより「workspace を開いただけ」
  // では未閲覧ペインの glow が消えず、そのペインに切り替えて初めて消える。getFocusedTab を
  // 持たない素タブ等は従来どおり全ペイン(実質1枚)を既読対象にする。
  private visiblePanes (tab: any): any[] {
    if (!tab) { return [] }
    if (typeof tab.getFocusedTab === 'function') {
      const f = tab.getFocusedTab()
      return f ? [f] : []
    }
    return this.panesOf(tab)
  }

  // 公開: WorkspaceTabComponent がペイン切替(focusChanged$)時に即既読化を反映するため呼ぶ。
  tick (): void {
    const tabs = this.app.tabs as any[]
    if (!tabs) { return }
    const allCwds = tabs.reduce((a: string[], t) => a.concat(this.cwdsOf(t)), [] as string[])
    // 状態ディレクトリの読み取りは 1 tick に 1 回だけ(readdir + 全ファイル readFile)。
    const flags = this.flagEntries()

    // 生きている「全ターミナルペイン」の pid 集合(livePids)。glow は「claude が完了したか
    // (フラグ)」で駆動するので、pid 追跡は claude ペインに限らず pty を持つ全ペインへ広げる。
    // pending の間は pid 集合が未確定(起動直後など)。
    const livePids = new Set<number>()
    let pending = false
    for (const tab of tabs) {
      for (const p of this.panesOf(tab)) {
        const pty = this.ptyOf(p)
        if (!pty || typeof pty.getPID !== 'function') { continue }  // 端末でないペインは対象外
        this.ensurePid(p)
        const pid = this.cachedPid(p)
        if (pid != null) { livePids.add(pid) }
        else { pending = true }
      }
    }
    const settled = !pending

    // 既読化は pid-first: アクティブタブの「見えているペイン」の pid を持つフラグだけを消す。
    // fallback(cwd-<sha>; env 無い旧ペイン)は、その workspace タブをアクティブにしている=既読
    // とみなし cwd 一致で消す(B13: これが無いと fallback フラグが永久に残る)。cwd 既読化は
    // fallback 限定に留める — pid 経路へ広げると glow が一瞬で消える旧バグ(B04)が再発する。
    const activePids = new Set<number>()
    for (const p of this.visiblePanes(this.active)) {
      const pid = this.cachedPid(p)
      if (pid != null) { activePids.add(pid) }
    }
    const activeCwds = new Set<string>(this.active ? this.cwdsOf(this.active) : [])
    const cleared = new Set<string>()
    for (const e of flags) {
      const pid = Number(e.file)
      const numeric = Number.isInteger(pid) && pid > 0
      let clear = false
      if (numeric) {
        clear = activePids.has(pid)
      } else {
        const near = nearestCwd(e.cwd, allCwds)
        clear = near != null && activeCwds.has(near)
      }
      if (clear) {
        try { fs.unlinkSync(path.join(STATE_DIR, e.file)) } catch (e2) { /* noop */ }
        cleared.add(e.file)
      }
    }

    // 生フラグから点灯すべき pid 集合(ペイン単位)と cwd 集合(legacy fallback)を作る。
    // numeric フラグの pid が livePids に無い(=stale)ものは、pid 集合が確定(settled)の
    // ときに限り削除する。未確定の間は削除も点灯もせず保留し取りこぼしを避ける(B05)。
    const litPids = new Set<number>()
    const litCwds = new Set<string>()
    for (const e of flags) {
      if (cleared.has(e.file)) { continue }   // 上のループで既読化(unlink)済み。点灯対象から外す
      const pid = Number(e.file)
      const numeric = Number.isInteger(pid) && pid > 0
      if (numeric) {
        // numeric は litPids 専用(litCwds に混ぜない = B09。混ぜると同 cwd の別ペインが漏れる)。
        if (livePids.has(pid)) {
          litPids.add(pid)
        } else if (settled) {
          try { fs.unlinkSync(path.join(STATE_DIR, e.file)) } catch (e2) { /* noop */ }
        }
      } else {
        // cwd-<sha> fallback(env 無い旧ペイン): タブ単位でしか点けられない。
        const near = nearestCwd(e.cwd, allCwds)
        if (near) {
          litCwds.add(near)
        } else if (settled) {
          try { fs.unlinkSync(path.join(STATE_DIR, e.file)) } catch (e2) { /* noop */ }
        }
      }
    }
    this.litPids = litPids   // ペインボタンの isPaneLit が参照

    // tab-header 集約 glow: タブのいずれかのペイン pid が litPids にあれば(または legacy cwd
    // fallback が一致すれば)そのタブヘッダを光らせる。今見ている(アクティブ)タブは既に開いて
    // いるので光らせない(そのタブ内のペイン識別はボタン列に任せる)。tab-header 要素は
    // querySelectorAll を app.tabs 順に index マッチで解決し、毎 tick 再構築(順ズレはガードで検出)。
    const headers = document.querySelectorAll('tab-header')
    const glowing = new Set<any>()
    for (let i = 0; i < tabs.length; i++) {
      const tab = tabs[i]
      let lit = this.panesOf(tab).some((p: any) => {
        const pid = this.cachedPid(p)
        return pid != null && litPids.has(pid)
      })
      if (!lit) {
        lit = this.cwdsOf(tab).some(c => litCwds.has(c))   // legacy cwd fallback
      }
      const on = lit && tab !== this.active
      const el = headers[i]
      if (!el) { continue }
      if (on && !this.headerMatchesTab(el, tab)) {
        console.warn('[claude-status] tab-header mapping mismatch at index', i, '- skip glow')
        continue
      }
      this.setHeaderGlow(el, on)
      if (on) { glowing.add(el) }
    }
    // 前回光っていて今回対象外(タブ切替/消灯)の要素を消灯
    for (const el of this.glowEls) {
      if (!glowing.has(el)) { this.setHeaderGlow(el, false) }
    }
    this.glowEls = glowing

    // ペイン切替ボタンの再評価を各コンポーネントに促す。
    this.update$.next()
  }
}

// workspace root(SplitContainer)を縦向き('v')に保つための「ペイン追加の side」。
// 第1ペイン生成(openWorkspace)と addPane(Cmd+T)の両方でこの側を使い、rewrap 時の root
// orientation を必ず 'v' にする。理由(Cmd+D 分割が Cmd+T と同じになる不具合の一次修正):
//   - native split-right(Cmd+D)は add() 内で「side が root の向きと非整合なときだけ」入れ子
//     SplitContainer を作る(tabby-core add(): orientation 整合チェック)。
//   - さらに layout() 冒頭の root.normalize() は「親と同じ向きの入れ子」を平坦化する。
//   - よって root が既定 'h' のままだと split-right('r')は入れ子を作らず(整合)、仮に作っても
//     'h'≡'h' で normalize が潰す → 新ペインが root 直下の兄弟 leaf = Cmd+T(addPane)と同型 →
//     switch-bar に parked されるだけで side-by-side にならない(= 報告された不具合)。
//   - root を 'v' に保てば split-right('r')は非整合 → 'h' の入れ子 cell が生成され、'h'≠'v' ゆえ
//     normalize を生き延びる → focused cell が isSplit → layoutInternal で左右 side-by-side。
// parked ペインは placePane が全幅絶対配置するので root 向きは視覚に無影響。ここを 'r' に戻すと
// 不具合が再発する(2サイト同時保守の契約)。詳細は docs/decisions.md / docs/bugs。
const WS_PANE_ADD_SIDE: 'b' = 'b'

// ───────────────────────────────────────────────────────────────────────────
// WorkspaceTabComponent: SplitTabComponent を継承し、layout を「1枚だけ全幅表示・他は全幅の
// まま画面外退避」に差し替える。上部にペイン切替ボタン列を描く。1 workspace = 複数ペイン。
// ───────────────────────────────────────────────────────────────────────────
@Component({
  selector: 'workspace-tab',
  template: `
    <div class="ws-bar">
      <ng-container *ngFor="let cell of getCells(); let i = index">
        <input *ngIf="cell === editingPane"
               #renameInput
               class="ws-pane ws-pane-edit"
               [value]="editingValue"
               (click)="$event.stopPropagation()"
               (keydown.enter)="commitRename(renameInput.value)"
               (keydown.escape)="cancelRename()"
               (blur)="commitRename(renameInput.value)">
        <button *ngIf="cell !== editingPane"
                class="ws-pane"
                [class.active]="cellActive(cell)"
                [class.claude-attn]="cellLit(cell)"
                (click)="focusCell(cell)"
                (dblclick)="renameCell(cell)"
                [title]="cellLabel(cell, i)">{{ cellLabel(cell, i) }}</button>
      </ng-container>
      <button class="ws-add" (click)="addPane()" title="この workspace にペインを追加">+</button>
    </div>
    <div class="ws-panes"><ng-container #vc></ng-container></div>
  `,
  styles: [`
    /* :host は tab-body(flex column)内の flex item(flex:auto)であると同時に、
       ws-bar と ws-panes を縦に積む flex container でもある。display:block だと
       .ws-panes の flex:1 が無効化され高さ0に collapse → ペインが height:100% of 0 で
       ハリボテになる(実物 SplitTab は中間ラッパ無しで .child を :host 直下に絶対配置し
       これを回避している)。flex column にして ws-panes に実高を配る。 */
    :host { display: flex; flex-direction: column; position: relative; flex: auto; min-height: 0; }
    .ws-bar {
      display: flex; align-items: center; gap: 8px;
      padding: 6px 10px; flex: none; height: 40px; box-sizing: border-box;
      background: #171a20; border-bottom: 1px solid #2c323d; overflow-x: auto;
    }
    .ws-bar .ws-pane {
      display: inline-flex; align-items: center; height: 26px; padding: 0 12px;
      border-radius: 7px; border: 1px solid #2c323d; background: #232833;
      color: #c8ccd4; font-size: 12.5px; cursor: pointer; white-space: nowrap;
      max-width: 240px; overflow: hidden; text-overflow: ellipsis;
    }
    .ws-bar .ws-pane:hover { border-color: #4a5160; }
    .ws-bar .ws-pane-edit { outline: none; background: #2b3140; border-color: #4aa3ff; color: #fff; }
    .ws-bar .ws-pane.active { background: #2b3140; border-color: #4aa3ff; color: #fff; }
    .ws-bar .ws-pane.claude-attn {
      position: relative; z-index: 5; border-color: #ff5f56; color: #ffe9e7;
      animation: claude-glow 1.4s ease-in-out infinite;
    }
    .ws-bar .ws-add {
      display: inline-flex; align-items: center; justify-content: center;
      width: 28px; height: 26px; border-radius: 7px; border: 1px dashed #2c323d;
      background: transparent; color: #7d8697; cursor: pointer; font-size: 16px; line-height: 1;
    }
    .ws-bar .ws-add:hover { color: #c8ccd4; border-color: #4a5160; }
    .ws-panes { position: relative; flex: 1; min-height: 0; }
    :host ::ng-deep .ws-panes > .child { position: absolute; }
  `],
})
export class WorkspaceTabComponent extends SplitTabComponent {
  @Input() workspaceDir: string = ''
  @Input() workspaceName: string = ''

  // 継承した @ViewChild('vc') の bind が効かない環境への保険で再宣言(自 template の #vc に束ねる)。
  @ViewChild('vc', { read: ViewContainerRef }) viewContainer: any

  constructor (
    @Inject(HotkeysService) hotkeys: any,
    @Inject(TabsService) private tabsSvc: any,
    @Inject(TabRecoveryService) tabRecovery: any,
    @Inject(Injector) injector: Injector,
    @Inject(ProfilesService) private profiles: any,
    @Inject(ChangeDetectorRef) private cdr: any,
    @Inject(ClaudeStatusService) public status: ClaudeStatusService,
  ) {
    // 実物の SplitTabComponent は (hotkeys, tabsService, tabRecovery, injector) の4引数で、
    // BaseTabComponent が injector.get(ConfigService) を呼ぶ。JIT 継承+再デコレートで自前
    // コンストラクタが親の DI を肩代わりするため、Injector を注入して super の4番目へ渡す。
    // 渡し忘れると injector=undefined で `undefined.get` クラッシュ(B: 2階層モデル起動不能)。
    super(hotkeys, tabsSvc, tabRecovery, injector)
    // ペイン集合・フォーカス・完了 glow の変化でボタン列を再描画。ペイン切替は即既読化を反映。
    try {
      this.subscribeUntilDestroyed(this.status.update$, () => this.cdr.markForCheck())
      this.subscribeUntilDestroyed(this.focusChanged$, () => { this.status.tick(); this.cdr.markForCheck() })
      this.subscribeUntilDestroyed(this.tabAdded$, () => this.cdr.markForCheck())
      this.subscribeUntilDestroyed(this.tabRemoved$, () => this.cdr.markForCheck())
    } catch (e) { console.error('[claude-status] workspace subscribe failed', e) }
  }

  // cell モデル: switch-bar が切替える単位は this.root.children の直下要素(= cell)。cell は
  // 単独ペイン、または Cmd+D 分割で生じた SplitContainer(左右/上下の分割グループ)。
  //  - 焦点 cell が単独ペイン → 全幅表示(従来どおり。全幅 cols=ハード改行なし)。
  //  - 焦点 cell が分割グループ → ネイティブ layoutInternal に丸投げし実 ratio で side-by-side に
  //    並べる(分割ペインだけ狭 cols=ハード改行が復活するのは opt-in の代償。単独ペインは無傷)。
  //  - 非焦点 cell の leaf は従来どおり全幅のまま left:-1000% で画面外 parking(computed width 不変
  //    → ResizeObserver 不発 → 背景ペインは全幅 cols を保持)。
  // focus()/maximize()/onAfterTabAdded は全てこの layout() を呼ぶ。
  layout (): void {
    try { this.root.normalize() } catch (e) { /* tree 未確立時など */ }
    ;(this as any)._spanners = []
    ;(this as any)._dropZones = []
    const focused = this.focusedTab
    const cells = (this.root && (this.root as any).children) || []
    const cellHas = (cell: any, tab: any): boolean => {
      if (cell === tab) { return true }
      return !!(cell && typeof cell.getAllTabs === 'function' && cell.getAllTabs().indexOf(tab) !== -1)
    }
    // 焦点が未確立(初期化直後 focusedTab=null 等)なら先頭 cell を表示し全 parking を避ける。
    const focusedCell = cells.find((c: any) => cellHas(c, focused)) || cells[0]
    for (const cell of cells) {
      const isSplit = cell && typeof cell.getAllTabs === 'function'
      if (cell === focusedCell && isSplit) {
        // 分割グループ: ネイティブ幾何(実績コード)で 0,0,100,100 内に ratio 配置。
        try { (this as any).layoutInternal(cell, 0, 0, 100, 100) } catch (e) { /* tree 未確立時など */ }
      } else if (cell === focusedCell) {
        this.placePane(cell, true, false)
      } else {
        // 非焦点 cell(単独/分割問わず)全 leaf を全幅 parking。
        const leaves = isSplit ? cell.getAllTabs() : [cell]
        for (const leaf of leaves) { this.placePane(leaf, false, true) }
      }
    }
  }

  // ペインを閉じたら「消したペインの1つ左」へフォーカスを移す(1分割 cell 内でも、workspace の
  // cell 間でも)。native SplitTabComponent.removeTab は削除後に focusAnyIn(parent)=そのコンテナの
  // 先頭 leaf(=最左)へ飛ばすため「常に一番左に戻る」挙動になっていた(ユーザー報告 2026-07-01)。
  //   実 dist 確認: removeTab(tab){ ...; this.layout(); this.tabRemoved.next(tab);
  //     if(root.children.length===0){ this.destroy() } else { this.focusAnyIn(parent) } }
  //   focusAnyIn(c){ c instanceof SplitContainer ? focusAnyIn(c.children[0]) : focus(c) } = 最左固定。
  // 対処: global getAllTabs() は cell を左→右、分割 cell 内も左→右に平坦化するので、その並びで
  // 「1つ左」の leaf を削除前に控え、super で削除後(残っていれば)そこへ focus し直す。focus() は
  // 末尾で layout() を呼ぶので focusedCell が更新され表示も追従する。破棄経路(Cmd+W/プロセス終了)は
  // すべて destroyed$→removeTab の単一経路なので、ここを override すれば一括で捕捉できる。
  // 最左を閉じた場合は左が無いので右隣(削除後の新・最左)へ。最後の1枚なら super が destroy 済み。
  removeTab (tab: any): void {
    const all = this.getAllTabs()
    const idx = all.indexOf(tab)
    const target = idx > 0 ? all[idx - 1] : all[idx + 1]
    super.removeTab(tab)
    if (target && this.getAllTabs().indexOf(target) !== -1) {
      try { this.focus(target) } catch (e) { /* tree 崩れ等。native の focus 済みに委ねる */ }
    }
  }

  // 1ペインを全幅で配置(focused=表示 / park=画面外退避)。ネイティブ leaf 配置と同じ class 操作。
  private placePane (tab: any, focused: boolean, park: boolean): void {
    const ref = this.viewRefs.get(tab)
    if (!ref || !ref.rootNodes || !ref.rootNodes[0]) { return }
    const el = ref.rootNodes[0]
    el.classList.add('child')
    el.classList.remove('maximized', 'minimized')
    el.classList.toggle('focused', focused)
    el.style.top = '0'
    el.style.height = '100%'
    el.style.width = '100%'
    el.style.left = park ? '-1000%' : '0'
  }

  // タブヘッダ(左サイドバー)には workspace 名を出す。SplitTab 既定はペインのタイトルを
  // ' | ' で連結するが、2階層モデルではタブ=workspace なので workspace 名で固定する。
  updateTitle (): void {
    const t = this.workspaceName || this.getAllTabs().map((x: any) => x.title).filter(Boolean).join(' | ')
    try { this.setTitle(t) } catch (e) { /* noop */ }
  }

  // ボタンの表示名。ペインの自己タイトル(zsh/claude が更新)を使い、無ければ連番。
  paneLabel (pane: any, i: number): string {
    const t = pane && (pane.customTitle || pane.title)
    return (t && String(t).trim()) || ('pane ' + (i + 1))
  }

  // ── cell モデル: switch-bar の描画単位 ──────────────────────────────────────
  // バーは leaf(getAllTabs)ではなく cell(this.root.children)を列挙する。cell は単独ペイン、
  // または Cmd+D 分割で生じた SplitContainer(分割グループ)。これで分割グループは leaf の枚数
  // によらずボタン1個になり、layout() の「切替単位 = cell」というコメントとバー描画が一致する。
  // leaf 列挙に戻すと分割 cell がペイン枚数ぶんのボタンに散る B19 系の不整合が再発する(→docs/bugs)。
  getCells (): any[] {
    return (this.root && (this.root as any).children) || []
  }

  private cellIsSplit (cell: any): boolean {
    return !!(cell && typeof cell.getAllTabs === 'function')
  }

  private cellTabs (cell: any): any[] {
    return this.cellIsSplit(cell) ? cell.getAllTabs() : [cell]
  }

  // active: focused leaf を含む cell を強調。分割 cell はどの leaf に焦点があっても1個が active。
  cellActive (cell: any): boolean {
    return this.cellTabs(cell).indexOf(this.focusedTab) !== -1
  }

  // glow: cell 内いずれかの leaf が lit なら点灯(分割グループはまとめて1個で光る)。
  cellLit (cell: any): boolean {
    return this.cellTabs(cell).some((t: any) => this.status.isPaneLit(t))
  }

  // 分割 cell は「最左(先頭)leaf の名前」を代表として1個だけ出す。全 leaf を ' ｜ ' 連結すると
  // Cmd+D でペインを足すたびにラベルが伸び続ける(ユーザー報告 2026-07-01「名前がどんどん増える」)。
  // ボタン自体は cell 単位で1個(getCells)なので、表示名も先頭 leaf 1本に代表させる。
  cellLabel (cell: any, i: number): string {
    if (this.cellIsSplit(cell)) {
      return this.paneLabel(this.cellTabs(cell)[0], i)
    }
    return this.paneLabel(cell, i)
  }

  // cell を focus: 分割 cell はその中の focused leaf(なければ先頭)を focus。focusedCell が
  // その SplitContainer になるので layout() が side-by-side を表示する。
  focusCell (cell: any): void {
    const tabs = this.cellTabs(cell)
    const target = tabs.indexOf(this.focusedTab) !== -1 ? this.focusedTab : tabs[0]
    if (target) { this.focus(target) }
  }

  // rename は単独ペイン限定。分割グループ名は付けない(leaf 個々が自タイトルを持つため)。
  renameCell (cell: any): void {
    if (this.cellIsSplit(cell)) { return }
    this.renamePane(cell)
  }

  // ダブルクリックでペイン名を変更(ephemeral・セッション限り。再起動保持は deferred P2)。
  // Electron renderer は window.prompt を非サポート(エラー投げ/空返し)なので使わず、
  // ボタンをインライン <input> に差し替えて編集する(B18)。
  editingPane: any = null
  editingValue: string = ''

  renamePane (pane: any): void {
    if (!pane) { return }
    this.editingPane = pane
    this.editingValue = (pane.customTitle || pane.title || '') as string
    this.cdr.markForCheck()
    // 差し替わった input を次フレームで focus/select(*ngIf 反映後)。
    setTimeout(() => {
      try {
        const el = this.element.nativeElement.querySelector('.ws-pane-edit')
        if (el) { el.focus(); el.select() }
      } catch (e) { /* noop */ }
    }, 0)
  }

  commitRename (raw: string): void {
    const pane = this.editingPane
    this.editingPane = null
    if (!pane) { return }
    const v = (raw || '').trim()
    try {
      if (v) { pane.customTitle = v; if (typeof pane.setTitle === 'function') { pane.setTitle(v) } }
      else { pane.customTitle = undefined }
    } catch (e) { /* noop */ }
    this.cdr.markForCheck()
  }

  cancelRename (): void {
    this.editingPane = null
    this.cdr.markForCheck()
  }

  // この workspace に素ペインを1枚足す(同 cwd)。env 焼き済みゆえ手起動 claude も完了で光る。
  async addPane (): Promise<void> {
    try {
      const profile = buildPlainProfile(this.workspaceDir, this.workspaceName)
      const params = await this.profiles.newTabParametersForProfile(profile)
      if (!params) { return }
      const pane = this.tabsSvc.create(params)
      await this.addTab(pane, null, WS_PANE_ADD_SIDE)  // 'b': root を 'v' に保つ(Cmd+D split の前提)
      this.cdr.markForCheck()
    } catch (e) { console.error('[claude-status] addPane failed', e) }
  }

  // 永続化しない(ephemeral, C1)。永続化させると再起動で「素の ratio タイル SplitTab」として
  // 復元され、ボタンバーも全幅 layout も失われる。復元は将来の custom TabRecoveryProvider で(deferred)。
  getRecoveryToken (): Promise<any> {
    return Promise.resolve(null)
  }
}

// ───────────────────────────────────────────────────────────────────────────
// ツールバーの「＋」ボタン群。
// ───────────────────────────────────────────────────────────────────────────
@Injectable()
export class NewWorkspaceButtonProvider {
  constructor (
    @Inject(PlatformService) private platform: any,
    @Inject(ProfilesService) private profiles: any,
    @Inject(AppService) private app: any,
    @Inject(TabsService) private tabsSvc: any,
  ) {}

  provide (): any[] {
    return [{
      icon: PLUS_SVG,
      title: 'New Claude workspace',
      weight: 5,
      click: () => this.newWorkspace(),
    }]
  }

  // dir を選び、その cwd で workspace タブ(ボタンバー付き)を開き、第1ペイン(素タブ)を足す。
  // config には永続化しない(ephemeral): オンデマンドに何枚も足すため config.yaml を汚さない。
  // public: ツールバーボタンと claude-new-tab hotkey(workspace 外での fallback)から呼ばれる。
  async newWorkspace (): Promise<void> {
    const dir = await this.platform.pickDirectory()
    if (!dir) { return }
    const clean = dir.replace(/\/+$/, '')
    const name = clean.split('/').filter((s: string) => s).pop() || 'workspace'
    await this.openWorkspace(clean, name, buildPlainProfile(clean, name))
    console.log('[claude-status] create: opened workspace tab in', clean)
  }

  // workspace タブ(WorkspaceTabComponent)を addTabRaw で開き(openNewTab は素 SplitTab で
  // ラップしてしまうので使わない)、firstProfile を第1ペインとして addTab する。
  private async openWorkspace (dir: string, name: string, firstProfile: any): Promise<void> {
    const ws = this.tabsSvc.create({
      type: WorkspaceTabComponent,
      inputs: { workspaceDir: dir, workspaceName: name, title: name },
    })
    this.app.addTabRaw(ws)
    try {
      const params = await this.profiles.newTabParametersForProfile(firstProfile)
      if (params) {
        const pane = this.tabsSvc.create(params)
        await ws.addTab(pane, null, WS_PANE_ADD_SIDE)  // 'b': root を 'v' に保つ(Cmd+D split の前提)
      }
    } catch (e) { console.error('[claude-status] openWorkspace: first pane failed', e) }
  }
}

// ⌘-Backspace で「行全削除」= フォーカス中の端末に Ctrl+U(\x15)を送る hotkey。
const HOTKEY_CLEAR_LINE = 'claude-clear-line'
// フォーカス中ペインの xterm.js 描画だけを強制再構築する hotkey(CJK ghost 掃き)。
const HOTKEY_REDRAW = 'claude-redraw'
// 文脈依存の「新規タブ」。Cmd+T に割当てる想定: workspace 内なら同 cwd の素ペインを switch-bar に
// 足し(WorkspaceTabComponent.addPane、全幅・2階層の主経路)、workspace 外なら新規 workspace を開く
// (NewWorkspaceButtonProvider.newWorkspace)。ネイティブ split(Cmd+D=split-right)の「今のペインを
// 左右分割」とは別物(あちらは幾何分割、こちらは cell 追加)。
const HOTKEY_NEW_TAB = 'claude-new-tab'

@Injectable()
export class ClaudeHotkeyProvider {
  async provide (): Promise<any[]> {
    return [
      { id: HOTKEY_CLEAR_LINE, name: 'Delete whole line (Ctrl+U)' },
      { id: HOTKEY_REDRAW, name: 'Repair terminal render (CJK ghost fix)' },
      { id: HOTKEY_NEW_TAB, name: 'New tab (pane in workspace, else new workspace)' },
    ]
  }
}

// Tabby の config.store は defaults をスキーマにした Proxy。defaults に無いキーは config.yaml に
// 書いても store に露出せず HotkeysService がバインドを認識できない。この ConfigProvider で
// hotkeys の既定キーを宣言し、ユーザー設定値を露出させる。
export class ClaudeConfigProvider {
  defaults = {
    hotkeys: {
      [HOTKEY_CLEAR_LINE]: [],
      [HOTKEY_REDRAW]: [],
      [HOTKEY_NEW_TAB]: [],
    },
  }
  // Tabby は各 ConfigProvider に対し platformDefaults[platform] を読みに行く。これが無いと
  // undefined['macOS'] で例外→Tabby がセーフモードに入り全プラグインが無効化される(B03)。
  platformDefaults = {}
}

@NgModule({
  imports: [CommonModule],
  declarations: [WorkspaceTabComponent],
  providers: [
    ClaudeStatusService,
    // 単一インスタンスをツールバー(multi)と module 直注入(claude-new-tab の fallback)で共有する
    // ため、クラス token を先に provide し ToolbarButtonProvider は useExisting で同一実体を指す。
    NewWorkspaceButtonProvider,
    { provide: ToolbarButtonProvider, useExisting: NewWorkspaceButtonProvider, multi: true },
    { provide: HotkeyProvider, useClass: ClaudeHotkeyProvider, multi: true },
    { provide: ConfigProvider, useClass: ClaudeConfigProvider, multi: true },
  ],
})
export default class TabbyClaudeStatusModule {
  constructor (
    @Inject(AppService) private app: any,
    @Inject(HotkeysService) private hotkeys: any,
    @Inject(ClaudeStatusService) private status: ClaudeStatusService,  // inject で status を起動
    @Inject(NewWorkspaceButtonProvider) private workspaces: NewWorkspaceButtonProvider,
  ) {
    const guard = (name: string, fn: () => void): void => {
      try { fn() } catch (e) { console.error('[claude-status] setup failed:', name, e) }
    }
    guard('hotkey-subscribe', () => {
      this.hotkeys.hotkey$.subscribe((id: string) => {
        console.log('[claude-status] hotkey$:', id)
        if (id === HOTKEY_CLEAR_LINE) { this.sendToFocused(CTRL_U) }
        if (id === HOTKEY_REDRAW) { this.repaintFocused() }
        if (id === HOTKEY_NEW_TAB) { this.newTabSmart() }
      })
    })
    console.log('[claude-status] module constructor ran (2-tier model).')
  }

  // アクティブタブで今フォーカス中のペイン(claude 判定なしの「素の掴み」)。無ければ先頭。
  private focusedPane (): any {
    const tab: any = this.app.activeTab
    if (!tab) { return null }
    const panes = typeof tab.getAllTabs === 'function' ? tab.getAllTabs() : [tab]
    return panes.find((p: any) => p && p.hasFocus) || panes[0] || null
  }

  private sendToFocused (data: string): void {
    const target = this.focusedPane()
    if (target && typeof target.sendInput === 'function') { target.sendInput(data) }
  }

  // 文脈依存の新規タブ(Cmd+T 想定)。アクティブタブが WorkspaceTabComponent(duck-type: addPane を
  // 持つ)なら同 cwd ペインを1枚足す。そうでなければ新規 workspace を開く(dir 選択ダイアログ)。
  private newTabSmart (): void {
    const tab: any = this.app.activeTab
    if (tab && typeof tab.addPane === 'function') { tab.addPane() }
    else { this.workspaces.newWorkspace() }
  }

  // Tabby/xterm の描画だけを強制再構築する。pty/バッファには一切入力しない。
  // 「別 workspace へ切替→戻る」で CJK ghost が消える現象(=可視化時の full repaint)を、
  // 往復なしで再現するのが狙い(Tabby #6479)。glow/litPids ロジックとは独立。
  // どの経路が効くかは Tabby/xterm 版依存なので効きそうな順に多段で総当たり(全て try/catch)。
  private repaintFocused (): void {
    const pane = this.focusedPane()
    if (!pane) { console.warn('[claude-status] repaint: bail - no focused pane'); return }
    const frontend = pane.frontend
    const xterm = frontend && frontend.xterm
    if (!frontend || !xterm) {
      console.warn('[claude-status] repaint: bail - focused pane has no frontend.xterm')
      return
    }
    const core = xterm._core || frontend.xtermCore
    const renderService = core && core._renderService
    const rows = typeof xterm.rows === 'number' ? xterm.rows : 0
    const cols = typeof xterm.cols === 'number' ? xterm.cols : 0
    const ran: string[] = []
    const attempt = (name: string, fn: () => boolean): void => {
      try { if (fn()) { ran.push(name) } }
      catch (e) { console.warn('[claude-status] repaint step failed:', name, e) }
    }

    // 1. glyph atlas(テクスチャ)側の腐りを先に捨てる。全角 ghost の本命。
    attempt('xterm.clearTextureAtlas', () => {
      if (typeof xterm.clearTextureAtlas !== 'function') { return false }
      xterm.clearTextureAtlas(); return true
    })
    attempt('frontend.webGLAddon.clearTextureAtlas', () => {
      const a = frontend.webGLAddon
      if (!a || typeof a.clearTextureAtlas !== 'function') { return false }
      a.clearTextureAtlas(); return true
    })
    attempt('frontend.canvasAddon.clearTextureAtlas', () => {
      const a = frontend.canvasAddon
      if (!a || typeof a.clearTextureAtlas !== 'function') { return false }
      a.clearTextureAtlas(); return true
    })

    // 2. Tabby frontend 側に「再活性」経路があれば。
    attempt('frontend.reactivate', () => {
      if (typeof frontend.reactivate !== 'function') { return false }
      frontend.reactivate(); return true
    })

    // 3. 可視化時に実際に走る経路: renderService.clear() + handleResize(cols,rows)。
    attempt('renderService.clear', () => {
      if (!renderService || typeof renderService.clear !== 'function') { return false }
      renderService.clear(); return true
    })
    attempt('renderService.handleResize', () => {
      if (!renderService || typeof renderService.handleResize !== 'function' || !cols || !rows) { return false }
      renderService.handleResize(cols, rows); return true
    })

    // 4. public API の通常再描画。atlas クリア後に全行 refresh。
    attempt('xterm.refresh', () => {
      if (typeof xterm.refresh !== 'function' || !rows) { return false }
      xterm.refresh(0, rows - 1); return true
    })

    // 5. 次フレームでもう一度押す(layout 確定後でないと効かない版への保険)。
    requestAnimationFrame(() => {
      try { if (typeof xterm.refresh === 'function' && rows) { xterm.refresh(0, rows - 1) } }
      catch (e) { /* noop */ }
    })

    console.log('[claude-status] repaint focused pane:', ran.join(', ') || '(no repaint hooks matched)')
  }
}
