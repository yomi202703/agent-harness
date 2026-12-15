#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import tomllib
import uuid
from dataclasses import dataclass
from typing import Callable

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import flags
import codex_client as cx
sys.path.append(str(Path(__file__).resolve().parents[3] / "scripts"))
from one_line_parser import OneLineParser

ROLES = ("investigate", "bare", "writer", "reviewer")
KEYS = ("provider", "model", "effort")
MODELS_PATH = "harness/config/models.toml"

TRY_PROMPT = "Answer with one word: ok."
CLAUDE_ISOLATING = ("--safe-mode", "--setting-sources", "", "--strict-mcp-config", "--disable-slash-commands")


class ChoiceRefused(Exception):

    def __init__(self, message: str, code: str = "choice_refused"):
        super().__init__(message)
        self.code = code


class ListUnreadable(Exception):
    pass



def committed_argv(root: Path) -> list:
    return ["git", "-C", str(root), "show", f"main:{MODELS_PATH}"]


def committed_text(root: Path) -> str:
    try:
        proc = subprocess.run(committed_argv(root), capture_output=True, text=True, check=False, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise ChoiceRefused(f"{MODELS_PATH} cannot be read at main of {root}: {exc}", "models_unreadable")
    if proc.returncode:
        raise ChoiceRefused(f"{MODELS_PATH} cannot be read at main of {root}: "
                            f"{(proc.stderr or proc.stdout).strip()[:300]}", "models_unreadable")
    return proc.stdout


def parse_models(text: str) -> dict:
    try:
        data = tomllib.loads(text)
    except tomllib.TOMLDecodeError as exc:
        raise ChoiceRefused(f"{MODELS_PATH} is not valid TOML: {exc}", "models_unreadable")
    for name, table in data.items():
        if name not in ROLES:
            raise ChoiceRefused(f"{MODELS_PATH} holds {name!r}, which is not one of the roles "
                                f"({', '.join(ROLES)})", "models_unreadable")
        if not isinstance(table, dict):
            raise ChoiceRefused(f"{MODELS_PATH}: {name!r} is not a table", "models_unreadable")
        for key in table:
            if key not in KEYS:
                raise ChoiceRefused(f"{MODELS_PATH}: [{name}] holds the key {key!r}, and a role's table holds only "
                                    f"{', '.join(KEYS)}", "models_unreadable")
    return data


def provider_entry(role: str, name: object) -> "Provider":
    entry = PROVIDERS.get(name) if isinstance(name, str) else None
    if entry is None:
        raise ChoiceRefused(f"role {role} names provider {name!r}, which the provider table does not hold "
                            f"({', '.join(PROVIDERS)})", "provider_unknown")
    return entry


def role_choice(role: str, data: dict) -> dict:
    if role not in ROLES:
        raise ChoiceRefused(f"{role!r} is not one of the roles ({', '.join(ROLES)})", "role_unknown")
    table = data.get(role)
    if table is None:
        raise ChoiceRefused(f"{MODELS_PATH} has no [{role}] table", "choice_missing")
    for key in KEYS:
        if not isinstance(table.get(key), str) or not table[key].strip():
            raise ChoiceRefused(f"{MODELS_PATH} [{role}] lacks {key}", "choice_missing")
    provider_entry(role, table["provider"])
    return {key: table[key] for key in KEYS}


def committed_choice(role: str, root: Path | None = None) -> dict:
    return role_choice(role, parse_models(committed_text(Path(root) if root else ROOT)))


def committed_choices(roles, root: Path | None = None) -> dict:
    data = parse_models(committed_text(Path(root) if root else ROOT))
    return {role: role_choice(role, data) for role in roles}


def choice_text(choice: dict) -> str:
    return f"{choice['provider']} {choice['model']} at {choice['effort']}"



MODEL_LISTS_SECONDS = 20


def supervisor_lists() -> dict:
    sys.path.insert(0, str(ROOT))
    try:
        from harness.supervisor.supervisor import Refused, rpc
    finally:
        sys.path.pop(0)
    try:
        answer = rpc({"op": "model_lists"}, timeout=MODEL_LISTS_SECONDS, total=True)
    except Refused as exc:
        raise ChoiceRefused(f"the Supervisor refused the request for what the providers offer: {exc}",
                            "supervisor_refused")
    except (OSError, ValueError) as exc:
        raise ChoiceRefused(f"the Supervisor did not answer the request for what the providers offer: {exc}",
                            "supervisor_unanswered")
    lists = answer.get("lists")
    if not isinstance(lists, dict):
        raise ChoiceRefused("the Supervisor's answer holds no lists", "supervisor_unanswered")
    return lists


def offered_efforts(models: list, model: str) -> tuple[list | None, dict | None]:
    for entry in models:
        if entry.get("model") == model:
            return list(entry.get("efforts") or []), entry.get("upgrade")
    return None, None


def offered_models(held: dict) -> list:
    return sorted(m["model"] for m in held.get("models") or [] if m.get("efforts") and not m.get("upgrade"))


def check_offered(role: str, choice: dict, lists: dict) -> None:
    entry = provider_entry(role, choice.get("provider"))
    held = lists.get(entry.name)
    head = f"role {role} ({choice_text(choice)}) is refused"
    if not isinstance(held, dict):
        raise ChoiceRefused(f"{head}: the Supervisor holds no list for {entry.name}", "list_unreadable")
    if not held.get("ok"):
        raise ChoiceRefused(f"{head}: {entry.name}'s list cannot be read: {held.get('reason', 'unreadable')}",
                            "list_unreadable")
    efforts, upgrade = offered_efforts(held.get("models") or [], choice["model"])
    if efforts is None:
        offered = ", ".join(offered_models(held))
        raise ChoiceRefused(f"{head}: {entry.name} does not offer the model {choice['model']} "
                            f"(it offers: {offered or 'nothing'})", "model_not_offered")
    if upgrade:
        until = upgrade.get("retirement_at")
        raise ChoiceRefused(f"{head}: {entry.name} does not offer {choice['model']} as a choice, so migrate "
                            f"to {upgrade.get('model')}, as its service recommends"
                            + (f" (retirement_at {until})" if until else ""), "model_not_offered")
    if not efforts:
        raise ChoiceRefused(f"{head}: {entry.name} lists no effort for {choice['model']}, so it is not offered",
                            "model_not_offered")
    if choice["effort"] not in efforts:
        raise ChoiceRefused(f"{head}: {entry.name} offers {choice['model']} at {', '.join(efforts)}",
                            "effort_not_offered")


def require_offered(role: str, choice: dict) -> None:
    check_offered(role, choice, supervisor_lists())


def offering_providers(lists: dict, model: str) -> list:
    found = []
    for name in PROVIDERS:
        held = lists.get(name)
        if not isinstance(held, dict) or not held.get("ok"):
            continue
        if model in offered_models(held):
            found.append(name)
    return found


def lists_text(lists: dict) -> str:
    parts = []
    for name in PROVIDERS:
        held = lists.get(name)
        if not isinstance(held, dict) or not held.get("ok"):
            parts.append(f"{name}: unreadable")
            continue
        parts.append(f"{name}: {', '.join(offered_models(held)) or 'nothing'}")
    return "; ".join(parts)


def investigate_start_choice(base: dict, model: str | None, effort: str | None, lists: dict) -> dict:
    choice = dict(base)
    if model is not None:
        offering = offering_providers(lists, model)
        if len(offering) != 1:
            raise ChoiceRefused(
                "role investigate is refused: "
                + (f"{' and '.join(offering)} both offer" if offering else "no provider offers")
                + f" the model {model} (the lists: {lists_text(lists)})", "model_not_offered")
        choice.update(provider=offering[0], model=model)
    if effort is not None:
        choice["effort"] = effort
    check_offered("investigate", choice, lists)
    return choice


def inherited_choice(status: object, parent: str, lists: dict) -> dict:
    held = status if isinstance(status, dict) else {}
    lacking = [key for key in KEYS if not isinstance(held.get(key), str) or not held[key].strip()]
    if lacking:
        raise ChoiceRefused(f"the status.json of investigation {parent} holds no {', '.join(lacking)}, so a "
                            "spin-off has no choice to take from it", "choice_missing")
    choice = {key: held[key] for key in KEYS}
    provider_entry("investigate", choice["provider"])
    check_offered("investigate", choice, lists)
    return choice


def start_choice(model: str | None, effort: str | None, root: Path | None = None) -> dict:
    return investigate_start_choice(committed_choice("investigate", root), model, effort, supervisor_lists())


def require_choice(role: str, choice: object) -> dict:
    if (not isinstance(choice, dict) or not all(isinstance(choice.get(k), str) and choice[k] for k in KEYS)):
        raise ChoiceRefused(f"role {role} holds no recorded provider, model and effort", "choice_missing")
    provider_entry(role, choice["provider"])
    return {key: choice[key] for key in KEYS}



def claude_models(response: dict) -> dict:
    models = response.get("models") if isinstance(response, dict) else None
    version = response.get("claude_code_version") if isinstance(response, dict) else None
    if not isinstance(models, list) or not all(isinstance(m, dict) for m in models):
        raise ListUnreadable("the initialize response holds no models list")
    if not isinstance(version, str) or not version:
        raise ListUnreadable("the initialize response names no claude_code_version")
    found: dict[str, list] = {}
    for entry in models:
        model = entry.get("resolvedModel")
        if not isinstance(model, str) or not model:
            continue
        levels = entry.get("supportedEffortLevels")
        if levels is not None and not (isinstance(levels, list) and all(isinstance(x, str) for x in levels)):
            raise ListUnreadable(f"{model}: supportedEffortLevels is not a list of strings")
        found.setdefault(model, [])
        for level in levels or []:
            if level not in found[model]:
                found[model].append(level)
    return {"version": version,
            "models": [{"model": m, "efforts": e, "upgrade": None} for m, e in found.items()]}


def read_claude_list() -> dict:
    argv = ["claude", "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose",
            *CLAUDE_ISOLATING, "--settings", json.dumps(flags.claude_role_settings())]
    request = json.dumps({"type": "control_request", "request_id": "req_" + uuid.uuid4().hex[:8],
                          "request": {"subtype": "initialize"}}) + "\n"
    with tempfile.TemporaryDirectory(prefix="claude-list-") as directory:
        try:
            proc = subprocess.run(argv, input=request, cwd=directory, capture_output=True, text=True, check=False)
        except OSError as exc:
            raise ListUnreadable(f"claude could not start: {exc}")
    response = None
    for line in proc.stdout.splitlines():
        try:
            value = json.loads(line)
        except ValueError:
            continue
        if isinstance(value, dict) and value.get("type") == "control_response":
            inner = value.get("response")
            if isinstance(inner, dict) and inner.get("subtype") == "success" \
                    and isinstance(inner.get("response"), dict):
                response = inner["response"]
    if response is None:
        raise ListUnreadable(f"claude exited {proc.returncode} and printed no response to initialize: "
                             f"{proc.stderr.strip()[-200:]}")
    return claude_models(response)


def codex_models(catalog: dict, cache: dict, version: str) -> dict:
    entries = catalog.get("models") if isinstance(catalog, dict) else None
    cached = cache.get("models") if isinstance(cache, dict) else None
    if not isinstance(entries, list) or not isinstance(cached, list):
        raise ListUnreadable("codex debug models printed no models list, or its cache holds none")
    stripped = [{k: v for k, v in e.items() if k != "base_instructions"} if isinstance(e, dict) else e
                for e in entries]
    if stripped != cached:
        raise ListUnreadable("codex debug models printed a list that is not its cache's, the bundled catalog "
                             "it falls back to when the fetch fails")
    if cache.get("client_version") != version:
        raise ListUnreadable(f"the cache's client_version {cache.get('client_version')!r} is not the running "
                             f"codex's {version}")
    found = []
    for entry in entries:
        if not isinstance(entry.get("slug"), str) or not isinstance(entry.get("visibility"), str) \
                or not isinstance(entry.get("supported_reasoning_levels"), list):
            raise ListUnreadable("a catalog entry lacks slug, visibility or supported_reasoning_levels")
        if entry["visibility"] != "list":
            continue
        efforts = []
        for level in entry["supported_reasoning_levels"]:
            if not isinstance(level, dict) or not isinstance(level.get("effort"), str):
                raise ListUnreadable(f"{entry['slug']}: a supported_reasoning_levels item holds no effort")
            efforts.append(level["effort"])
        upgrade = entry.get("upgrade")
        if upgrade is not None and not isinstance(upgrade, dict):
            raise ListUnreadable(f"{entry['slug']}: upgrade is not an object")
        found.append({"model": entry["slug"], "efforts": efforts,
                      "upgrade": ({"model": upgrade.get("model"), "retirement_at": upgrade.get("retirement_at")}
                                  if upgrade else None)})
    return {"version": version, "models": found}


def read_codex_list(version: str) -> dict:
    owner_auth = cx.codex_home() / "auth.json"
    root = Path(tempfile.mkdtemp(prefix="codex-list-"))
    try:
        env = cx._prompt_environment(root, owner_auth, os.environ)
        chome = Path(env["CODEX_HOME"])
        try:
            proc = subprocess.run(["codex", "debug", "models"], env=env, cwd=root / "home", capture_output=True,
                                  text=True, stdin=subprocess.DEVNULL, check=False)
        except OSError as exc:
            raise ListUnreadable(f"codex could not start: {exc}")
        if proc.returncode:
            raise ListUnreadable(f"codex debug models exited {proc.returncode}: {proc.stderr.strip()[-200:]}")
        try:
            catalog = json.loads(proc.stdout)
        except ValueError:
            raise ListUnreadable("codex debug models printed no JSON object")
        try:
            cache = json.loads((chome / "models_cache.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise ListUnreadable("codex debug models left no readable models_cache.json in its home")
        return codex_models(catalog, cache, version)
    finally:
        cx._keep_refreshed_login(root / "codex-home" / "auth.json", owner_auth)
        shutil.rmtree(root, ignore_errors=True)



def claude_transcript_lines(session: str) -> list:
    projects = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    lines = []
    for path in projects.glob(f"*/{session}.jsonl"):
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                value = json.loads(line)
            except ValueError:
                continue
            if isinstance(value, dict):
                lines.append(value)
    return lines


def forget_claude_session(session: str) -> None:
    projects = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude") / "projects"
    for path in projects.glob(f"*/{session}.jsonl"):
        path.unlink(missing_ok=True)
        shutil.rmtree(path.with_suffix(""), ignore_errors=True)
        try:
            path.parent.rmdir()
        except OSError:
            pass


def judge_claude_try(lines: list, model: str, effort: str) -> dict:
    assistants = [line for line in lines if line.get("type") == "assistant"]
    if not assistants:
        return {"status": "unrecorded", "reason": "the transcript holds no assistant line"}
    models, efforts, speeds, versions = [], [], [], []
    for line in assistants:
        message = line.get("message") if isinstance(line.get("message"), dict) else {}
        usage = message.get("usage") if isinstance(message.get("usage"), dict) else {}
        found = (message.get("model"), line.get("effort"), usage.get("speed"))
        if not all(isinstance(v, str) and v for v in found):
            return {"status": "unrecorded", "reason": "an assistant line lacks message.model, effort or "
                    f"message.usage.speed (model {found[0]!r}, effort {found[1]!r}, speed {found[2]!r})"}
        for bucket, value in zip((models, efforts, speeds), found):
            if value not in bucket:
                bucket.append(value)
        if isinstance(line.get("version"), str) and line["version"] not in versions:
            versions.append(line["version"])
    if len(versions) != 1:
        return {"status": "unrecorded", "reason": f"the assistant lines name {len(versions)} versions"}
    differs = []
    if models != [model]:
        differs.append(f"model {', '.join(models)} (chosen {model})")
    if efforts != [effort]:
        differs.append(f"effort {', '.join(efforts)} (chosen {effort})")
    if speeds != ["standard"]:
        differs.append(f"speed {', '.join(speeds)} (chosen standard)")
    return {"status": "recorded", "version": versions[0], "matches": not differs,
            "found": {"models": models, "efforts": efforts, "speeds": speeds},
            **({"differs": "; ".join(differs)} if differs else {})}


def claude_error(stdout: str) -> str:
    try:
        return str(json.loads(stdout)["result"])[-300:]
    except (ValueError, KeyError, TypeError):
        return stdout.strip()[-300:]


def try_claude(model: str, effort: str) -> dict:
    session = str(uuid.uuid4())
    settings = flags.claude_role_settings(available_model=model)
    argv = ["claude", "-p", *CLAUDE_ISOLATING, "--output-format", "json", "--model", model, "--effort", effort,
            "--session-id", session, "--settings", json.dumps(settings), "--tools", "",
            "--permission-mode", "dontAsk"]
    try:
        with tempfile.TemporaryDirectory(prefix="claude-try-") as directory:
            try:
                proc = subprocess.run(argv, input=TRY_PROMPT, cwd=directory, capture_output=True, text=True,
                                      check=False)
            except OSError as exc:
                return {"status": "unrecorded", "reason": f"claude could not start: {exc}"}
        if proc.returncode:
            return {"status": "unrecorded", "reason": f"claude exited {proc.returncode}: "
                    f"{proc.stderr.strip()[-300:] or claude_error(proc.stdout)}"}
        lines = claude_transcript_lines(session)
        if not lines:
            return {"status": "unrecorded", "reason": "no transcript was found for the try's session"}
        return judge_claude_try(lines, model, effort)
    finally:
        forget_claude_session(session)


def judge_codex_try(stdout: str, rollout: list, model: str, effort: str) -> dict:
    contexts = [line.get("payload") or {} for line in rollout if line.get("type") == "turn_context"]
    if not contexts:
        return {"status": "unrecorded", "reason": "the rollout holds no turn_context line"}
    if not all(isinstance(c.get("model"), str) and c["model"] and isinstance(c.get("effort"), str)
               and c["effort"] for c in contexts):
        return {"status": "unrecorded", "reason": "a turn_context line lacks model or effort"}
    tiers = []
    for line in rollout:
        settings = (line.get("payload") or {}).get("thread_settings") if isinstance(line.get("payload"), dict) else None
        if isinstance(settings, dict) and isinstance(settings.get("service_tier"), str):
            tiers.append(settings["service_tier"])
    if not tiers:
        return {"status": "unrecorded", "reason": "no thread_settings in the rollout names a service_tier"}
    errors = []
    for event in cx.iter_events(stdout):
        item = event.get("item")
        if isinstance(item, dict) and item.get("type") == "error":
            errors.append(str(item.get("message") or item))
    models = list(dict.fromkeys(c["model"] for c in contexts))
    efforts = list(dict.fromkeys(c["effort"] for c in contexts))
    speeds = list(dict.fromkeys(tiers))
    differs = []
    if models != [model]:
        differs.append(f"model {', '.join(models)} (chosen {model})")
    if efforts != [effort]:
        differs.append(f"effort {', '.join(efforts)} (chosen {effort})")
    if speeds != ["default"]:
        differs.append(f"service_tier {', '.join(speeds)} (chosen default)")
    if errors:
        differs.append("the --json stream holds an error item: " + " | ".join(errors))
    return {"status": "recorded", "matches": not differs,
            "found": {"models": models, "efforts": efforts, "speeds": speeds},
            **({"differs": "; ".join(differs)} if differs else {})}


def try_codex(model: str, effort: str) -> dict:
    try:
        run, rollout = cx.prompt_chosen(TRY_PROMPT, model=model, effort=effort)
    except cx.CodexOpsError as exc:
        return {"status": "unrecorded", "reason": f"the try failed: {exc}"}
    except OSError as exc:
        return {"status": "unrecorded", "reason": f"codex could not start: {exc}"}
    judged = judge_codex_try(run.stdout, rollout, model, effort)
    if judged["status"] == "recorded":
        judged["version"] = cx.check_version()
    return judged


def own_argv(*arguments: str) -> list:
    return [sys.executable, str(Path(__file__).resolve()), *arguments]



def claude_worker_args(model: str, effort: str, *, profile: str = "lane", investigation: str | None = None,
                       checkout: str | None = None) -> list:
    if profile == "fullauto":
        return flags.claude_args(model, effort, fullauto=True, hooks=fullauto_hooks())
    if profile != "investigate":
        return flags.claude_args(model, effort)
    return [*flags.claude_args(model, effort, worker=False, hooks=claude_investigate_hooks(investigation, checkout)),
            "--permission-mode", "auto"]


def fullauto_hooks() -> dict:
    command = f"{shlex.quote(sys.executable)} {shlex.quote(str(ROOT / 'harness/hooks/fullauto_stop.py'))}"
    return {"Stop": [{"hooks": [{"type": "command", "command": command, "timeout": 30}]}]}


def codex_worker_args(model: str, effort: str, *, profile: str = "lane", investigation: str | None = None,
                      checkout: str | None = None) -> list:
    args = flags.codex_args(model, effort)
    if profile != "investigate":
        return guarded_codex_args(args)
    return guarded_codex_args(args, investigation, checkout)



def main_checkout() -> Path:
    found = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--path-format=absolute", "--git-common-dir"],
                           capture_output=True, text=True)
    return Path(found.stdout.strip()).parent if found.returncode == 0 else ROOT


def host_guards():
    if str(ROOT) not in sys.path:
        sys.path.append(str(ROOT))
    from harness.agent_host import guards
    return guards


def claude_investigate_hooks(investigation: str, checkout: str | None) -> dict:
    guards = host_guards()
    try:
        return guards.claude_write_guard(guards.machine_python(ROOT), main_checkout(), investigation=investigation,
                                         checkout=checkout)
    except guards.GuardError as exc:
        raise ChoiceRefused(f"the write guard of this session cannot be given: {exc}", "guard_unlisted")


def listed_codex_hooks(args: list, cwd, hooks: dict) -> list:
    def refused(reason: str) -> ChoiceRefused:
        return ChoiceRefused(f"the guards of this session cannot be checked: {reason}", "guard_unlisted")

    guards = host_guards()
    try:
        entry = cx.hooks_list(args, cwd)
    except cx.CodexOpsError as exc:
        raise refused(f"Codex's hook list cannot be had: {exc}")
    said = ", ".join(map(str, [*(entry.get("errors") or []), *(entry.get("warnings") or [])]))
    try:
        guards.hashes_of(hooks, entry["hooks"])
    except guards.GuardError as exc:
        raise refused(f"{exc}{f' ({said[:400]})' if said else ''}")
    return entry["hooks"]


def trusted_codex_args(hooks: dict, args: list, cwd) -> list:
    guards = host_guards()
    first = listed_codex_hooks(args, cwd, hooks)
    state = {**guards.trust_state(guards.hashes_of(hooks, first)), **guards.guards_off(first)}
    guarded = [*args, "-c", f"hooks.state={guards.toml_inline(state)}"]
    wrong = guards.problems(hooks, listed_codex_hooks(guarded, cwd, hooks), herdr_off=False)
    if wrong:
        raise ChoiceRefused(f"the guards of this session cannot be checked: {', and '.join(wrong)}",
                            "guard_unlisted")
    return guarded


def guarded_codex_args(args: list, investigation: str | None = None, checkout: str | None = None) -> list:
    guards = host_guards()
    try:
        hooks = guards.codex_hooks(guards.machine_python(ROOT), main_checkout(), investigation=investigation,
                                   checkout=checkout)
    except guards.GuardError as exc:
        raise ChoiceRefused(f"the guards of this session cannot be checked: {exc}", "guard_unlisted")
    return trusted_codex_args(hooks, [*args, *guards.hook_args(hooks)], checkout or ROOT)


def resumed_codex_args(args: list, cwd) -> list:
    guards = host_guards()
    hooks = guards.registered_hooks(args)
    if not guards.declared(hooks):
        raise ChoiceRefused("the launch registers no guard to trust again", "guard_unlisted")
    return trusted_codex_args(hooks, args, cwd)


@dataclass
class Provider:
    name: str
    executable: str
    worker_args: Callable[..., list]
    first_prompt: str
    later_prompt: str
    blocked_hold_s: float | None
    version_argv: list
    update_argv: list
    read_list: Callable[[str], dict]
    try_choice: Callable[[str, str], dict]
    leaves_review_process: bool = False


PROVIDERS: dict[str, Provider] = {
    "claude": Provider(
        name="claude", executable="claude",
        worker_args=claude_worker_args,
        first_prompt="argv-last", later_prompt="herdr", blocked_hold_s=15.0,
        read_list=lambda version: read_claude_list(), try_choice=try_claude,
        version_argv=["claude", "--version"], update_argv=["claude", "update"]),
    "codex": Provider(
        name="codex", executable="codex",
        worker_args=codex_worker_args,
        first_prompt="argv-last", later_prompt="codex-queue", blocked_hold_s=None, leaves_review_process=True,
        read_list=read_codex_list, try_choice=try_codex,
        version_argv=["codex", "--version"], update_argv=own_argv("update-codex")),
}


def get(name: str) -> Provider:
    entry = PROVIDERS.get(name)
    if entry is None:
        raise ChoiceRefused(f"{name!r} is not a provider the provider table holds ({', '.join(PROVIDERS)})",
                            "provider_unknown")
    return entry


def agent_names() -> set:
    return {entry.executable for entry in PROVIDERS.values()}



def print_lists(lists: dict) -> None:
    for name in PROVIDERS:
        held = lists.get(name)
        if not isinstance(held, dict):
            print(f"{name}: the Supervisor holds no list")
            continue
        read_at = held.get("read_at")
        stamp = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(read_at)) if read_at else "never"
        if not held.get("ok"):
            print(f"{name}: unreadable at {stamp}: {held.get('reason')}")
            continue
        print(f"{name} {held.get('version')} (read {stamp})")
        for entry in held["models"]:
            note = ""
            if entry.get("upgrade"):
                note = f"  [not offered: migrate to {entry['upgrade'].get('model')}, retirement_at " \
                       f"{entry['upgrade'].get('retirement_at')}]"
            elif not entry["efforts"]:
                note = "  [not offered: no effort]"
            print(f"  {entry['model']}: {', '.join(entry['efforts']) or '-'}{note}")


def check_file(path: Path, lists: dict) -> int:
    try:
        data = parse_models(Path(path).read_text(encoding="utf-8"))
    except OSError as exc:
        print(f"{path}: cannot be read: {exc}")
        return 1
    except ChoiceRefused as exc:
        print(f"every role refused: {exc}")
        return 1
    status = 0
    for role in ROLES:
        try:
            choice = role_choice(role, data)
            check_offered(role, choice, lists)
        except ChoiceRefused as exc:
            print(f"{role}: refused: {exc}")
            status = 1
        else:
            print(f"{role}: offered: {choice_text(choice)}")
    return status


def main(argv=None) -> int:
    parser = OneLineParser(prog="providers.py")
    parser.add_argument("--check", metavar="FILE")
    commands = parser.add_subparsers(dest="command")
    read = commands.add_parser("read-list")
    read.add_argument("provider", choices=sorted(PROVIDERS))
    read.add_argument("--version", required=True)
    tried = commands.add_parser("try")
    tried.add_argument("provider", choices=sorted(PROVIDERS))
    tried.add_argument("model")
    tried.add_argument("effort")
    commands.add_parser("update-codex")
    args = parser.parse_args(argv)
    if args.command in ("read-list", "try"):
        signal.signal(signal.SIGTERM, lambda *_: sys.exit(128 + signal.SIGTERM))
    if args.command == "read-list":
        try:
            held = get(args.provider).read_list(args.version)
        except ListUnreadable as exc:
            print(json.dumps({"ok": False, "reason": str(exc)}))
            return 0
        print(json.dumps({"ok": True, **held}))
        return 0
    if args.command == "try":
        print(json.dumps(get(args.provider).try_choice(args.model, args.effort)))
        return 0
    if args.command == "update-codex":
        try:
            print(json.dumps(cx.update_codex()))
        except cx.CodexOpsError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        return 0
    try:
        lists = supervisor_lists()
    except ChoiceRefused as exc:
        print(f"providers.py: {exc}", file=sys.stderr)
        return 1
    if args.check:
        return check_file(Path(args.check), lists)
    print_lists(lists)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
