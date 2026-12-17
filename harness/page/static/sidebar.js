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

/** A stop of an agent that no one has answered yet, a recorded stop's ground, or the wait on a usage limit. */
function stopLine(agent) {
  const found = agent && agent.patrol;
  if (!found) return null;
  const time = (epoch) => new Date(epoch * 1000).toLocaleTimeString();
  if (found.state === "recorded") return `止まっています（記録された理由: ${found.ground}）`;
  if (found.state === "woken") return `止まりを受けて再開を促しました ${time(found.woken_at)}`;
  if (found.held && !found.id) return `利用上限の解除を待っています（${found.held.error}）`;
  const held = found.held ? `／ 利用上限の解除を待っています（${found.held.error}）` : "";
  if (!found.told_at) return `止まっています（${time(found.turn_ended_at)} に終了）／ まだ誰にも伝えていません ${held}`.trim();
  return `止まっています（${time(found.turn_ended_at)} に終了）／ ${time(found.told_at)} に伝えました ${held}`.trim();
}

const FOLLOW_JA = { resumed: "再開した", "replied only": "返信のみ", "stopped anew": "改めて止まった" };

/** What a worker's last answered rest led to, the status line it rests with, and when it was last sent a text. */
function followLine(agent) {
  const found = agent && agent.follow;
  if (!found) return null;
  const time = (epoch) => new Date(epoch * 1000).toLocaleTimeString();
  const led = found.outcome ? FOLLOW_JA[found.outcome] || found.outcome : "どれでもない";
  return `答えた待機の結果: ${led} ／ 状態行: ${found.line || "なし"}${found.last_text_at ? ` ／ 最後の送信 ${time(found.last_text_at)}` : ""}`;
}

function agentRow(kind, key, title, agent, repo) {
  return {
    key, kind, title, agent, repo: repo.path, repoName: repo.name, nested: false, lane: null,
    thread: agent ? threadId(agent) : null, state: (agent && AGENT_STATE[agent.state]) || null,
    tooltip: [stopLine(agent), followLine(agent), ...((agent && agent.commands) || []).map(commandLine)].filter(Boolean),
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
