"""The Supervisor's hourly job: update the providers, read what they offer, and
try each role's choice (docs/specs/model-choice.md item 6).

One pass: read `claude --version` and `codex --version`, run `claude update`
and the Codex client's `update_codex()`, read both versions again, read each
provider's list of models and efforts (providers.py `read-list`), check every
role's choice of `harness/config/models.toml` as committed on the local main of
this checkout against it, and try each choice that has no record under the
provider's version as just read. The first pass reads the lists before its
update too, so a start never waits for an update that does not end.

Every command runs as a child process the event loop waits on without
blocking (the socket keeps answering), in a process group of its own, under a
time limit: 10 minutes for an update, 2 minutes for a list read and a
`--version` read, 5 minutes for a try. A command that reaches its limit is stopped with every process it started,
except an update, which is never cut off halfway: it is reported at its limit
and waited for. Nothing a try finds refuses or stops a start or a round; a
fault is one notice to every open session of the agent-harness main checkout
that is not a worker, once per reason; one no session received is kept and
told at the next pass.

Held in memory by `Resident` (`lists`): each provider's last read, the list or,
when that read was unreadable, only the reason. Held in the registry:
`model_tries`, one record per provider, version, model and effort tried, and
`model_reports`, each fault and whether it was reported.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "harness/workers/scripts"))
import providers  # noqa: E402

VERSION = re.compile(r"\d+\.\d+\.\d+")
JOB_FAULT = "models"
# Seconds each command may run, and what a stopped one gets to put a refreshed
# login back and remove its directories before it is killed.
LIMITS = {"update": 600, "list": 120, "version": 120, "try": 300}
STOP_GRACE_S = 5
# Seconds the `git show` that reads models.toml may run.
MODELS_READ_S = 30


class CommandFailed(Exception):
    """A command of the pass that did not give its result; the message is the reason."""


def default_commands() -> dict:
    """The production commands of the pass. A `--config` file names its own;
    `{version}`, `{model}` and `{effort}` in an argv element are filled in."""
    commands = {}
    for name, entry in providers.PROVIDERS.items():
        commands[name + "_version"] = entry.version_argv
        commands[name + "_update"] = entry.update_argv
        commands[name + "_list"] = providers.own_argv("read-list", name, "--version", "{version}")
        commands[name + "_try"] = providers.own_argv("try", name, "{model}", "{effort}")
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
    """One resident Supervisor's model job. `resident` is its `Resident`."""

    def __init__(self, resident, commands: dict, checkout: Path | None = None, limits: dict | None = None):
        self.resident = resident
        self.engine = resident.engine
        self.commands = commands
        self.checkout = Path(checkout) if checkout else ROOT
        self.limits = {**LIMITS, **(limits or {})}
        self.first = True

    # ---- commands

    def argv(self, name: str, **values) -> list:
        argv = self.commands.get(name)
        if not argv:
            raise CommandFailed(f"{name} is not a command this Supervisor was given")
        return fill(argv, **values)

    async def command(self, name: str, limit: float, **values):
        """Run the named command; its stdout, as `child` gives it."""
        return await self.child(self.argv(name, **values), limit)

    async def child(self, argv: list, limit: float):
        """Run argv; its stdout. Raises CommandFailed with the reason.
        Past its limit it is stopped with every process it started."""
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
        """Run an update, which is never cut off halfway: past its limit it is
        reported and waited for, and a Supervisor that stops leaves it running.
        So it is not an asyncio child, whose transport is killed with the loop,
        and it writes to a file, not to a pipe that would close on it."""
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
                # Ended within its limit: a later limit is reported again.
                self.clear(name + " limit")
            if process.returncode:
                output.seek(0)
                raise CommandFailed(f"{' '.join(argv[:3])} exited {process.returncode}: "
                                    f"{output.read().decode(errors='replace').strip()[-300:]}")

    @staticmethod
    async def stop(process, task):
        """End the command's whole process group: SIGTERM, on which providers.py
        cleans up after itself, then SIGKILL to what is left of it."""
        for sign in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(process.pid, sign)
            except (ProcessLookupError, PermissionError):
                pass
            await asyncio.wait([task], timeout=STOP_GRACE_S)

    # ---- faults and notices

    @property
    def reports(self) -> dict:
        return self.engine.s.setdefault("model_reports", {})

    def fault(self, command: str, reason: str):
        """Record a fault of the job; one notice per command and reason."""
        self.engine.fault(JOB_FAULT, command, reason)
        prior = self.reports.get(command)
        if prior and prior.get("reason") == reason:
            prior["at"] = self.engine.clock()
            prior.pop("ended", None)
            return
        self.reports[command] = dict(reason=reason, reported=False, at=self.engine.clock())

    def clear(self, command: str):
        """The command succeeded: a later failure is reported again. A fault no
        session has been told of yet is kept until one is."""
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
        """Tell every recipient the faults not yet reported, in one notice: a
        session's waiter holds one notice, and a second would replace it. What
        no session received is kept for the next pass."""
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

    # ---- the pass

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

    async def read_list(self, provider: str, version: str | None):
        """Read the provider's list and hold the result: the list, or only the reason."""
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
        # A list from an earlier read is not kept in place of an unreadable one.
        self.resident.lists[provider] = held

    async def choices(self) -> dict:
        """{role: choice} as committed on the local main of this checkout. A file
        that cannot be read, or a role it does not choose for, is a fault."""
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
        """Check every role's choice against the held lists; the roles offered.
        A role whose provider's list is unreadable was not found not offered:
        the list's own fault says why."""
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
        """One pass."""
        before = {p: await self.version(p) for p in providers.PROVIDERS}
        if self.first:
            # The first read of what the providers offer, before any update, so
            # a start never waits for an update that does not end.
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
        offered = self.check_choices(await self.choices())
        by_choice: dict = {}
        for role, choice in offered.items():
            by_choice.setdefault((choice["provider"], choice["model"], choice["effort"]), []).append(role)
        for (provider, model, effort), roles in by_choice.items():
            held = self.resident.lists.get(provider) or {}
            # Claude's version is the one its list names; Codex's the version read after the update.
            version = held.get("version") if provider == "claude" else versions.get(provider)
            if not version or json.dumps([provider, version, model, effort]) in self.tries:
                continue
            await self.try_choice(provider, version, model, effort, roles)
        await self.flush()
        self.engine.registry.save()
