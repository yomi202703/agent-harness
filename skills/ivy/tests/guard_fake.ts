// worker-guard.sh の PreToolUse hook を fake 呼び出しで検証する(実 Claude Code hook 配線は張らない)。
// 検証項目: 禁止線コマンドの block(exit 2 + stderr)・通常コマンドの allow(exit 0)・非 Bash tool と不正 JSON の素通り。
import { spawnSync } from 'node:child_process'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const guardPath = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'templates', 'worker-guard.sh')

function runBash(command: string) {
  return spawnSync('sh', [guardPath], {
    input: JSON.stringify({ tool_name: 'Bash', tool_input: { command } }),
    encoding: 'utf8'
  })
}

const blockCommands = [
  'kill $(cat ~/.ivy-ade/daemon.pid)',
  'pkill -f ivy-serve.py',
  'tmux kill-server',
  'tmux kill-session -t ivy-ade-w3',
  'lsof -ti:8090 | xargs kill -9',
  'npx kill-port 8123',
  'sh .ivy/serve.sh',
  'killall ttyd'
]

const allowCommands = [
  'git commit -m "x"',
  'node tests/e2e_fake.ts',
  'kill 12345',
  'npm run dev -- --port 3000',
  'cat .ivy/serve.sh'
]

const assert = (cond: boolean, msg: string) => {
  if (!cond) {
    console.error('FAIL:', msg)
    process.exit(1)
  }
}

let blocked = 0
let allowed = 0

for (const cmd of blockCommands) {
  const res = runBash(cmd)
  assert(res.status === 2, `expected block (status 2) for: ${cmd}, got status=${res.status} stderr=${res.stderr}`)
  assert(res.stderr.length > 0, `expected non-empty stderr for blocked command: ${cmd}`)
  blocked++
}

for (const cmd of allowCommands) {
  const res = runBash(cmd)
  assert(res.status === 0, `expected allow (status 0) for: ${cmd}, got status=${res.status} stderr=${res.stderr}`)
  allowed++
}

const readRes = spawnSync('sh', [guardPath], {
  input: JSON.stringify({ tool_name: 'Read', tool_input: { file_path: '/etc/hosts' } }),
  encoding: 'utf8'
})
assert(readRes.status === 0, `expected allow (status 0) for non-Bash tool, got status=${readRes.status} stderr=${readRes.stderr}`)
allowed++

const notJsonRes = spawnSync('sh', [guardPath], {
  input: 'not json',
  encoding: 'utf8'
})
assert(notJsonRes.status === 0, `expected allow (status 0) for malformed stdin, got status=${notJsonRes.status} stderr=${notJsonRes.stderr}`)
allowed++

console.log(`GUARD FAKE OK — ${blocked} blocked, ${allowed} allowed`)
