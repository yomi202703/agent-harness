"use strict";
// What the sidebar lists, in what order and under what, worked out from the Supervisor's view. Nothing here
// touches the document.

const STAGE_JA = {
  allocated: "準備中", spawn_writer: "実装担当を起動中", deliver_writer: "実装担当へ指示を送付中", wait_writer: "実装中",
  pane_close: "担当を終了中", spawn_reviewer: "レビュー担当を起動中", deliver_reviewer: "レビュー担当へ指示を送付中",
  wait_reviewer: "レビュー中", review_summary: "レビューのまとめ中", acceptance_run: "受け入れ確認中", cleanup: "後片付け",
  complete: "ラウンド完了",
};
const ROLE_JA = { writer: "実装担当", reviewer: "レビュー担当" };
const STATE_JA = { working: "作業中", done: "完了", approval: "承認待ち", limit: "上限", stopped: "停止", failed: "失敗" };
const AGENT_STATE = { working: "working", waiting: "done", asking: "approval", limit: "limit", failed: "failed" };
const KIND_JA = { main: "メイン", session: "セッション", investigate: "調査", lane: "レーン" };
const WANTS_OWNER = new Set(["approval", "stopped", "failed"]);

/** The id an agent's conversation is asked for by; one running in herdr has no id of the harness's own. */
function threadId(agent) {
  return agent.id || `herdr:${agent.slot || agent.native || agent.name}`;
}

/** An idle Bash command of an agent's, on one line. */
function commandLine(command) {
  const parts = [`待機 ${command.minutes}分: ${command.command}`, (command.processes || []).join(", ")];
  if ((command.survivors || []).length) parts.push(`停止できないプロセス: ${command.survivors.join(", ")}`);
  else if (command.stop_at) parts.push(`${new Date(command.stop_at * 1000).toLocaleTimeString()} に停止`);
  return parts.filter(Boolean).join(" ／ ");
}

/** The time the Supervisor last asked an agent to say where it stands. */
function nudgeLine(agent) {
  if (!agent || !agent.nudged_at) return null;
  const at = new Date(agent.nudged_at * 1000).toLocaleTimeString();
  return agent.nudge_held ? `進捗報告を促しました ${at} ／ 待機が終わるまで、これ以上は促しません` : `進捗報告を促しました ${at}`;
}

function agentRow(kind, key, title, agent, repo) {
  return {
    key, kind, title, agent, repo: repo.path, repoName: repo.name, nested: false, lane: null,
    thread: agent ? threadId(agent) : null, state: (agent && AGENT_STATE[agent.state]) || null,
    tooltip: [nudgeLine(agent), ...((agent && agent.commands) || []).map(commandLine)].filter(Boolean),
  };
}

function laneStages(lane) {
  return [lane.round ? `ラウンド ${lane.round}` : null, STAGE_JA[lane.stage] || lane.stage].filter(Boolean).join(" · ");
}

/** A lane and its worker are one row. A round closes its writer before its reviewer starts, so one at most is listed. */
function laneRow(lane, repo) {
  const worker = lane.agents.length ? lane.agents[lane.agents.length - 1] : null;
  const row = agentRow("lane", `lane:${repo.path}:${lane.lane}`, lane.lane, worker, repo);
  row.lane = lane;
  if (lane.reason) row.state = "stopped";
  row.tooltip = [laneStages(lane), ...(lane.waits || []), ...row.tooltip].filter(Boolean);
  return row;
}

/** The title of a lane's conversation: the lane, the worker's role and the round. */
function laneTitle(lane, worker) {
  if (!worker) return lane.lane;
  const round = worker.round || lane.round;
  return [lane.lane, ROLE_JA[worker.role] || worker.role, round ? `ラウンド ${round}` : null].filter(Boolean).join(" · ");
}

function implementsSpec(lane, investigation) {
  return !!lane.spec && lane.spec === (investigation.spec || `docs/specs/${investigation.name}.md`);
}

function mainRows(repo) {
  return repo.mains.map((a) => agentRow("main", `agent:${threadId(a)}`, a.title || a.name, a, repo));
}

/** One repository's investigations, each with its lanes under it, then its other sessions, then the other lanes. */
function groupRows(repo) {
  const rows = [], placed = new Set();
  // A failed thread heads its group and one whose state is not known ends it.
  const rank = (i) => (i.agent.state === "failed" ? 0 : i.agent.state === "unknown" ? 2 : 1);
  const investigations = [...repo.investigations].sort((a, b) => rank(a) - rank(b));
  for (const investigation of investigations) {
    rows.push(agentRow("investigate", `inv:${repo.path}:${investigation.name}`, investigation.name, investigation.agent, repo));
    for (const lane of repo.lanes) {
      if (placed.has(lane.lane) || !implementsSpec(lane, investigation)) continue;
      placed.add(lane.lane);
      rows.push({ ...laneRow(lane, repo), nested: true });
    }
  }
  for (const a of repo.others) rows.push(agentRow("session", `agent:${threadId(a)}`, a.title || a.name, a, repo));
  for (const lane of repo.lanes) if (!placed.has(lane.lane)) rows.push(laneRow(lane, repo));
  return rows;
}

/** agent-harness's repository, where main sessions start. */
function homeOf(repositories) {
  return repositories.find((r) => r.home) || repositories.find((r) => r.mains.length)
    || repositories.find((r) => r.name === "agent-harness") || null;
}

/** The sidebar: the main sessions whatever is chosen, then a group for each chosen repository that has threads. */
function sidebarModel(view, chosen) {
  const repositories = view.repositories || [];
  const home = homeOf(repositories);
  const ordered = home ? [home, ...repositories.filter((r) => r !== home)] : repositories;
  const known = [...chosen].filter((path) => repositories.some((r) => r.path === path));
  const groups = [];
  for (const repo of ordered) {
    if (known.length && !known.includes(repo.path)) continue;
    const rows = groupRows(repo);
    if (!rows.length) continue;
    groups.push({
      path: repo.path, name: repo.name, startable: repo.startable, count: rows.length, rows,
      wants: rows.some((row) => WANTS_OWNER.has(row.state)),
    });
  }
  return { home, mains: ordered.flatMap(mainRows), groups };
}

/** The row, listed or filtered away, that holds an agent. */
function rowOf(view, id) {
  const all = sidebarModel(view, []);
  return [...all.mains, ...all.groups.flatMap((g) => g.rows)].find((row) => row.thread === id) || null;
}

/** The row a key names, listed or filtered away. */
function rowByKey(view, key) {
  const all = sidebarModel(view, []);
  return [...all.mains, ...all.groups.flatMap((g) => g.rows)].find((row) => row.key === key) || null;
}
