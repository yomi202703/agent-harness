from __future__ import annotations

import asyncio
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harness/workers/scripts"))
import providers

VERSION = re.compile(r"\d+\.\d+\.\d+")
JOB_FAULT = "models"
LIMITS = {"update": 600, "list": 120, "version": 120, "try": 300, "forms": 300}
STOP_GRACE_S = 5
MODELS_READ_S = 30
FORMS_MODEL = "claude-haiku-5-5"
FORMS_PROMPT = "Run exactly this command with the Bash tool, once, in the foreground, then reply with done: {command}"
CODEX_FORMS_PROMPT = "Run exactly this shell command, once, in the foreground, then reply with done: {command}"


class CommandFailed(Exception):
    pass


def default_commands() -> dict:
    commands = {}
    for name, entry in providers.PROVIDERS.items():
        commands[name + "_version"] = entry.version_argv
        commands[name + "_update"] = entry.update_argv
        commands[name + "_list"] = providers.own_argv("read-list", name, "--version", "{version}")
        commands[name + "_try"] = providers.own_argv("try", name, "{model}", "{effort}")
    commands["claude_forms"] = ["claude", "-p", FORMS_PROMPT, "--model", FORMS_MODEL, "--setting-sources", "",
                                "--strict-mcp-config", "--no-session-persistence", "--allowedTools", "Bash"]
    commands["codex_forms"] = ["codex", "exec", providers.cx.BYPASS_FLAG, "--skip-git-repo-check", "--ephemeral",
                               "-c", "model_reasoning_effort=low", "-c", "agents.enabled=false",
                               "-c", "check_for_update_on_startup=false", CODEX_FORMS_PROMPT]
    return commands


def fill(argv: list, **values) -> list:
    filled = []
    for part in argv:
        part = str(part)
        for name, value in values.items():
            part = part.replace("{" + name + "}", value)
        filled.append(part)
    return filled


class Job:

    def __init__(self, resident, commands: dict, checkout: Path | None = None, limits: dict | None = None):
        self.resident = resident
        self.engine = resident.engine
        self.commands = commands
        self.checkout = Path(checkout) if checkout else ROOT
        self.limits = {**LIMITS, **(limits or {})}
        self.first = True


    def argv(self, name: str, **values) -> list:
        argv = self.commands.get(name)
        if not argv:
            raise CommandFailed(f"{name} is not a command this Supervisor was given")
        return fill(argv, **values)

    async def command(self, name: str, limit: float, **values):
        return await self.child(self.argv(name, **values), limit)

    async def child(self, argv: list, limit: float):
        try:
            process = await asyncio.create_subprocess_exec(
                *argv, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE, start_new_session=True)
        except OSError as exc:
            raise CommandFailed(f"{argv[0]} could not start: {exc}")
        task = asyncio.ensure_future(process.communicate())
        try:
            try:
                out, err = await asyncio.wait_for(asyncio.shield(task), limit)
            except asyncio.TimeoutError:
                await self.stop(process, task)
                raise CommandFailed(f"{' '.join(argv[:3])} did not end in {limit / 60:g} minutes "
                                    "and was stopped with every process it started")
        except asyncio.CancelledError:
            await self.stop(process, task)
            raise
        if process.returncode:
            raise CommandFailed(f"{' '.join(argv[:3])} exited {process.returncode}: "
                                f"{(err or out).decode(errors='replace').strip()[-300:]}")
        return out.decode(errors="replace")

    async def uncut(self, name: str, limit: float):
        argv = self.argv(name)
        loop = asyncio.get_running_loop()
        with tempfile.TemporaryFile() as output:
            try:
                process = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                                           start_new_session=True)
            except OSError as exc:
                raise CommandFailed(f"{argv[0]} could not start: {exc}")
            began, told = loop.time(), False
            while process.poll() is None:
                if not told and loop.time() - began >= limit:
                    told = True
                    self.fault(name + " limit", f"{name} did not end in {limit / 60:g} minutes; "
                                                "it is not stopped, and the pass waits for it")
                    await self.flush()
                await asyncio.sleep(min(0.2, limit))
            if not told:
                self.clear(name + " limit")
            if process.returncode:
                output.seek(0)
                raise CommandFailed(f"{' '.join(argv[:3])} exited {process.returncode}: "
                                    f"{output.read().decode(errors='replace').strip()[-300:]}")

    @staticmethod
    async def stop(process, task):
        for sign in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(process.pid, sign)
            except (ProcessLookupError, PermissionError):
                pass
            await asyncio.wait([task], timeout=STOP_GRACE_S)


    @property
    def reports(self) -> dict:
        return self.engine.s.setdefault("model_reports", {})

    def fault(self, command: str, reason: str):
        self.engine.fault(JOB_FAULT, command, reason)
        prior = self.reports.get(command)
        if prior and prior.get("reason") == reason:
            prior["at"] = self.engine.clock()
            prior.pop("ended", None)
            return
        self.reports[command] = dict(reason=reason, reported=False, at=self.engine.clock())

    def clear(self, command: str):
        self.engine.fault(JOB_FAULT, command)
        prior = self.reports.get(command)
        if prior and not prior["reported"]:
            prior["ended"] = True
        else:
            self.reports.pop(command, None)

    def recipients(self) -> list:
        sessions = self.engine.s["sessions"]
        found = []
        for key, session in sessions.items():
            if session.get("liveness") != "open" or session.get("worker"):
                continue
            try:
                same = Path(session.get("repository") or "").resolve() == self.checkout.resolve()
            except OSError:
                same = False
            if same:
                found.append(dict(session, key=key))
        return found

    async def flush(self):
        pending = [(command, report) for command, report in self.reports.items() if not report.get("reported")]
        if not pending:
            return
        text = "\n".join(f"Models and providers: {command}: {report['reason']}"
                         + (" (it has succeeded since)" if report.get("ended") else "")
                         for command, report in pending)
        sent = [await self.resident.send_one(session, {}, text) for session in self.recipients()]
        if not any(sent):
            return
        for command, report in pending:
            report["reported"] = True
            if report.get("ended"):
                self.reports.pop(command)
        self.engine.registry.save()


    async def version(self, provider: str) -> str | None:
        name = provider + "_version"
        try:
            out = await self.command(name, self.limits["version"])
        except CommandFailed as exc:
            self.fault(name, str(exc))
            return None
        found = VERSION.search(out)
        if not found:
            self.fault(name, f"`{provider} --version` printed no version: {out.strip()[:100]!r}")
            return None
        self.clear(name)
        return found.group(0)

    async def update(self, provider: str):
        name = provider + "_update"
        try:
            await self.uncut(name, self.limits["update"])
        except CommandFailed as exc:
            self.fault(name, str(exc))
        else:
            self.clear(name)

    async def check_forms(self, version: str | None, runtime: str = "claude"):
        command = runtime + "_forms"
        if sys.platform != "darwin" or not version or not self.commands.get(command):
            return
        from harness.supervisor import command_watch
        record = command_watch.FORMS_RECORD[runtime]
        name = "Claude Code" if runtime == "claude" else "Codex"
        held = self.engine.s.get(record)
        if held and held["version"] == version:
            return
        marker = "harness-forms-" + uuid.uuid4().hex
        argv = self.argv(command, command=command_watch.forms_command(marker))
        look = command_watch.look_for_forms if runtime == "claude" else command_watch.look_for_codex_forms
        loop = asyncio.get_running_loop()
        passed, wrong, ended = False, None, "did not start"
        with tempfile.TemporaryDirectory(prefix="harness-forms-") as scratch:
            try:
                process = await asyncio.create_subprocess_exec(
                    *argv, cwd=scratch, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
            except OSError:
                pass
            else:
                task = asyncio.ensure_future(process.wait())
                system, began = command_watch.System(), loop.time()
                try:
                    while not passed and not task.done() and loop.time() - began < self.limits["forms"]:
                        passed, reason = await asyncio.to_thread(look, system, process.pid, marker)
                        wrong = reason or wrong
                        await asyncio.sleep(0.2)
                    await asyncio.wait([task], timeout=max(0, self.limits["forms"] - (loop.time() - began)))
                    ended = f"exit {process.returncode}" if task.done() else "did not end in time"
                finally:
                    if not task.done():
                        await self.stop(process, task)
        if not passed and not wrong:
            what = "`claude -p`" if runtime == "claude" else "`codex exec`"
            self.fault(command, f"the Bash command forms of {name} {version} could not be checked: "
                                f"{what} ran no command that was seen ({ended})")
            return
        self.engine.s[record] = dict(version=version, passed=passed, reason=None if passed else wrong,
                                     at=self.engine.clock())
        if passed:
            self.clear(command)
        else:
            self.fault(command, f"{name} {version}: {wrong}; no {name} command is judged idle or "
                                "stopped until a later version passes this check")
        self.engine.registry.save()

    async def read_list(self, provider: str, version: str | None):
        name = provider + "_list"
        if provider == "codex" and not version:
            held = dict(ok=False, reason="the `codex --version` read gave no version, so the Codex list is not read")
        else:
            try:
                out = await self.command(name, self.limits["list"], version=version or "")
                held = json.loads(out.strip().splitlines()[-1])
                if not isinstance(held, dict) or "ok" not in held:
                    raise ValueError("no result object")
            except CommandFailed as exc:
                held = dict(ok=False, reason=str(exc))
            except (ValueError, IndexError) as exc:
                held = dict(ok=False, reason=f"{name} printed no result: {exc}")
        held["read_at"] = self.engine.clock()
        if held["ok"]:
            self.clear(name)
        else:
            self.fault(name, str(held.get("reason") or "the list is unreadable"))
        self.resident.lists[provider] = held

    async def choices(self) -> dict:
        try:
            data = providers.parse_models(await self.child(providers.committed_argv(self.checkout), MODELS_READ_S))
        except (CommandFailed, providers.ChoiceRefused) as exc:
            self.fault("models.toml", str(exc))
            return {}
        self.clear("models.toml")
        found = {}
        for role in providers.ROLES:
            try:
                found[role] = providers.role_choice(role, data)
            except providers.ChoiceRefused as exc:
                self.fault("choice " + role, str(exc))
        return found

    def check_choices(self, choices: dict) -> dict:
        offered = {}
        for role, choice in choices.items():
            if not (self.resident.lists.get(choice["provider"]) or {}).get("ok"):
                continue
            try:
                providers.check_offered(role, choice, self.resident.lists)
            except providers.ChoiceRefused as exc:
                self.fault("choice " + role, str(exc))
            else:
                self.clear("choice " + role)
                offered[role] = choice
        return offered

    @property
    def tries(self) -> dict:
        return self.engine.s.setdefault("model_tries", {})

    async def try_choice(self, provider: str, version: str, model: str, effort: str, roles: list):
        name = f"try {provider} {model} {effort}"
        what = f"{', '.join(roles)} ({provider} {model} at {effort}, version {version})"
        try:
            out = await self.command(provider + "_try", self.limits["try"], model=model, effort=effort)
            result = json.loads(out.strip().splitlines()[-1])
        except CommandFailed as exc:
            self.fault(name, f"{what}: the try's run failed: {exc}")
            return
        except (ValueError, IndexError):
            self.fault(name, f"{what}: the try printed no result")
            return
        if result.get("status") != "recorded":
            self.fault(name, f"{what}: the try's record was not read: {result.get('reason')}")
            return
        recorded_version = result.get("version") or version
        key = json.dumps([provider, recorded_version, model, effort])
        self.tries[key] = dict(provider=provider, version=recorded_version, model=model, effort=effort,
                               roles=roles, at=self.engine.clock(), matches=bool(result.get("matches")),
                               found=result.get("found"), differs=result.get("differs"))
        if result.get("matches"):
            self.clear(name)
        else:
            self.fault(name, f"{what}: the record differs from the choice: {result.get('differs')}")
        self.engine.registry.save()

    async def run(self):
        before = {p: await self.version(p) for p in providers.PROVIDERS}
        if self.first:
            for provider in providers.PROVIDERS:
                await self.read_list(provider, before[provider])
            self.resident.lists_ready.set()
            await self.flush()
        for provider in providers.PROVIDERS:
            await self.update(provider)
        versions = {p: await self.version(p) for p in providers.PROVIDERS}
        for provider in providers.PROVIDERS:
            await self.read_list(provider, versions[provider])
        self.resident.lists_ready.set()
        self.first = False
        await self.check_forms(versions.get("claude"))
        await self.check_forms(versions.get("codex"), "codex")
        offered = self.check_choices(await self.choices())
        by_choice: dict = {}
        for role, choice in offered.items():
            by_choice.setdefault((choice["provider"], choice["model"], choice["effort"]), []).append(role)
        for (provider, model, effort), roles in by_choice.items():
            held = self.resident.lists.get(provider) or {}
            version = held.get("version") if provider == "claude" else versions.get(provider)
            if not version or json.dumps([provider, version, model, effort]) in self.tries:
                continue
            await self.try_choice(provider, version, model, effort, roles)
        await self.flush()
        self.engine.registry.save()
