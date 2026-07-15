// CoordinatorRuntime の tmux+git worktree 実装。
// orca では daemon が PTY を所有する ── ivy では「実行の所有 = tmux」(既定路線)なので、
// coordinator が要求する4動詞(send/list/create/wait)+drift probe を tmux/git に翻訳する。
// 2026-07-08 の隔離喪失事故の教訓を全部ここに焼き込む:
//   - new-session は -A を使わない(既存 session に付くと -c が無視され隔離が壊れる)
//   - 作成後に pane の実 cwd を実測検証し、不一致なら作り直し→それでも駄目なら明示エラー
//   - worktree の base は「現 HEAD」(stale な origin/HEAD を配らない)
import { execFile, spawn } from 'node:child_process'
import { promisify } from 'node:util'
import { existsSync, mkdirSync, realpathSync } from 'node:fs'
import { basename, join } from 'node:path'
import type { CoordinatorRuntime } from './vendor/main/runtime/orchestration/coordinator.ts'
import type { WorktreeLineage } from './vendor/shared/worktree-lineage-types.ts'
import { LineageStore, TerminalStore } from './stores.ts'
import { ADE_DIR, HOOK_SETTINGS_PATH, WORKTREES_ROOT } from './paths.ts'

const run = promisify(execFile)

async function git(cwd: string, ...args: string[]): Promise<string> {
  const { stdout } = await run('git', ['-C', cwd, ...args], { timeout: 30_000 })
  return stdout.trim()
}

async function tmux(...args: string[]): Promise<string> {
  const { stdout } = await run('tmux', args, { timeout: 15_000 })
  return stdout.trim()
}

async function tmuxAlive(session: string): Promise<boolean> {
  try {
    await run('tmux', ['has-session', '-t', `${session}`], { timeout: 5_000 })
    return true
  } catch {
    return false
  }
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

// worktree 配下に cwd を張ったまま生き残る process を SIGTERM する。worktree remove の
// 前に呼ぶ ── worker が `sh .ivy/serve.sh` で立てた ivy-serve.py 等が、worktree 削除後も
// 消えたディレクトリを配信し続けポート枠を食う漏れの封じ(bugs/2026-07-10)。lsof の +D は
// 対象ディレクトリが在ることを要求する。lsof は一致0件でも非0終了するので失敗は握り潰す。
async function reapUnderCwd(dir: string): Promise<number[]> {
  let out = ''
  try {
    ;({ stdout: out } = await run('lsof', ['-nP', '-w', '-a', '-d', 'cwd', '+D', dir], { timeout: 10_000 }))
  } catch (e: any) {
    out = e?.stdout ?? '' // 一致はあるが一部 stat 不能でも非0 ── stdout は使う
  }
  const pids = [
    ...new Set(
      out
        .split('\n')
        .slice(1) // ヘッダ行(COMMAND PID ...)を捨てる
        .map((l) => Number(l.trim().split(/\s+/)[1]))
        .filter((n) => Number.isInteger(n) && n > 0),
    ),
  ]
  for (const pid of pids) {
    try {
      process.kill(pid, 'SIGTERM')
    } catch {
      /* 既に消えている */
    }
  }
  return pids
}

// session の view を配信していた ttyd を落とす。session 名は ttyd argv の末尾なので $ で
// 末尾固定し ivy-ade-w1 が ivy-ade-w10 を巻き込むのを防ぐ(bugs/2026-07-10 ttyd-port-pool)。
async function reapTtyd(session: string): Promise<void> {
  const pat = `ttyd.*-s ${session.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')}$`
  await run('pkill', ['-f', pat], { timeout: 5_000 }).catch(() => {})
}

export type TmuxRuntimeOptions = {
  repoRoot: string
  permissionMode?: string
  runId?: string
  coordinatorHandle?: string
  onLog?: (msg: string) => void
  // 'shell' = 生シェルの worker(bare-shell worker / e2e 用)。既定は claude を起動。
  workerLaunch?: 'claude' | 'shell'
  // worker の起動コマンドを差し替える(orca の複数 provider の器)。既定 = claude+hook 注入。
  // 指定時は hook/transcript(claude 固有)が効かない ── 状態は tmux 生存のみになる。
  workerCmd?: string
  // worker のモデル。既定 'opus'(owner 決定 2026-07-09: fable は token 消費が重い)。
  model?: string
  // worker の所有 main の tag(spawn/run の body.owner)。並列 main 時に watch_idle が
  // 自分の worker だけで起きるためのフィルタ键。未指定 = unowned(全 watcher が拾う)。
  owner?: string | null
}

export class TmuxRuntime implements CoordinatorRuntime {
  readonly repoRoot: string
  private permissionMode: string
  private runId?: string
  private coordinatorHandle?: string
  private workerLaunch: 'claude' | 'shell'
  private workerCmd?: string
  private model: string
  private owner: string | null
  private log: (msg: string) => void
  readonly terminals: TerminalStore
  readonly lineage: LineageStore
  // dispatch 時に coordinator から task 文脈が渡らないため、createTerminal の直近の
  // 呼び出し文脈(taskId)を系譜に刻めない ── orca 同様 orchestration 起源だけ記録し、
  // taskId は dispatch 後に server 側で補記する(recordTaskOnLineage)。
  constructor(opts: TmuxRuntimeOptions) {
    this.repoRoot = realpathSync(opts.repoRoot)
    this.permissionMode = opts.permissionMode ?? 'bypassPermissions'
    this.runId = opts.runId
    this.coordinatorHandle = opts.coordinatorHandle
    this.workerLaunch = opts.workerLaunch ?? 'claude'
    this.workerCmd = opts.workerCmd
    this.model = opts.model ?? 'opus'
    this.owner = opts.owner ?? null
    this.log = opts.onLog ?? (() => {})
    this.terminals = new TerminalStore()
    this.lineage = new LineageStore()
  }

  // ── worktree ──

  private async branchExists(branch: string): Promise<boolean> {
    try {
      await git(this.repoRoot, 'rev-parse', '--verify', '--quiet', `refs/heads/${branch}`)
      return true
    } catch {
      return false
    }
  }

  private async makeWorktree(name: string): Promise<{ path: string; branch: string }> {
    const repoName = basename(this.repoRoot)
    mkdirSync(join(WORKTREES_ROOT, repoName), { recursive: true })
    // dir とブランチ名の両方が空いている連番を選ぶ ── 中止後に残ったブランチと衝突しない
    // (bugs 2026-07-08: dir だけ見て採番し、前回の失敗が残したブランチと衝突した)
    let wtName = name
    let n = 1
    while (
      existsSync(join(WORKTREES_ROOT, repoName, wtName)) ||
      (await this.branchExists(`ade/${wtName}`))
    ) {
      n++
      wtName = `${name}-${n}`
    }
    const path = join(WORKTREES_ROOT, repoName, wtName)
    const branch = `ade/${wtName}`
    // base = 現 HEAD。origin/HEAD を優先すると stale remote で古い木を配る(bugs 2026-07-08)
    await git(this.repoRoot, 'worktree', 'add', '-b', branch, path, 'HEAD')
    // diff の基準を ivy-serve の規約(branch.<b>.base)で焼く ── /api/agentdiff がこれを読む
    const baseSha = await git(this.repoRoot, 'rev-parse', 'HEAD')
    await git(this.repoRoot, 'config', `branch.${branch}.base`, baseSha).catch(() => {})
    return { path: realpathSync(path), branch }
  }

  // ── CoordinatorRuntime ──

  async createTerminal(
    _worktreeSelector?: string,
    opts?: { command?: string; title?: string; worktreePath?: string }
  ): Promise<{ handle: string; worktreeId: string }> {
    const handle = this.terminals.nextHandle()
    const session = `ivy-ade-${handle}`
    // worktreePath 指定 = 既存 worktree に「追い agent」を立てる(orca の 1 worktree N agents)。
    // 新規 worktree は作らない ── 同じ checkout を複数 agent が共有する(orca と同じ)。
    let wt: string, branch: string
    if (opts?.worktreePath) {
      wt = realpathSync(opts.worktreePath)
      branch = await git(wt, 'rev-parse', '--abbrev-ref', 'HEAD')
    } else {
      const made = await this.makeWorktree(`ade-${handle}`)
      wt = made.path
      branch = made.branch
    }

    // 既存の同名 session は前世の残骸 ── 付き直すと -c が無視されるので必ず殺す
    if (await tmuxAlive(session)) {
      await tmux('kill-session', '-t', `${session}`)
    }

    // 作成→実 cwd 検証(不一致なら1回だけ作り直し、それでも駄目なら中止)
    let verified = false
    for (let attempt = 1; attempt <= 2 && !verified; attempt++) {
      await tmux('new-session', '-d', '-s', session, '-c', wt)
      await sleep(300)
      const paneCwd = await tmux('display-message', '-p', '-t', `${session}`, '#{pane_current_path}')
      if (realpathSync(paneCwd) === wt) {
        verified = true
      } else {
        this.log(`isolation check failed for ${session}: pane=${paneCwd} expected=${wt} (attempt ${attempt})`)
        await tmux('kill-session', '-t', `${session}`).catch(() => {})
      }
    }
    if (!verified) {
      // 中止時は自分が作った worktree とブランチの両方を戻す ── ブランチを残すと次回採番と衝突する。
      // 相乗り(worktreePath 指定)の時は自分の作成物ではないので触らない。
      if (!opts?.worktreePath) {
        await git(this.repoRoot, 'worktree', 'remove', '--force', wt).catch(() => {})
        await git(this.repoRoot, 'branch', '-D', branch).catch(() => {})
      }
      throw new Error(`隔離できないので中止: ${session} の cwd が worktree に固定できない`)
    }

    // mouse on ── ttyd 越しの xterm は自前の scrollback を持たず、tmux が全画面で握るため、
    // これが無いとホイールで端末履歴を遡れない(wheel が死ぬ)。mouse on で wheel が copy-mode に
    // 入り履歴を辿れる。TUI(claude)実行中はアプリ側へ mouse を渡すので共存する。
    await tmux('set-option', '-t', `${session}`, 'mouse', 'on').catch(() => {})
    // mouse on は tmux が選択を握るので、素の ⌘C(xterm 選択→クリップボード)が死ぬ。
    // ドラッグ選択の確定で pbcopy に流し、ブラウザと同じ macOS クリップボードへ入れる(同一ホスト)。
    // set-clipboard on は OSC52 経路も開ける。bind はサーバ global(冪等に上書き)。
    await tmux('set-option', '-t', `${session}`, 'set-clipboard', 'on').catch(() => {})
    // copy-pipe-no-clear: pbcopy へ流しつつ copy-mode を抜けない ── and-cancel だと確定時に
    // 一番下(live)へ飛んで、履歴を読みながらのコピーでスクロール位置を失う(owner 2026-07-11)。
    await tmux('bind-key', '-T', 'copy-mode', 'MouseDragEnd1Pane', 'send-keys', '-X', 'copy-pipe-no-clear', 'pbcopy').catch(() => {})
    await tmux('bind-key', '-T', 'copy-mode-vi', 'MouseDragEnd1Pane', 'send-keys', '-X', 'copy-pipe-no-clear', 'pbcopy').catch(() => {})

    // worker 起動: PATH 先頭に ade/bin(preamble の `orca` CLI shim)、hook 注入、許可モード。
    // shell モードは env だけ整えて生シェルのまま留まる(bare-shell worker / e2e)。
    const envPrefix = `export ADE_HANDLE=${handle}; export PATH="${join(ADE_DIR, 'bin')}:$PATH"; `
    if (this.workerLaunch === 'shell') {
      await tmux('send-keys', '-t', `${session}`, envPrefix, 'Enter')
    } else {
      const cmd = this.workerCmd ??
        `claude --settings ${HOOK_SETTINGS_PATH} --permission-mode ${this.permissionMode} --model ${this.model}`
      const launch = envPrefix + 'exec ' + cmd
      await tmux('send-keys', '-t', `${session}`, launch, 'Enter')
      // claude の TUI が入力を受けられるまで待つ(shell のままなら失敗)
      const ready = await this.waitForClaude(session, 25_000)
      if (!ready) {
        this.log(`warning: ${session} の claude 起動が確認できないまま進む(paste が落ちる可能性)`)
      }
    }

    this.terminals.set({
      handle,
      tmuxSession: session,
      repoRoot: this.repoRoot,
      worktreePath: wt,
      branch,
      createdAt: Date.now(),
      title: opts?.title ?? null,
      owner: this.owner
    })
    const lineage: WorktreeLineage = {
      worktreeId: branch,
      worktreeInstanceId: `${branch}@${Date.now()}`,
      parentWorktreeId: this.repoRoot,
      parentWorktreeInstanceId: this.repoRoot,
      origin: 'orchestration',
      capture: { source: 'orchestration-context', confidence: 'explicit' },
      ...(this.runId ? { orchestrationRunId: this.runId } : {}),
      ...(this.coordinatorHandle ? { coordinatorHandle: this.coordinatorHandle } : {}),
      createdAt: Date.now()
    }
    this.lineage.set(branch, lineage)
    this.log(`created terminal ${handle} (${session}) in ${wt} [${branch}]`)
    return { handle, worktreeId: branch }
  }

  private async waitForClaude(session: string, timeoutMs: number): Promise<boolean> {
    const deadline = Date.now() + timeoutMs
    while (Date.now() < deadline) {
      await sleep(1_000)
      if (!(await tmuxAlive(session))) {
        return false
      }
      const cmd = await tmux('display-message', '-p', '-t', `${session}`, '#{pane_current_command}')
        .catch(() => '')
      if (cmd && !/^(zsh|bash|sh|fish)$/.test(cmd)) {
        // プロセスは claude に替わった。TUI の描画をひと呼吸待つ
        await sleep(2_500)
        return true
      }
    }
    return false
  }

  async sendTerminal(handle: string, action: { text?: string; enter?: boolean }): Promise<unknown> {
    const rec = this.terminals.get(handle)
    if (!rec) {
      throw new Error(`unknown terminal handle: ${handle}`)
    }
    if (!(await tmuxAlive(rec.tmuxSession))) {
      throw new Error(`terminal ${handle} (${rec.tmuxSession}) is not alive`)
    }
    if (action.text) {
      // 複数行 preamble は bracketed paste で1回で入れる(send-keys -l は改行で送信が走る)
      await new Promise<void>((resolve, reject) => {
        const p = spawn('tmux', ['load-buffer', '-b', 'ade-paste', '-'], { stdio: ['pipe', 'ignore', 'pipe'] })
        p.on('error', reject)
        p.on('close', (code) => (code === 0 ? resolve() : reject(new Error(`load-buffer exit ${code}`))))
        p.stdin.end(action.text)
      })
      await tmux('paste-buffer', '-p', '-b', 'ade-paste', '-t', `${rec.tmuxSession}`)
      await sleep(400)
    }
    if (action.enter) {
      await tmux('send-keys', '-t', `${rec.tmuxSession}`, 'Enter')
    }
    return { ok: true }
  }

  async listTerminals(
    _worktreeSelector?: string,
    _limit?: number
  ): Promise<{ terminals: { handle: string; worktreeId: string; connected: boolean; writable: boolean }[] }> {
    const out: { handle: string; worktreeId: string; connected: boolean; writable: boolean }[] = []
    for (const rec of this.terminals.byRepo(this.repoRoot)) {
      const alive = await tmuxAlive(rec.tmuxSession)
      if (alive) {
        out.push({ handle: rec.handle, worktreeId: rec.branch, connected: true, writable: true })
      }
    }
    return { terminals: out }
  }

  async waitForTerminal(
    handle: string,
    options?: { condition?: string; timeoutMs?: number }
  ): Promise<{ handle: string; condition: string }> {
    const rec = this.terminals.get(handle)
    if (!rec) {
      throw new Error(`unknown terminal handle: ${handle}`)
    }
    const deadline = Date.now() + (options?.timeoutMs ?? 10_000)
    while (Date.now() < deadline) {
      if (await tmuxAlive(rec.tmuxSession)) {
        return { handle, condition: options?.condition ?? 'alive' }
      }
      await sleep(500)
    }
    throw new Error(`waitForTerminal timeout: ${handle}`)
  }

  // coordinator の stale-base guard 用。upstream が無い repo(ローカルのみ)は
  // probe 不能 = null を返し、guard は inert log を出して進む(orca §7.4 と同じ扱い)
  async probeWorktreeDrift(
    _worktreeSelector: string
  ): Promise<{ base: string; behind: number; recentSubjects: string[] } | null> {
    let upstream: string
    try {
      upstream = await git(this.repoRoot, 'rev-parse', '--abbrev-ref', '@{upstream}')
    } catch {
      return null
    }
    await git(this.repoRoot, 'fetch', '--quiet').catch(() => {})
    const behind = Number(await git(this.repoRoot, 'rev-list', '--count', `HEAD..${upstream}`)) || 0
    const recentSubjects =
      behind > 0
        ? (await git(this.repoRoot, 'log', '--format=%s', '-5', `HEAD..${upstream}`)).split('\n').filter(Boolean)
        : []
    return { base: upstream, behind, recentSubjects }
  }

  // ── 採用と回収(orca の PR 型を remote 無し repo へ翻訳: 採用 = parent への no-ff merge)──

  async adopt(branch: string, message: string): Promise<string> {
    const dirty = await git(this.repoRoot, 'status', '--porcelain')
    if (dirty) {
      throw new Error(`parent repo is dirty; commit or stash before adopting ${branch}`)
    }
    await git(this.repoRoot, 'merge', '--no-ff', branch, '-m', message)
    return git(this.repoRoot, 'rev-parse', 'HEAD')
  }

  async cleanup(handle: string, force = false): Promise<void> {
    const rec = this.terminals.get(handle)
    if (!rec) {
      throw new Error(`unknown terminal handle: ${handle}`)
    }
    if (await tmuxAlive(rec.tmuxSession)) {
      await tmux('kill-session', '-t', `${rec.tmuxSession}`)
    }
    // session を殺したら、その view を配信していた ttyd も対で落とす ── 残すと死んだ
    // session を待つ残骸が端末ポート枠(8091-8099)を食う(bugs/2026-07-10 ttyd-port-pool)。
    await reapTtyd(rec.tmuxSession)
    // 同じ worktree を共有する agent が他に居れば session だけ回収し、worktree は残す
    const sharers = this.terminals.all().filter((t) => t.handle !== handle && t.worktreePath === rec.worktreePath)
    if (sharers.length > 0) {
      this.terminals.remove(handle)
      this.log(`cleaned up ${handle} (session only — worktree shared with ${sharers.map((s) => s.handle).join(',')})`)
      return
    }
    if (existsSync(rec.worktreePath)) {
      // 未 commit の変更が残る worktree は既定で守る(orca の removal-safety の趣旨)
      const dirty = await git(rec.worktreePath, 'status', '--porcelain').catch(() => '')
      if (dirty && !force) {
        throw new Error(`worktree has uncommitted changes; pass force to remove: ${rec.worktreePath}`)
      }
      // worktree を消す前に、その中に cwd を張った process(worker が立てた serve 等)を落とす。
      const reaped = await reapUnderCwd(rec.worktreePath)
      if (reaped.length) {
        this.log(`reaped ${reaped.length} orphan process(es) rooted in ${rec.worktreePath}: ${reaped.join(',')}`)
      }
      const args = ['worktree', 'remove', rec.worktreePath]
      if (force || dirty) {
        args.splice(2, 0, '--force')
      }
      await git(this.repoRoot, ...args)
    }
    this.terminals.remove(handle)
    this.lineage.remove(rec.branch)
    this.log(`cleaned up ${handle} (${rec.tmuxSession}, ${rec.worktreePath})`)
  }
}
