// ADE の machine スコープ data 置き場(orca の userData 相当)。
// repo をまたいで1つ ── fan-out はどの repo にも掛かるため repo 内に置かない。
import { homedir } from 'node:os'
import { join, dirname } from 'node:path'
import { mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

export const ADE_HOME = process.env.ADE_HOME || join(homedir(), '.ivy-ade')
// 8091〜は workbench の端末(ttyd)が順に取る帯 ── 離れた所に置く
export const ADE_PORT = Number(process.env.ADE_PORT || 8123)

export const DB_PATH = join(ADE_HOME, 'ade.sqlite3')
export const LINEAGE_PATH = join(ADE_HOME, 'lineage.json')
export const TERMINALS_PATH = join(ADE_HOME, 'terminals.json')
export const ENDPOINT_ENV_PATH = join(ADE_HOME, 'endpoint.env')
export const HOOK_SETTINGS_PATH = join(ADE_HOME, 'hook-settings.json')
export const HOOK_POST_SH = join(ADE_HOME, 'hook-post.sh')
export const DAEMON_LOG = join(ADE_HOME, 'daemon.log')
export const DAEMON_PID = join(ADE_HOME, 'daemon.pid')
export const WORKER_LEDGER = join(ADE_HOME, 'worker-ledger.jsonl')
// AI Vault-lite: 終了/回収済み worker の durable snapshot(transcript+diff)。
// worktree は cleanup で消えるため、消える前にここへ写して後から辿れるようにする。
export const VAULT_DIR = join(ADE_HOME, 'vault')

// worktree の置き場は ivy の既存規約(~/ivy-worktrees/<repoName>/)と同じ屋根
export const WORKTREES_ROOT = join(homedir(), 'ivy-worktrees')

// この skill の ade/ ディレクトリ(bin/ shim の場所を worker PATH に足すため)
export const ADE_DIR = dirname(fileURLToPath(import.meta.url))

export function ensureAdeHome(): void {
  mkdirSync(ADE_HOME, { recursive: true })
}
