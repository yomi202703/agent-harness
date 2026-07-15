// ADE daemon ── orca の「殻(UI)と daemon の2階建て」の daemon 側に相当。
// 台帳(OrchestrationDb・逐語 vendored)を単一プロセスで所有し、HTTP(127.0.0.1)で
// 3種類の客に口を開ける:
//   - workbench(:8090 の ivy-serve が /api/ade/* を proxy)── 台帳の可視化と操作
//   - worker CLI(ade/bin/orca)── preamble が指示する send / check / ask
//   - agent hook(claude --settings 注入)── 状態は「報告させる」(orca ②: 推論しない)
// 起動: node ade/server.ts(ivy-serve が detached spawn で常駐化・orca production-launcher 相当)
import { createServer, type IncomingMessage, type ServerResponse } from 'node:http'
import { randomBytes } from 'node:crypto'
import { spawnSync } from 'node:child_process'
import { writeFileSync, chmodSync, existsSync, readFileSync, readdirSync, statSync, renameSync, appendFileSync, mkdirSync } from 'node:fs'
import { homedir } from 'node:os'
import { join } from 'node:path'
import { OrchestrationDb } from './vendor/main/runtime/orchestration/db.ts'
import { Coordinator } from './vendor/main/runtime/orchestration/coordinator.ts'
import { formatMessageBanner } from './vendor/main/runtime/orchestration/formatter.ts'
import { parseAgentHookEndpointFile } from './vendor/shared/agent-hook-endpoint-file.ts'
import { ORCA_HOOK_PROTOCOL_VERSION } from './vendor/shared/agent-hook-types.ts'
import { TmuxRuntime } from './runtime.ts'
import { TerminalStore, LineageStore } from './stores.ts'
import {
  ADE_HOME, ADE_PORT, ADE_DIR, DB_PATH, DAEMON_PID,
  ENDPOINT_ENV_PATH, HOOK_SETTINGS_PATH, HOOK_POST_SH, WORKER_LEDGER, VAULT_DIR, ensureAdeHome
} from './paths.ts'

// worker preamble ── /spawn が prompt に自動前置する canonical な定型枠(templates/worker-preamble.md)。
// タスク固有の目的だけを main が書き、worktree 規約・禁止線・報告/質問経路はここに一本化する。
const PREAMBLE_PATH = join(ADE_DIR, '..', 'templates', 'worker-preamble.md')
// PreToolUse guard 本体(templates/worker-guard.sh)── canonical な禁止線の機械化。
const WORKER_GUARD_PATH = join(ADE_DIR, '..', 'templates', 'worker-guard.sh')

ensureAdeHome()
const db = new OrchestrationDb(DB_PATH)

// ── endpoint.env(orca の変数名を逐語使用 ── vendored parser と対)──

function ensureEndpointFile(): { port: string; token: string } {
  if (existsSync(ENDPOINT_ENV_PATH)) {
    try {
      const ep = parseAgentHookEndpointFile(readFileSync(ENDPOINT_ENV_PATH, 'utf-8'))
      if (ep.port === String(ADE_PORT)) {
        return { port: ep.port, token: ep.token }
      }
    } catch {
      // 壊れていれば作り直す
    }
  }
  const token = randomBytes(16).toString('hex')
  writeFileSync(
    ENDPOINT_ENV_PATH,
    `ORCA_AGENT_HOOK_PORT=${ADE_PORT}\nORCA_AGENT_HOOK_TOKEN=${token}\n` +
    `ORCA_AGENT_HOOK_ENV=ivy-ade\nORCA_AGENT_HOOK_VERSION=${ORCA_HOOK_PROTOCOL_VERSION}\n`
  )
  chmodSync(ENDPOINT_ENV_PATH, 0o600)
  return { port: String(ADE_PORT), token }
}

const { token: TOKEN } = ensureEndpointFile()

// hook 注入物(claude --settings で外置き ── worker worktree の diff を汚さない)
function ensureHookAssets(): void {
  writeFileSync(HOOK_POST_SH, `#!/bin/sh
# ADE hook relay: claude code の hook event を daemon に報告する(orca ②「状態は報告させる」)
EV="$1"
[ -f "${ENDPOINT_ENV_PATH}" ] || exit 0
. "${ENDPOINT_ENV_PATH}"
# stdin は EOF まで全量吸ってから先頭を切る ── head -c 2000 は 2000B で pipe を閉じ、
# 大きい hook payload を書く claude 側に SIGPIPE/EPIPE を出して event を落とす(2026-07-14 修正)。
# python3 の read() が EOF まで drain し [:2000] で truncate。python3 不在時は cat で drain してから空に。
BODY=$(python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()[:2000]))' 2>/dev/null || (cat >/dev/null 2>&1; echo '""'))
curl -s -m 2 -X POST "http://127.0.0.1:\${ORCA_AGENT_HOOK_PORT}/hook" \\
  -H "X-ADE-Token: \${ORCA_AGENT_HOOK_TOKEN}" -H 'Content-Type: application/json' \\
  --data-binary "{\\"event\\":\\"$EV\\",\\"handle\\":\\"\${ADE_HANDLE:-}\\",\\"cwd\\":\\"$PWD\\",\\"stdin\\":$BODY}" \\
  >/dev/null 2>&1
exit 0
`)
  chmodSync(HOOK_POST_SH, 0o755)
  const hook = (ev: string) => [{ hooks: [{ type: 'command', command: `sh ${HOOK_POST_SH} ${ev}` }] }]
  writeFileSync(HOOK_SETTINGS_PATH, JSON.stringify({
    hooks: {
      SessionStart: hook('SessionStart'),
      UserPromptSubmit: hook('UserPromptSubmit'),
      PostToolUse: hook('PostToolUse'),
      Notification: hook('Notification'),
      Stop: hook('Stop'),
      // PreToolUse guard = 禁止線の機械化(canonical: templates/worker-guard.sh・exit 2 で block)
      PreToolUse: [{ matcher: 'Bash', hooks: [{ type: 'command', command: `sh ${WORKER_GUARD_PATH}` }] }]
    }
  }, null, 2))
}
ensureHookAssets()

// ── Automations(orca の Automations の写し)── 定期 spec を台帳に積んで run する。
// 真実は ~/.ivy-ade/automations.json。tick は daemon 内 60秒(orca の scheduler 相当)。

type Automation = {
  id: string
  name: string
  spec: string
  repoRoot: string
  intervalMin: number
  enabled: boolean
  lastRunAt: number | null
  lastRunId: string | null
}
const AUTOMATIONS_PATH = `${ADE_HOME}/automations.json`

// ── projects 永続 registry(orca の登録 repo の写し・2026-07-09)──
// Projects は「生きている worker」から導出しない ── worker を掃除しても repo は残る。
// 登録経路: 明示(POST /project)と spawn/run 時の自動登録。
const PROJECTS_PATH = `${ADE_HOME}/projects.json`
function loadProjects(): string[] {
  try { return JSON.parse(readFileSync(PROJECTS_PATH, 'utf-8')) as string[] } catch { return [] }
}
function saveProjects(paths: string[]): void {
  writeFileSync(PROJECTS_PATH + '.tmp', JSON.stringify(paths, null, 2))
  renameSync(PROJECTS_PATH + '.tmp', PROJECTS_PATH)
}
function registerProject(root: string): void {
  const r = root.replace(/\/$/, '')
  if (!r || !existsSync(r)) return
  // worktree は project ではない ── 変種検証 server(worktree から立てた ivy-serve)の
  // scope mount が自動登録してくると共有 registry が汚れる(2026-07-09 実測: ade-w3-2 が混入)
  if (r.includes('/ivy-worktrees/')) return
  const list = loadProjects()
  if (!list.includes(r)) { list.push(r); saveProjects(list) }
}

function loadAutomations(): Automation[] {
  try {
    return JSON.parse(readFileSync(AUTOMATIONS_PATH, 'utf-8')) as Automation[]
  } catch {
    return []
  }
}
function saveAutomations(list: Automation[]): void {
  writeFileSync(AUTOMATIONS_PATH + '.tmp', JSON.stringify(list, null, 2))
  renameSync(AUTOMATIONS_PATH + '.tmp', AUTOMATIONS_PATH)
}
function automationTick(): void {
  const list = loadAutomations()
  let dirty = false
  for (const a of list) {
    if (!a.enabled) continue
    const due = !a.lastRunAt || Date.now() - a.lastRunAt >= a.intervalMin * 60_000
    if (!due) continue
    // 前回の run がまだ生きていれば飛ばす(重複起動しない)
    const prev = a.lastRunId ? runs.get(a.lastRunId) : undefined
    if (prev && !prev.done) continue
    try {
      db.createTask({ spec: a.spec, taskTitle: `⏱ ${a.name}`, createdByTerminalHandle: 'automation' })
      const holder = startRun({ spec: `automation: ${a.name}`, repoRoot: a.repoRoot, maxConcurrent: 1 })
      a.lastRunAt = Date.now()
      a.lastRunId = holder.runId
      dirty = true
      console.log(`[automation] fired ${a.name} -> ${holder.runId}`)
    } catch (err) {
      console.log(`[automation] ${a.name} failed to fire: ${err}`)
    }
  }
  if (dirty) saveAutomations(list)
}
setInterval(automationTick, 60_000)

// ── agent 状態(報告の写像・揮発でよい: 真実は event の到着そのもの)──

type AgentState = { handle: string; state: string; at: number; event: string }
const agentStates = new Map<string, AgentState>()

// worker 台帳 ── model×harness の効果測定用 1行 JSONL(spawn/adopt/cleanup)。
function ledger(entry: Record<string, unknown>): void {
  try {
    appendFileSync(WORKER_LEDGER, JSON.stringify({ at: Date.now(), ...entry }) + '\n')
  } catch { /* 台帳は API を壊さない */ }
}

// ── AI Vault-lite ── 終了/回収済み worker の durable snapshot(transcript+diff)。
// worktree は cleanup で消え、branch は adopt で親に融ける ── 消える前に写す。

type TranscriptEv = { kind: string; text?: string; name?: string; detail?: string; ok?: boolean }

// worktree に紐づく Claude Code session JSONL(~/.claude/projects/<munged-cwd>/*.jsonl)を
// 描画可能なイベント列へ要約する。真実は JSONL(Claude Code 所有)・ここは読むだけ。
// GET /transcript と Vault snapshot の共有実装(2026-07-14 に inline から切り出し)。
function readTranscript(worktreePath: string):
  { events: TranscriptEv[]; model: string; sessionFile: string } | { events: []; note: string } {
  const munged = worktreePath.replace(/[/.]/g, '-')
  const dir = join(homedir(), '.claude', 'projects', munged)
  if (!existsSync(dir)) return { events: [], note: 'session がまだ無い(agent が起動中か)' }
  const files = readdirSync(dir).filter((f) => f.endsWith('.jsonl'))
    .map((f) => ({ f: join(dir, f), m: statSync(join(dir, f)).mtimeMs }))
    .sort((a, b) => b.m - a.m)
  if (!files.length) return { events: [], note: 'session がまだ無い' }
  const raw = readFileSync(files[0].f, 'utf-8').split('\n').filter(Boolean)
  const events: TranscriptEv[] = []
  const toolById = new Map<string, TranscriptEv>()
  let model = ''
  for (const line of raw) {
    let d: Record<string, unknown>
    try { d = JSON.parse(line) } catch { continue }
    const type = d.type
    const msg = d.message as { role?: string; model?: string; content?: unknown } | undefined
    if (type === 'user' && msg) {
      const content = msg.content
      if (typeof content === 'string') {
        if (!content.startsWith('<')) events.push({ kind: 'user', text: content.slice(0, 2000) })
        continue
      }
      for (const block of (content as { type: string; content?: unknown; tool_use_id?: string; is_error?: boolean }[]) ?? []) {
        if (block.type === 'tool_result' && block.tool_use_id) {
          const t = toolById.get(block.tool_use_id)
          if (t) {
            t.ok = !block.is_error
            const c = block.content
            const s = typeof c === 'string' ? c
              : Array.isArray(c) ? c.map((x) => (x as { text?: string }).text ?? '').join(' ') : ''
            t.detail = (t.detail ? t.detail + ' — ' : '') + s.replace(/\s+/g, ' ').slice(0, 160)
          }
        } else if (block.type === 'text') {
          const s = String((block as { text?: string }).text ?? '')
          if (s && !s.startsWith('<')) events.push({ kind: 'user', text: s.slice(0, 2000) })
        }
      }
    } else if (type === 'assistant' && msg) {
      if (msg.model) model = msg.model
      for (const block of (msg.content as { type: string; text?: string; name?: string; id?: string; input?: Record<string, unknown> }[]) ?? []) {
        if (block.type === 'text' && block.text) {
          events.push({ kind: 'assistant', text: block.text.slice(0, 4000) })
        } else if (block.type === 'tool_use') {
          const input = block.input ?? {}
          let name = block.name ?? 'Tool'
          let detail = ''
          if (name === 'Bash') {
            detail = String(input.description ?? input.command ?? '').split('\n')[0].slice(0, 120)
          } else if (name === 'Read' || name === 'Edit' || name === 'Write') {
            detail = String(input.file_path ?? '').split('/').slice(-2).join('/')
            if (name === 'Edit' || name === 'Write') {
              const oldS = String(input.old_string ?? ''), newS = String(input.new_string ?? input.content ?? '')
              const del = oldS ? oldS.split('\n').length : 0
              const add = newS ? newS.split('\n').length : 0
              detail += `  +${add} −${del}`
            }
          } else {
            detail = JSON.stringify(input).slice(0, 100)
          }
          const ev: TranscriptEv = { kind: 'tool', name, detail }
          events.push(ev)
          if (block.id) toolById.set(block.id, ev)
        } else if (block.type === 'thinking') {
          events.push({ kind: 'thinking' })
        }
      }
    }
  }
  // thinking は最後の1個だけ意味を持つ(進行中表示)── 途中のは落とす
  const compact = events.filter((e, i) => e.kind !== 'thinking' || i === events.length - 1)
  return { events: compact, model, sessionFile: files[0].f }
}

// branch の親からの寄与(committed 分)。adopt の merge で branch が親に融ける前に呼ぶ
// ── 融けた後は merge-base HEAD branch = branch tip となり base..branch が空になる。
function captureBranchDiff(repoRoot: string, branch: string | null): string {
  if (!repoRoot || !branch) return ''
  try {
    const mb = spawnSync('git', ['-C', repoRoot, 'merge-base', 'HEAD', branch], { encoding: 'utf-8' })
    if (mb.status !== 0) return ''
    const base = mb.stdout.trim()
    const d = spawnSync('git', ['-C', repoRoot, 'diff', `${base}..${branch}`], { encoding: 'utf-8', maxBuffer: 16_000_000 })
    return d.status === 0 ? (d.stdout ?? '').slice(0, 400_000) : ''
  } catch { return '' }
}

// worktree の working tree 差分(未 commit・untracked 込み)。force cleanup で消える作業を写す。
function captureWorktreeDiff(worktreePath: string): string {
  if (!worktreePath || !existsSync(worktreePath)) return ''
  try {
    let patch = spawnSync('git', ['-C', worktreePath, 'diff'], { encoding: 'utf-8', maxBuffer: 16_000_000 }).stdout ?? ''
    const unt = spawnSync('git', ['-C', worktreePath, 'ls-files', '--others', '--exclude-standard'], { encoding: 'utf-8' }).stdout ?? ''
    for (const u of unt.split('\n').filter(Boolean)) {
      const p = spawnSync('git', ['-C', worktreePath, 'diff', '--no-index', '--', '/dev/null', u], { encoding: 'utf-8', maxBuffer: 8_000_000 })
      patch += (patch ? '\n' : '') + (p.stdout ?? '')
    }
    return patch.slice(0, 400_000)
  } catch { return '' }
}

type VaultRec = { handle: string; repoRoot?: string; worktreePath?: string; branch?: string | null }

// snapshot を vault/<handle>/ へ写す(meta.json 追記マージ・transcript.json・*.patch)。
// vault は生成物 ── API を壊さない(try/catch)。
function writeVault(rec: VaultRec, reason: string,
  parts: { committedDiff?: string; uncommittedDiff?: string }): void {
  try {
    const dir = join(VAULT_DIR, rec.handle)
    mkdirSync(dir, { recursive: true })
    const metaPath = join(dir, 'meta.json')
    let meta: Record<string, unknown> = {}
    if (existsSync(metaPath)) { try { meta = JSON.parse(readFileSync(metaPath, 'utf-8')) } catch { /* 壊れは上書き */ } }
    const t = rec.worktreePath ? readTranscript(rec.worktreePath) : { events: [] as TranscriptEv[] }
    const model = ('model' in t && t.model) ? t.model : (meta.model as string | undefined)
    meta = {
      ...meta,
      handle: rec.handle,
      repoRoot: rec.repoRoot ?? meta.repoRoot,
      worktreePath: rec.worktreePath ?? meta.worktreePath,
      branch: rec.branch ?? meta.branch,
      ...(model ? { model } : {}),
      lastReason: reason,
      [`${reason}At`]: Date.now()
    }
    writeFileSync(metaPath, JSON.stringify(meta, null, 2))
    if ('events' in t && t.events.length) writeFileSync(join(dir, 'transcript.json'), JSON.stringify(t.events))
    if (parts.committedDiff) writeFileSync(join(dir, 'committed.patch'), parts.committedDiff)
    if (parts.uncommittedDiff) writeFileSync(join(dir, 'uncommitted.patch'), parts.uncommittedDiff)
  } catch { /* vault は API を壊さない */ }
}

// worker-ledger.jsonl を handle でライフサイクル record へ畳み、vault snapshot の有無を合流する。
function vaultList(): Array<Record<string, unknown>> {
  const byHandle = new Map<string, Record<string, unknown>>()
  try {
    const lines = readFileSync(WORKER_LEDGER, 'utf-8').split('\n').filter(Boolean)
    for (const line of lines) {
      let e: Record<string, unknown>
      try { e = JSON.parse(line) } catch { continue }
      const h = String(e.handle ?? '')
      if (!h) continue
      const cur = byHandle.get(h) ?? { handle: h }
      const ev = String(e.ev ?? '')
      if (ev === 'spawn') {
        cur.spawnAt = e.at; cur.repoRoot = e.repoRoot; cur.branch = e.branch
        cur.model = e.model; cur.worktreePath = e.worktreePath; cur.taskId = e.taskId; cur.owner = e.owner
      } else if (ev === 'adopt') { cur.adoptedAt = e.at; cur.head = e.head; if (!cur.branch) cur.branch = e.branch }
      else if (ev === 'cleanup') { cur.cleanedAt = e.at; cur.force = e.force }
      byHandle.set(h, cur)
    }
  } catch { /* 台帳無し = 空 */ }
  return [...byHandle.values()].map((r) => ({
    ...r,
    hasSnapshot: existsSync(join(VAULT_DIR, String(r.handle)))
  })).sort((a, b) => Number(b.spawnAt ?? 0) - Number(a.spawnAt ?? 0))
}

// 単一 worker の vault 中身(meta + transcript events + patch 本文)。
function vaultDetail(handle: string): Record<string, unknown> | null {
  const dir = join(VAULT_DIR, handle)
  if (!existsSync(dir)) return null
  const read = (f: string) => { try { return readFileSync(join(dir, f), 'utf-8') } catch { return '' } }
  let meta: Record<string, unknown> = {}
  try { meta = JSON.parse(read('meta.json') || '{}') } catch { /* noop */ }
  let events: unknown[] = []
  try { events = JSON.parse(read('transcript.json') || '[]') } catch { /* noop */ }
  return { meta, events, committedDiff: read('committed.patch'), uncommittedDiff: read('uncommitted.patch') }
}
const EVENT_STATE: Record<string, string> = {
  SessionStart: 'listening',
  UserPromptSubmit: 'working',
  PostToolUse: 'working',
  Notification: 'permission',
  Stop: 'waiting'
}

// ── coordinator run の所有 ──

type RunHolder = {
  runId: string
  coordinator: Coordinator
  runtime: TmuxRuntime
  repoRoot: string
  log: string[]
  done: boolean
  result?: unknown
  error?: string
}
const runs = new Map<string, RunHolder>()

function startRun(opts: {
  spec: string
  repoRoot: string
  maxConcurrent?: number
  permissionMode?: string
  pollIntervalMs?: number
  workerLaunch?: 'claude' | 'shell'
  workerCmd?: string
  model?: string
  owner?: string
}): RunHolder {
  const coordinatorHandle = 'coordinator'
  const row = db.createCoordinatorRun({
    spec: opts.spec,
    coordinatorHandle,
    pollIntervalMs: opts.pollIntervalMs ?? 2000
  })
  const log: string[] = []
  const onLog = (m: string) => {
    log.push(`${new Date().toISOString()} ${m}`)
    if (log.length > 500) {
      log.splice(0, log.length - 500)
    }
    console.log(`[run ${row.id}] ${m}`)
  }
  registerProject(opts.repoRoot)
  const runtime = new TmuxRuntime({
    repoRoot: opts.repoRoot,
    permissionMode: opts.permissionMode ?? 'bypassPermissions',
    runId: row.id,
    coordinatorHandle,
    ...(opts.workerLaunch ? { workerLaunch: opts.workerLaunch } : {}),
    ...(opts.workerCmd ? { workerCmd: opts.workerCmd } : {}),
    ...(opts.model ? { model: opts.model } : {}),
    ...(opts.owner ? { owner: opts.owner } : {}),
    onLog
  })
  const coordinator = new Coordinator(db, runtime, {
    spec: opts.spec,
    coordinatorHandle,
    maxConcurrent: opts.maxConcurrent ?? 3,
    pollIntervalMs: opts.pollIntervalMs ?? 2000,
    worktree: opts.repoRoot,
    onLog
  })
  const holder: RunHolder = { runId: row.id, coordinator, runtime, repoRoot: opts.repoRoot, log, done: false }
  runs.set(row.id, holder)
  coordinator
    .runFromExistingRun(row.id)
    .then((result) => {
      holder.done = true
      holder.result = result
      onLog(`run finished: ${JSON.stringify({ status: (result as { status: string }).status })}`)
    })
    .catch((err) => {
      holder.done = true
      holder.error = err instanceof Error ? err.message : String(err)
      onLog(`run crashed: ${holder.error}`)
    })
  return holder
}

// ── ports 検出(orca の Ports 面〔statusbar Plug+右バー Ports タブ〕のデータ源)──
// 各 terminal の tmux pane pid から祖先表(ps)を辿り、lsof の LISTEN と突き合わせる。
// daemon 化して親子が切れた dev server は「cwd が worktree 配下か」で当てる
// (実測 2026-07-09: `&` で detach した listener は launchd に reparent され tree では拾えない)。
// lsof/ps/tmux は毎回叩くと重いので短期キャッシュ(UI ポーリング対策)。真実は OS の観測そのもの。

type PortRow = {
  handle: string
  port: number
  pid: number
  command: string
  via: 'tree' | 'cwd'
  worktreePath: string
  branch: string
  title: string | null
}
const portsCache: { at: number; rows: PortRow[] } = { at: 0, rows: [] }

async function detectPorts(): Promise<PortRow[]> {
  if (Date.now() - portsCache.at < 4_000) {
    return portsCache.rows
  }
  const { execFile } = await import('node:child_process')
  const { promisify } = await import('node:util')
  const runFile = promisify(execFile)
  // lsof は「該当なし = exit 1」なのでエラー扱いしない(stdout をそのまま使う)
  const sh = (cmd: string, args: string[]) =>
    runFile(cmd, args, { timeout: 10_000 }).then((r) => r.stdout)
      .catch((e: { stdout?: string }) => e.stdout ?? '')
  const terminals = new TerminalStore().all()
  const rows: PortRow[] = []
  if (terminals.length > 0) {
    // tmux: pane pid → terminal(list-panes -a を唯一の観測点にする ── ivy-serve と同じ規約)
    const bySession = new Map(terminals.map((t) => [t.tmuxSession, t]))
    const paneOwner = new Map<number, (typeof terminals)[number]>()
    for (const line of (await sh('tmux', ['list-panes', '-a', '-F', '#{session_name}\t#{pane_pid}'])).split('\n')) {
      const [sess, pid] = line.split('\t')
      const t = sess ? bySession.get(sess) : undefined
      if (t && pid) {
        paneOwner.set(Number(pid), t)
      }
    }
    // ps: pid → ppid(祖先を辿る表)
    const parentOf = new Map<number, number>()
    for (const line of (await sh('ps', ['-axo', 'pid=,ppid='])).split('\n')) {
      const m = line.trim().match(/^(\d+)\s+(\d+)$/)
      if (m) {
        parentOf.set(Number(m[1]), Number(m[2]))
      }
    }
    // lsof: LISTEN している pid/command/port(-F 機械可読・IPv4/IPv6 重複は Set で畳む)
    type Listener = { pid: number; command: string; ports: Set<number> }
    const listeners: Listener[] = []
    let cur: Listener | null = null
    for (const line of (await sh('lsof', ['-nP', '-iTCP', '-sTCP:LISTEN', '-Fpcn'])).split('\n')) {
      if (line[0] === 'p') {
        cur = { pid: Number(line.slice(1)), command: '', ports: new Set() }
        listeners.push(cur)
      } else if (line[0] === 'c' && cur) {
        cur.command = line.slice(1)
      } else if (line[0] === 'n' && cur) {
        const p = Number(line.slice(line.lastIndexOf(':') + 1))
        if (p) {
          cur.ports.add(p)
        }
      }
    }
    const push = (t: (typeof terminals)[number], l: Listener, via: 'tree' | 'cwd') => {
      for (const port of l.ports) {
        rows.push({
          handle: t.handle, port, pid: l.pid, command: l.command, via,
          worktreePath: t.worktreePath, branch: t.branch, title: t.title
        })
      }
    }
    // 1st pass: 祖先チェーンが pane pid に届く listener(生きた子孫)
    const unmatched: Listener[] = []
    for (const l of listeners) {
      let pid = l.pid
      let hit: (typeof terminals)[number] | undefined
      for (let hop = 0; hop < 25 && pid > 1 && !hit; hop++) {
        hit = paneOwner.get(pid)
        pid = parentOf.get(pid) ?? 0
      }
      if (hit) {
        push(hit, l, 'tree')
      } else {
        unmatched.push(l)
      }
    }
    // 2nd pass: 切れた listener は cwd で当てる(最長一致 ── 入れ子 worktree の誤帰属を防ぐ)
    if (unmatched.length > 0) {
      const cwdOf = new Map<number, string>()
      let cp = 0
      for (const line of (await sh('lsof', ['-a', '-p', unmatched.map((l) => l.pid).join(','), '-d', 'cwd', '-Fpn'])).split('\n')) {
        if (line[0] === 'p') {
          cp = Number(line.slice(1))
        } else if (line[0] === 'n') {
          cwdOf.set(cp, line.slice(1))
        }
      }
      for (const l of unmatched) {
        const cwd = cwdOf.get(l.pid) ?? ''
        const t = terminals
          .filter((t2) => cwd === t2.worktreePath || cwd.startsWith(t2.worktreePath + '/'))
          .sort((a, b) => b.worktreePath.length - a.worktreePath.length)[0]
        if (t) {
          push(t, l, 'cwd')
        }
      }
    }
  }
  rows.sort((a, b) => a.port - b.port || a.handle.localeCompare(b.handle))
  portsCache.at = Date.now()
  portsCache.rows = rows
  return rows
}

// ── HTTP ──

function readBody(req: IncomingMessage): Promise<string> {
  return new Promise((resolve, reject) => {
    const chunks: Buffer[] = []
    let size = 0
    req.on('data', (c: Buffer) => {
      size += c.length
      if (size > 2_000_000) {
        reject(new Error('body too large'))
        req.destroy()
        return
      }
      chunks.push(c)
    })
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf-8')))
    req.on('error', reject)
  })
}

function send(res: ServerResponse, code: number, value: unknown): void {
  const body = JSON.stringify(value)
  res.writeHead(code, { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(body) })
  res.end(body)
}

async function stateSnapshot(): Promise<unknown> {
  const terminals = new TerminalStore()
  const lineage = new LineageStore()
  // 亡霊掃除 ── cleanup 済み・tmux が死んだ handle が waiting/permission のまま agentStates に残り、
  // watch_idle を偽起床させる(bugs/2026-07-10_ade-state-retains-dead-tmux-ghosts.md)。
  // 台帳(terminals.json)に無い handle は即 drop、あるものは has-session 突合(=で完全一致・prefix 誤爆防止)。
  // stale-drop(経過時間)案は長考 worker を誤 drop しうるため不採用。
  // terminal ごとに「生きているか」を判定 ── tmux session が死んでいる、または worktree 隔離
  // terminal の worktree dir が既に消えている(adopt/cleanup 済み・手動 remove)ものはゴースト。
  // worktree は terminals.set より前に git worktree add される(runtime.ts)ので、台帳に載った
  // 時点で dir は必ず在る ── 「worktree dir が無い」は隔離が解かれた=もう働けない証拠であり、
  // 生きた worker(worktree dir は在る)を誤って落とさない。plain terminal(worktreePath 無し)は
  // tmux 実在だけで判定する。
  const allTerms = terminals.all()
  const isLive = new Map<string, boolean>()
  for (const t of allTerms) {
    const tmuxOk = spawnSync('tmux', ['has-session', '-t', `=${t.tmuxSession}`], { timeout: 5_000 }).status === 0
    const wtOk = !t.worktreePath || existsSync(t.worktreePath)
    isLive.set(t.handle, tmuxOk && wtOk)
  }
  const termList = allTerms.filter((t) => isLive.get(t.handle))
  for (const handle of [...agentStates.keys()]) {
    if (!isLive.get(handle)) agentStates.delete(handle)
  }
  // listTasksWithDispatch は pending/dispatched の dispatch しか JOIN しない ── 完了 task の
  // assignee は null になる。UI が採用/回収を出せるよう、最新 dispatch の handle を上書きで足す
  // (真実は台帳のまま・表示用の補完)。
  const tasks = db.listTasksWithDispatch().map((t) => {
    if (t.assignee_handle) {
      return t
    }
    const latest = db.getDispatchContext(t.id)
    return { ...t, assignee_handle: latest?.assignee_handle ?? null }
  })
  return {
    tasks,
    gates: db.listGates(),
    runs: [...runs.values()].map((h) => ({
      runId: h.runId,
      repoRoot: h.repoRoot,
      done: h.done,
      error: h.error ?? null,
      row: db.getCoordinatorRun(h.runId) ?? null,
      log: h.log.slice(-40)
    })),
    agents: [...agentStates.values()],
    automations: loadAutomations(),
    terminals: termList,
    lineage: lineage.all()
  }
}

const server = createServer(async (req, res) => {
  const url = new URL(req.url ?? '/', 'http://127.0.0.1')
  const path = url.pathname
  try {
    // 読み取りは loopback bind のみで守る。書き込みと hook は token も要求する。
    if (req.method === 'POST' && req.headers['x-ade-token'] !== TOKEN) {
      send(res, 403, { error: 'bad token' })
      return
    }

    if (req.method === 'GET' && path === '/health') {
      send(res, 200, { ok: true, pid: process.pid, db: DB_PATH, port: ADE_PORT })
      return
    }
    if (req.method === 'GET' && path === '/state') {
      send(res, 200, await stateSnapshot())
      return
    }
    if (req.method === 'GET' && path === '/messages') {
      // orchestration メッセージの inbox(coordinator ↔ worker)。banner つきで返す。
      const handle = url.searchParams.get('handle')
      const rows = handle ? db.getAllMessagesForHandle(handle, 60) : db.getInbox(60)
      send(res, 200, { messages: rows, banners: rows.map(formatMessageBanner) })
      return
    }
    if (req.method === 'GET' && path === '/automations') {
      send(res, 200, { automations: loadAutomations() })
      return
    }
    if (req.method === 'GET' && path === '/transcript') {
      // agent transcript(orca の中央面)。実体は readTranscript(共有・Vault snapshot と同じ)。
      const handle = url.searchParams.get('handle') ?? ''
      const rec = new TerminalStore().get(handle)
      if (!rec) {
        send(res, 404, { error: `terminal not found: ${handle}` })
        return
      }
      const t = readTranscript(rec.worktreePath)
      if ('note' in t) {
        send(res, 200, { events: [], note: t.note })
        return
      }
      const limit = Number(url.searchParams.get('limit') ?? 120)
      send(res, 200, {
        events: t.events.slice(-limit),
        model: t.model,
        cwd: rec.worktreePath,
        branch: rec.branch,
        sessionFile: t.sessionFile,
        state: agentStates.get(handle)?.state ?? 'idle'
      })
      return
    }
    if (req.method === 'GET' && path === '/vault') {
      // AI Vault-lite: 終了/回収済み worker のライフサイクル一覧(ledger 畳み + snapshot 有無)。
      send(res, 200, { workers: vaultList() })
      return
    }
    if (req.method === 'GET' && path.startsWith('/vault/')) {
      // 単一 worker の snapshot 本文(meta + transcript + patch)。proxy が query を落とすため path 引数。
      const handle = decodeURIComponent(path.slice('/vault/'.length))
      const detail = vaultDetail(handle)
      if (!detail) {
        send(res, 404, { error: `vault snapshot not found: ${handle}` })
        return
      }
      send(res, 200, detail)
      return
    }
    if (req.method === 'GET' && path === '/ports') {
      send(res, 200, { ports: await detectPorts() })
      return
    }
    if (req.method === 'GET' && path === '/projects') {
      send(res, 200, { projects: loadProjects() })
      return
    }
    if (req.method === 'GET' && path === '/gates') {
      const taskId = url.searchParams.get('taskId') ?? undefined
      const status = url.searchParams.get('status') ?? undefined
      const gates = db.listGates({
        ...(taskId ? { taskId } : {}),
        ...(status ? { status: status as 'pending' | 'resolved' | 'timeout' } : {})
      })
      send(res, 200, { gates })
      return
    }

    const body = req.method === 'POST' ? JSON.parse((await readBody(req)) || '{}') : {}

    if (req.method === 'POST' && path === '/portkill') {
      // worker が立てた dev server を落とす。安全線: detectPorts が worker(worktree)帰属した
      // port の pid のみ kill ── 非帰属の system listener は落とさない(誤爆防止)。
      const port = Number(body.port)
      const force = body.force === true
      if (!port) {
        send(res, 400, { error: 'port が要る' })
        return
      }
      const row = (await detectPorts()).find((r) => r.port === port)
      if (!row) {
        send(res, 403, { error: `:${port} は worker 帰属の listener ではない(kill 不可)` })
        return
      }
      try {
        process.kill(row.pid, force ? 'SIGKILL' : 'SIGTERM')
      } catch (e) {
        // 既に死んでいれば冪等に成功扱い(ESRCH)。それ以外は 500。
        if ((e as NodeJS.ErrnoException).code !== 'ESRCH') {
          send(res, 500, { error: e instanceof Error ? e.message : String(e) })
          return
        }
      }
      portsCache.at = 0   // 次 fetch で反映(4s キャッシュを無効化)
      send(res, 200, { ok: true, port, pid: row.pid, handle: row.handle })
      return
    }

    if (req.method === 'POST' && path === '/project') {
      const op = String(body.op ?? 'add')
      const root = String(body.path ?? '')
      if (op === 'add') registerProject(root)
      else if (op === 'remove') saveProjects(loadProjects().filter((p) => p !== root))
      send(res, 200, { projects: loadProjects() })
      return
    }
    if (req.method === 'POST' && path === '/task') {
      const task = db.createTask({
        spec: String(body.spec ?? ''),
        deps: Array.isArray(body.deps) ? body.deps : [],
        taskTitle: body.title,
        createdByTerminalHandle: body.createdBy ?? 'workbench'
      })
      send(res, 200, { task })
      return
    }
    if (req.method === 'POST' && path === '/run') {
      const holder = startRun({
        spec: String(body.spec ?? 'ad-hoc run'),
        repoRoot: String(body.repoRoot ?? ''),
        maxConcurrent: body.maxConcurrent,
        permissionMode: body.permissionMode,
        pollIntervalMs: body.pollIntervalMs,
        ...(body.workerLaunch ? { workerLaunch: body.workerLaunch } : {}),
        ...(body.workerCmd ? { workerCmd: body.workerCmd } : {}),
        ...(body.model ? { model: String(body.model) } : {}),
        ...(body.owner ? { owner: String(body.owner) } : {})
      })
      send(res, 200, { runId: holder.runId })
      return
    }
    if (req.method === 'POST' && path === '/spawn') {
      // coordinator run なしで worker を1体だけ立てる(orca の「新しい workspace で agent 起動」)。
      // repoRoot 必須・prompt は任意(空なら素の claude)。
      const repoRoot = String(body.repoRoot ?? '')
      if (!repoRoot) {
        send(res, 400, { error: 'repoRoot が要る' })
        return
      }
      registerProject(repoRoot)
      // taskId は明示指定を優先。無ければ body.spec があるここで task を起票し、
      // その id を preamble の {TASK_ID}(報告/質問経路)に埋めてレスポンスにも返す。
      let taskId = body.taskId ? String(body.taskId) : ''
      if (!taskId && body.spec) {
        const task = db.createTask({
          spec: String(body.spec),
          ...(body.title ? { taskTitle: String(body.title) } : {}),
          createdByTerminalHandle: 'spawn'
        })
        taskId = task.id
      }
      const runtime = new TmuxRuntime({
        repoRoot,
        permissionMode: body.permissionMode ?? 'bypassPermissions',
        ...(body.workerCmd ? { workerCmd: String(body.workerCmd) } : {}),
        ...(body.model ? { model: String(body.model) } : {}),   // 既定は runtime 側の 'opus'
        ...(body.owner ? { owner: String(body.owner) } : {}),   // 所有 main の tag(並列 main の起床フィルタ)
        onLog: (m) => console.log(`[spawn] ${m}`)
      })
      // body.worktreePath 指定 = 既存 worktree への追い agent(orca の 1 worktree N agents)
      const autoTitle = body.title ?? (String(body.prompt ?? '').split('\n')[0].slice(0, 48) || null)
      const created = await runtime.createTerminal(undefined, {
        title: autoTitle,
        ...(body.worktreePath ? { worktreePath: String(body.worktreePath) } : {})
      })
      if (body.prompt) {
        // canonical な preamble を prompt に自動前置する(読めなければ素の prompt ── 落とさない)。
        // {TASK_ID} は taskId があれば実 id・無ければ「省略」注記へ置換する。
        let prompt = String(body.prompt)
        try {
          const preamble = readFileSync(PREAMBLE_PATH, 'utf-8')
          const filled = taskId
            ? preamble.replaceAll('{TASK_ID}', taskId)
            : preamble.replaceAll('--task-id {TASK_ID}', '(--task-id は省略 ── task 未起票の単騎 spawn)')
          prompt = `${filled}\n\n---\n\n${prompt}`
        } catch { /* preamble 不在/読取失敗 ── 素の prompt をそのまま送る */ }
        await runtime.sendTerminal(created.handle, { text: prompt, enter: true })
      }
      // createTerminal の返りは {handle, worktreeId} のみ ── worktreePath/branch は台帳から引く
      const createdRec = new TerminalStore().get(created.handle)
      ledger({
        ev: 'spawn',
        handle: created.handle,
        repoRoot,
        worktreePath: createdRec?.worktreePath ?? null,
        branch: createdRec?.branch ?? null,
        model: body.model ?? 'opus',
        permissionMode: body.permissionMode ?? 'bypassPermissions',
        owner: body.owner ? String(body.owner) : null,
        taskId: taskId || null,
        promptChars: typeof body.prompt === 'string' ? body.prompt.length : 0
      })
      send(res, 200, { handle: created.handle, worktreeId: created.worktreeId, ...(taskId ? { taskId } : {}) })
      return
    }
    if (req.method === 'POST' && path === '/steer') {
      // 選択中 worker の端末へテキストを送る(orca の agent へのメッセージ送信)。
      const handle = String(body.handle ?? '')
      const rec = new TerminalStore().get(handle)
      if (!rec) {
        send(res, 404, { error: `terminal not found: ${handle}` })
        return
      }
      const runtime = new TmuxRuntime({ repoRoot: rec.repoRoot })
      await runtime.sendTerminal(handle, { text: String(body.text ?? ''), enter: body.enter !== false })
      send(res, 200, { ok: true })
      return
    }
    if (req.method === 'POST' && path === '/automation') {
      // upsert(id 指定で更新・無指定で新規)。enabled/削除もここ経由。
      const list = loadAutomations()
      if (body.delete && body.id) {
        saveAutomations(list.filter((a) => a.id !== body.id))
        send(res, 200, { ok: true })
        return
      }
      const id = String(body.id ?? `auto_${Date.now().toString(36)}`)
      const idx = list.findIndex((a) => a.id === id)
      const cur = idx >= 0 ? list[idx] : null
      const next = {
        id,
        name: String(body.name ?? cur?.name ?? 'automation'),
        spec: String(body.spec ?? cur?.spec ?? ''),
        repoRoot: String(body.repoRoot ?? cur?.repoRoot ?? ''),
        intervalMin: Number(body.intervalMin ?? cur?.intervalMin ?? 60),
        enabled: body.enabled !== undefined ? Boolean(body.enabled) : (cur?.enabled ?? true),
        lastRunAt: cur?.lastRunAt ?? null,
        lastRunId: cur?.lastRunId ?? null
      }
      if (idx >= 0) list[idx] = next; else list.push(next)
      saveAutomations(list)
      send(res, 200, { automation: next })
      return
    }
    if (req.method === 'POST' && path === '/run/stop') {
      const holder = runs.get(String(body.runId ?? ''))
      if (!holder) {
        send(res, 404, { error: 'run not found' })
        return
      }
      holder.coordinator.stop()
      send(res, 200, { ok: true })
      return
    }
    if (req.method === 'POST' && path === '/gate/resolve') {
      const gate = db.resolveGate(String(body.gateId ?? ''), String(body.resolution ?? ''))
      send(res, gate ? 200 : 404, gate ? { gate } : { error: 'gate not found' })
      return
    }
    if (req.method === 'POST' && path === '/message') {
      const msg = db.insertMessage({
        from: String(body.from ?? 'unknown'),
        to: String(body.to ?? 'coordinator'),
        subject: String(body.subject ?? ''),
        body: body.body ? String(body.body) : '',
        type: body.type,
        priority: body.priority,
        threadId: body.threadId,
        payload: body.payload ? JSON.stringify(body.payload) : undefined
      })
      // ask→gate(2026-07-09): worker の decision_gate は着信時に即 gate 化する(watch_gates が拾い main が triage)。
      // orca では coordinator(run 中のみ)が payload から createGate するが、spawn 単騎の
      // worker も ask できるように受け口で作る。message は既読化して run 中の coordinator が
      // 同じ message から二重に gate を作るのを防ぐ(vendor は無改変・挙動の等価は log 行のみの差)。
      if (body.type === 'decision_gate') {
        const p = body.payload ?? {}
        const taskId = String(p.taskId ?? '')
        const question = String(p.question ?? body.body ?? '')
        if (taskId && question) {
          const gate = db.createGate({
            taskId,
            question,
            ...(Array.isArray(p.options) && p.options.length ? { options: p.options.map(String) } : {})
          })
          db.markAsRead([msg.id])
          send(res, 200, { message: msg, gate })
          return
        }
      }
      send(res, 200, { message: msg })
      return
    }
    if (req.method === 'POST' && path === '/messages/consume') {
      const handle = String(body.handle ?? '')
      const msgs = db.getUnreadMessages(handle)
      db.markAsRead(msgs.map((m) => m.id))
      db.markAsDelivered(msgs.map((m) => m.id))
      send(res, 200, { messages: msgs, banners: msgs.map(formatMessageBanner) })
      return
    }
    if (req.method === 'POST' && path === '/hook') {
      const handle = String(body.handle ?? '')
      const event = String(body.event ?? '')
      if (handle && EVENT_STATE[event]) {
        let state = EVENT_STATE[event]
        if (event === 'Notification') {
          // Notification は権限要求以外でも発火する(bypass 走行でも Stop の約60秒後に
          // 「入力待ち」idle 通知が来る ── 実測 2026-07-11 w5)。payload の message で
          // 入力待ちだけ waiting へ写し、それ以外(権限要求・未知)は安全側の permission のまま。
          try {
            const payload = JSON.parse(String(body.stdin ?? '""'))
            const msg = String((typeof payload === 'string' ? JSON.parse(payload) : payload)?.message ?? '')
            if (/waiting for your input/i.test(msg)) state = 'waiting'
          } catch { /* 途中切断等で parse できなければ既定のまま */ }
        }
        agentStates.set(handle, { handle, state, at: Date.now(), event })
        // hook 到着 = 生存の実測。dispatched 中の heartbeat として台帳に記録する
        // (orca の「straggler は status='dispatched' の行にしか効かない」規約は
        // recordHeartbeat 側が守る)
        const dispatch = db.getActiveDispatchForTerminal(handle)
        if (dispatch) {
          db.recordHeartbeat(dispatch.id, new Date().toISOString())
        }
      }
      send(res, 200, { ok: true })
      return
    }
    if (req.method === 'POST' && path === '/gitops') {
      // worktree の git 操作面(orca の source-control の最小写し): status / commit(全 stage)/ push
      const { execFile } = await import('node:child_process')
      const { promisify } = await import('node:util')
      const runGit = promisify(execFile)
      const wt = String(body.worktreePath ?? '')
      if (!existsSync(wt)) {
        send(res, 404, { error: `worktree not found: ${wt}` })
        return
      }
      const g = async (...args: string[]) =>
        (await runGit('git', ['-C', wt, ...args], { timeout: 30_000 })).stdout.trim()
      const action = String(body.action ?? 'status')
      try {
        if (action === 'status') {
          send(res, 200, { status: await g('status', '--porcelain'), branch: await g('rev-parse', '--abbrev-ref', 'HEAD') })
        } else if (action === 'commit') {
          await g('add', '-A')
          const msg = String(body.message ?? '').trim() || 'ade: commit from UI'
          await g('commit', '-m', msg)
          send(res, 200, { ok: true, head: await g('rev-parse', '--short', 'HEAD') })
        } else if (action === 'push') {
          const branch = await g('rev-parse', '--abbrev-ref', 'HEAD')
          const out = await g('push', '-u', 'origin', branch)
          send(res, 200, { ok: true, out })
        } else if (action === 'diff') {
          // per-file / 全体の diff。staged=true で index、それ以外は working tree。
          // untracked は /dev/null 比較で patch 化(orca の diff ビュー相当のデータ源)。
          const file = String(body.file ?? '')
          const staged = body.staged === true
          const args = staged ? ['diff', '--cached'] : ['diff']
          if (file) args.push('--', file)
          let patch = await g(...args)
          if (!staged) {
            const untracked = (await g('ls-files', '--others', '--exclude-standard')).split('\n').filter(Boolean)
            for (const u of untracked) {
              if (file && u !== file) continue
              try {
                patch += (patch ? '\n' : '') + (await runGit('git', ['-C', wt, 'diff', '--no-index', '--', '/dev/null', u], { timeout: 30_000 }).catch((e: any) => e)).stdout
              } catch { /* binary 等は黙って飛ばす */ }
            }
          }
          send(res, 200, { patch: patch.slice(0, 400_000) })
        } else if (action === 'stage') {
          await g('add', '--', String(body.file ?? '.'))
          send(res, 200, { ok: true })
        } else if (action === 'unstage') {
          await g('reset', 'HEAD', '--', String(body.file ?? '.'))
          send(res, 200, { ok: true })
        } else if (action === 'discard') {
          // 破壊的: UI 側が確認ダイアログを出す前提。untracked は削除しない(checkout のみ)。
          await g('checkout', '--', String(body.file ?? ''))
          send(res, 200, { ok: true })
        } else if (action === 'log') {
          const n = Math.min(Number(body.limit ?? 30) || 30, 200)
          send(res, 200, { log: await g('log', `-${n}`, '--pretty=format:%h%x1f%an%x1f%ar%x1f%s') })
        } else {
          send(res, 400, { error: `unknown action: ${action}` })
        }
      } catch (err) {
        send(res, 500, { error: err instanceof Error ? err.message : String(err) })
      }
      return
    }
    if (req.method === 'POST' && path === '/search') {
      // worktree 内テキスト検索(orca RightSidebar の search 面のデータ源)。
      // grep は「不一致 = exit 1」なのでエラー扱いしない。
      const { execFile } = await import('node:child_process')
      const root = String(body.root ?? '')
      const query = String(body.query ?? '')
      if (!existsSync(root) || !query) {
        send(res, 400, { error: 'root と query が必要' })
        return
      }
      execFile(
        'grep',
        ['-rn', '-I', '-i', '--exclude-dir=.git', '--exclude-dir=node_modules', '-m', '20', '--', query, '.'],
        { cwd: root, timeout: 15_000, maxBuffer: 4_000_000 },
        (_err, stdout) => {
          const lines = String(stdout || '').split('\n').filter(Boolean).slice(0, 500)
          const results = lines
            .map((l) => {
              const m = l.match(/^\.\/(.*?):(\d+):(.*)$/)
              return m ? { file: m[1], line: Number(m[2]), text: m[3].slice(0, 300) } : null
            })
            .filter(Boolean)
          send(res, 200, { results, truncated: lines.length >= 500 })
        }
      )
      return
    }
    if (req.method === 'POST' && path === '/file') {
      // editor タブの read/write。write は登録済み root(repoRoot / worktree)配下限定。
      const { resolve, sep } = await import('node:path')
      const target = resolve(String(body.path ?? ''))
      if (body.op === 'write') {
        const roots = new Set<string>()
        for (const t of new TerminalStore().all()) {
          if (t.repoRoot) roots.add(resolve(t.repoRoot))
          if (t.worktreePath) roots.add(resolve(t.worktreePath))
        }
        const allowed = [...roots].some((r) => target === r || target.startsWith(r + sep))
        if (!allowed) {
          send(res, 403, { error: '登録済み repo/worktree 配下ではない: ' + target })
          return
        }
        writeFileSync(target, String(body.content ?? ''), 'utf8')
        send(res, 200, { ok: true })
        return
      }
      try {
        const st = statSync(target)
        if (st.size > 2_000_000) {
          send(res, 413, { error: '2MB 上限' })
          return
        }
        send(res, 200, { content: readFileSync(target, 'utf8') })
      } catch (err) {
        send(res, 404, { error: err instanceof Error ? err.message : String(err) })
      }
      return
    }
    if (req.method === 'POST' && path === '/handoff') {
      // agent 間 handoff(orca の handoff message 型): 台帳に handoff を記録し、
      // 相手 worker の端末に引き継ぎ文を流す(受け手が即読める形)。
      const from = String(body.from ?? ''), to = String(body.to ?? '')
      const summary = String(body.summary ?? '')
      const toRec = new TerminalStore().get(to)
      if (!toRec) {
        send(res, 404, { error: `handoff 先が見つからない: ${to}` })
        return
      }
      const msg = db.insertMessage({ from, to, type: 'handoff', subject: `handoff from ${from}`, body: summary })
      const runtime = new TmuxRuntime({ repoRoot: toRec.repoRoot })
      await runtime.sendTerminal(to, {
        text: `=== HANDOFF from ${from} ===\n${summary}\n=== 以上を引き継いで続けてください ===`,
        enter: true
      })
      send(res, 200, { ok: true, messageId: msg.id })
      return
    }
    if (req.method === 'POST' && path === '/adopt') {
      // 回収は3経路: taskId(coordinator run の dispatch から)/ handle / worktreePath(spawn 単騎)。
      // spawn worker には dispatch が無い ── worktreePath 指定を落とすと sidebar の回収も詰む(2026-07-09 実測)。
      const taskId = String(body.taskId ?? '')
      const terminals = new TerminalStore()
      let rec
      let label = ''
      if (taskId) {
        const task = db.getTask(taskId)
        const dispatch = db.getDispatchContext(taskId)
        if (!task || !dispatch?.assignee_handle) {
          send(res, 404, { error: 'task or dispatch not found' })
          return
        }
        rec = terminals.get(dispatch.assignee_handle)
        label = `${taskId}: ${task.task_title ?? task.spec.slice(0, 60)}`
      } else if (body.handle) {
        rec = terminals.get(String(body.handle))
        label = `worker ${body.handle}`
      } else if (body.worktreePath) {
        rec = terminals.byWorktreePath(String(body.worktreePath))
        label = `worktree ${String(body.worktreePath).split('/').pop()}`
      }
      if (!rec) {
        send(res, 404, { error: 'terminal record not found(taskId / handle / worktreePath のどれかで指す)' })
        return
      }
      // Vault: merge で branch が親に融ける前に committed 分を写す(融けた後は base..branch が空)。
      writeVault(rec, 'adopt', { committedDiff: captureBranchDiff(rec.repoRoot, rec.branch) })
      const runtime = new TmuxRuntime({ repoRoot: rec.repoRoot })
      const head = await runtime.adopt(rec.branch, `ade adopt ${label}`)
      ledger({ ev: 'adopt', handle: rec.handle, branch: rec.branch, repoRoot: rec.repoRoot, head })
      send(res, 200, { ok: true, merged: rec.branch, head })
      return
    }
    if (req.method === 'POST' && path === '/cleanup') {
      const handle = String(body.handle ?? '')
      const terminals = new TerminalStore()
      const rec = terminals.get(handle)
      if (!rec) {
        send(res, 404, { error: `terminal record not found: ${handle}` })
        return
      }
      // 未回収の成果を黙って消さない ── adopt 失敗と cleanup を連結して打つと成果ごと
      // 消える事故になる(2026-07-09 w2=未 merge branch・w5=未 commit 作業中で実発生)。
      // force 無しでは (a) branch に parent 未取り込みの commit がある、または
      // (b) worktree に未 commit の変更がある、のどちらでも 409 で止める。
      if (!body.force && rec.worktreePath) {
        if (rec.branch) {
          const merged = spawnSync('git', ['-C', rec.repoRoot, 'merge-base', '--is-ancestor', rec.branch, 'HEAD'])
          if (merged.status !== 0) {
            send(res, 409, { error: `branch ${rec.branch} is not merged into parent HEAD — adopt first, or pass force:true` })
            return
          }
        }
        const dirty = spawnSync('git', ['-C', rec.worktreePath, 'status', '--porcelain'], { encoding: 'utf-8' })
        if (dirty.status === 0 && dirty.stdout.trim() !== '') {
          send(res, 409, { error: `worktree has uncommitted changes (worker may be mid-work) — pass force:true to discard` })
          return
        }
      }
      // Vault: worktree を消す前に未 commit 作業を写す(force cleanup で失われる分を durable 化)。
      writeVault(rec, 'cleanup', { uncommittedDiff: captureWorktreeDiff(rec.worktreePath) })
      const runtime = new TmuxRuntime({ repoRoot: rec.repoRoot })
      await runtime.cleanup(handle, Boolean(body.force))
      ledger({ ev: 'cleanup', handle, force: Boolean(body.force) })
      send(res, 200, { ok: true })
      return
    }

    send(res, 404, { error: `no route: ${req.method} ${path}` })
  } catch (err) {
    send(res, 500, { error: err instanceof Error ? err.message : String(err) })
  }
})

// ── 自己健全化(orca gap 実装・2026-07-14)──
// single-instance: 既存 daemon が生きていれば静かに譲る。ivy-serve の auto-restart や手起動で
// 二重起動すると、旧コードは EADDRINUSE を unhandled throw して落ちていた(実測 2026-07-14)。
function isAlive(pid: number): boolean {
  try { process.kill(pid, 0); return true } catch { return false }
}
if (existsSync(DAEMON_PID)) {
  const prev = Number(readFileSync(DAEMON_PID, 'utf-8').trim())
  if (prev && prev !== process.pid && isAlive(prev)) {
    console.log(`ivy-ade daemon すでに走行中(pid ${prev})── この起動は譲って exit`)
    process.exit(0)
  }
}
// port 衝突の最終防波堤 ── pid 再利用の誤判定や race で preflight を抜けても、port が真の資源。
// 黙って throw せず譲る。それ以外の listen error は従来どおり投げる。
server.on('error', (err: NodeJS.ErrnoException) => {
  if (err.code === 'EADDRINUSE') {
    console.log(`:${ADE_PORT} は使用中 ── 既存 daemon に譲って exit`)
    process.exit(0)
  }
  throw err
})

// stall/heap probe: event loop の遅延と heap を監視し、閾値超で log(覗き窓は log で足りる・UI 無し)。
// at ベースの stall(worker 側)とは別 ── これは daemon 自身の健全性。
const PROBE_MS = 10_000, STALL_WARN_MS = 5_000
let lastTick = Date.now()
setInterval(() => {
  const now = Date.now()
  const drift = now - lastTick - PROBE_MS
  lastTick = now
  const heapMB = Math.round(process.memoryUsage().heapUsed / 1_048_576)
  if (drift > STALL_WARN_MS) console.warn(`[health] event-loop stall ${drift}ms・heap ${heapMB}MB (pid ${process.pid})`)
}, PROBE_MS).unref()

server.listen(ADE_PORT, '127.0.0.1', () => {
  writeFileSync(DAEMON_PID, String(process.pid))
  console.log(`ivy-ade daemon on 127.0.0.1:${ADE_PORT} (db: ${DB_PATH}, home: ${ADE_HOME})`)
})
