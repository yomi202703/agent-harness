// ADE daemon ── orca の「殻(UI)と daemon の2階建て」の daemon 側に相当。
// 台帳(OrchestrationDb・逐語 vendored)を単一プロセスで所有し、HTTP(127.0.0.1)で
// 3種類の客に口を開ける:
//   - workbench(:8090 の ivy-serve が /api/ade/* を proxy)── 台帳の可視化と操作
//   - worker CLI(ade/bin/orca)── preamble が指示する send / check / ask
//   - agent hook(claude --settings 注入)── 状態は「報告させる」(orca ②: 推論しない)
// 起動: node ade/server.ts(ivy-serve が detached spawn で常駐化・orca production-launcher 相当)
import { createServer, type IncomingMessage, type ServerResponse } from 'node:http'
import { randomBytes } from 'node:crypto'
import { writeFileSync, chmodSync, existsSync, readFileSync } from 'node:fs'
import { OrchestrationDb } from './vendor/main/runtime/orchestration/db.ts'
import { Coordinator } from './vendor/main/runtime/orchestration/coordinator.ts'
import { formatMessageBanner } from './vendor/main/runtime/orchestration/formatter.ts'
import { parseAgentHookEndpointFile } from './vendor/shared/agent-hook-endpoint-file.ts'
import { ORCA_HOOK_PROTOCOL_VERSION } from './vendor/shared/agent-hook-types.ts'
import { TmuxRuntime } from './runtime.ts'
import { TerminalStore, LineageStore } from './stores.ts'
import {
  ADE_HOME, ADE_PORT, DB_PATH, DAEMON_PID,
  ENDPOINT_ENV_PATH, HOOK_SETTINGS_PATH, HOOK_POST_SH, ensureAdeHome
} from './paths.ts'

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
BODY=$(head -c 2000 | python3 -c 'import json,sys; print(json.dumps(sys.stdin.read()))' 2>/dev/null || echo '""')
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
      Stop: hook('Stop')
    }
  }, null, 2))
}
ensureHookAssets()

// ── agent 状態(報告の写像・揮発でよい: 真実は event の到着そのもの)──

type AgentState = { handle: string; state: string; at: number; event: string }
const agentStates = new Map<string, AgentState>()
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
  const runtime = new TmuxRuntime({
    repoRoot: opts.repoRoot,
    permissionMode: opts.permissionMode ?? 'bypassPermissions',
    runId: row.id,
    coordinatorHandle,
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
    terminals: terminals.all(),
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
    if (req.method === 'GET' && path === '/gates') {
      const taskId = url.searchParams.get('taskId') ?? undefined
      const status = url.searchParams.get('status') ?? undefined
      send(res, 200, { gates: db.listGates({
        ...(taskId ? { taskId } : {}),
        ...(status ? { status: status as 'pending' | 'resolved' | 'timeout' } : {})
      }) })
      return
    }

    const body = req.method === 'POST' ? JSON.parse((await readBody(req)) || '{}') : {}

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
        pollIntervalMs: body.pollIntervalMs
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
      const runtime = new TmuxRuntime({
        repoRoot,
        permissionMode: body.permissionMode ?? 'bypassPermissions',
        onLog: (m) => console.log(`[spawn] ${m}`)
      })
      const created = await runtime.createTerminal(undefined, { title: body.title })
      if (body.prompt) {
        await runtime.sendTerminal(created.handle, { text: String(body.prompt), enter: true })
      }
      send(res, 200, { handle: created.handle, worktreeId: created.worktreeId })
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
        agentStates.set(handle, { handle, state: EVENT_STATE[event], at: Date.now(), event })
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
    if (req.method === 'POST' && path === '/adopt') {
      const taskId = String(body.taskId ?? '')
      const task = db.getTask(taskId)
      const dispatch = db.getDispatchContext(taskId)
      if (!task || !dispatch?.assignee_handle) {
        send(res, 404, { error: 'task or dispatch not found' })
        return
      }
      const terminals = new TerminalStore()
      const rec = terminals.get(dispatch.assignee_handle)
      if (!rec) {
        send(res, 404, { error: `terminal record not found: ${dispatch.assignee_handle}` })
        return
      }
      const runtime = new TmuxRuntime({ repoRoot: rec.repoRoot })
      const head = await runtime.adopt(rec.branch, `ade adopt ${taskId}: ${task.task_title ?? task.spec.slice(0, 60)}`)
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
      const runtime = new TmuxRuntime({ repoRoot: rec.repoRoot })
      await runtime.cleanup(handle, Boolean(body.force))
      send(res, 200, { ok: true })
      return
    }

    send(res, 404, { error: `no route: ${req.method} ${path}` })
  } catch (err) {
    send(res, 500, { error: err instanceof Error ? err.message : String(err) })
  }
})

server.listen(ADE_PORT, '127.0.0.1', () => {
  writeFileSync(DAEMON_PID, String(process.pid))
  console.log(`ivy-ade daemon on 127.0.0.1:${ADE_PORT} (db: ${DB_PATH}, home: ${ADE_HOME})`)
})
