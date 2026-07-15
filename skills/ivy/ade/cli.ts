// worker 用 CLI ── preamble(逐語 vendored)が worker に教える3動詞を提供する:
//   orca orchestration send --to H --type T --subject S [--body B] [--task-id] [--dispatch-id]
//                           [--files-modified a,b] [--report-path P] [--phase P]
//   orca orchestration check [--wait] [--timeout-ms N]
//   orca orchestration ask --to H --question Q [--options a,b] [--timeout-ms N]
// 実体は daemon への HTTP(orca の CLI→daemon socket 構造の翻訳)。
// ask だけ orca と実装が異なる(逸脱の記録): orca は thread 返信を check --wait で待つが、
// ここでは decision_gate の resolve をポーリングして resolution を印字する ── 同じ台帳・同じ決着。
import { readFileSync } from 'node:fs'
import { parseAgentHookEndpointFile } from './vendor/shared/agent-hook-endpoint-file.ts'
import { ENDPOINT_ENV_PATH } from './paths.ts'

type Flags = Record<string, string>

function parseArgs(argv: string[]): { verbs: string[]; flags: Flags } {
  const verbs: string[] = []
  const flags: Flags = {}
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]
    if (a.startsWith('--')) {
      flags[a.slice(2)] = argv[i + 1] ?? ''
      i++
    } else {
      verbs.push(a)
    }
  }
  return { verbs, flags }
}

function endpoint(): { base: string; token: string } {
  const ep = parseAgentHookEndpointFile(readFileSync(ENDPOINT_ENV_PATH, 'utf-8'))
  return { base: `http://127.0.0.1:${ep.port}`, token: ep.token }
}

async function post(path: string, body: unknown): Promise<Record<string, unknown>> {
  const { base, token } = endpoint()
  const res = await fetch(base + path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-ADE-Token': token },
    body: JSON.stringify(body)
  })
  const json = (await res.json()) as Record<string, unknown>
  if (!res.ok) {
    throw new Error(String(json.error ?? `HTTP ${res.status}`))
  }
  return json
}

async function get(path: string): Promise<Record<string, unknown>> {
  const { base } = endpoint()
  const res = await fetch(base + path)
  return (await res.json()) as Record<string, unknown>
}

function myHandle(flags: Flags): string {
  return flags.from || process.env.ADE_HANDLE || 'unknown'
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

async function cmdSend(flags: Flags): Promise<void> {
  const payload: Record<string, unknown> = {}
  if (flags['task-id']) payload.taskId = flags['task-id']
  if (flags['dispatch-id']) payload.dispatchId = flags['dispatch-id']
  if (flags['files-modified']) payload.filesModified = flags['files-modified'].split(',')
  if (flags['report-path']) payload.reportPath = flags['report-path']
  if (flags.phase) payload.phase = flags.phase
  const out = await post('/message', {
    from: myHandle(flags),
    to: flags.to || 'coordinator',
    type: flags.type || 'status',
    subject: flags.subject || '',
    body: flags.body || '',
    priority: flags.priority,
    ...(Object.keys(payload).length ? { payload } : {})
  })
  const msg = out.message as { id: string }
  console.log(`sent ${msg.id}`)
}

async function cmdCheck(flags: Flags): Promise<void> {
  const handle = myHandle(flags)
  const wait = 'wait' in flags || flags.wait === 'true'
  const timeoutMs = Number(flags['timeout-ms'] || 600_000)
  const deadline = Date.now() + timeoutMs
  for (;;) {
    const out = await post('/messages/consume', { handle })
    const banners = (out.banners as string[]) ?? []
    if (banners.length > 0) {
      console.log(banners.join('\n\n'))
      return
    }
    if (!wait || Date.now() > deadline) {
      console.log('(no new messages)')
      return
    }
    await sleep(3_000)
  }
}

async function cmdAsk(flags: Flags): Promise<void> {
  const taskId = flags['task-id'] || process.env.ADE_TASK_ID || ''
  const question = flags.question || ''
  if (!question) {
    throw new Error('--question is required')
  }
  const options = flags.options ? flags.options.split(',').map((s) => s.trim()) : []
  const before = ((await get(`/gates?taskId=${encodeURIComponent(taskId)}`)).gates as { id: string }[]).map((g) => g.id)
  await post('/message', {
    from: myHandle(flags),
    to: flags.to || 'coordinator',
    type: 'decision_gate',
    subject: `Decision needed: ${question.slice(0, 60)}`,
    body: question,
    payload: { taskId, question, options }
  })
  const timeoutMs = Number(flags['timeout-ms'] || 600_000)
  const deadline = Date.now() + timeoutMs
  for (;;) {
    if (Date.now() > deadline) {
      console.log('(ask timed out — proceed with your best judgment and record it in worker_done)')
      return
    }
    await sleep(3_000)
    const gates = (await get(`/gates?taskId=${encodeURIComponent(taskId)}`)).gates as
      { id: string; status: string; resolution: string | null }[]
    const mine = gates.find((g) => !before.includes(g.id)) ?? gates.at(-1)
    if (mine && mine.status === 'resolved') {
      console.log(mine.resolution ?? '')
      return
    }
    if (mine && mine.status === 'timeout') {
      console.log('(gate timed out — proceed with your best judgment and record it in worker_done)')
      return
    }
  }
}

async function main(): Promise<void> {
  const { verbs, flags } = parseArgs(process.argv.slice(2))
  if (verbs[0] !== 'orchestration') {
    console.error('usage: orca orchestration <send|check|ask> [flags]')
    process.exit(2)
  }
  switch (verbs[1]) {
    case 'send':
      await cmdSend(flags)
      break
    case 'check':
      await cmdCheck(flags)
      break
    case 'ask':
      await cmdAsk(flags)
      break
    default:
      console.error(`unknown verb: ${verbs[1] ?? '(none)'}`)
      process.exit(2)
  }
}

main().catch((err) => {
  console.error(`orca cli error: ${err instanceof Error ? err.message : err}`)
  process.exit(1)
})
