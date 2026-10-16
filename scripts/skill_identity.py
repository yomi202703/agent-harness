"""One operation's current and previous skill ownership, independent of clients."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


def path_variants(raw: str | Path, home: Path) -> frozenset[Path]:
    text = str(raw)
    path = home / text[2:] if text.startswith('~/') else Path(text)
    return frozenset((Path(os.path.abspath(path)), path.resolve()))


@dataclass(frozen=True)
class SkillIdentity:
    name: str
    current_source: Path | None
    previous_sources: tuple[Path, ...]
    enabled: bool | None
    discovery: tuple[tuple[str, Path], ...]
    previous_discovery: tuple[Path, ...]

    @property
    def retired(self) -> bool:
        return self.current_source is None

    def discovery_dir(self, target: str) -> Path:
        return dict(self.discovery)[target]


class SkillContext:
    def __init__(self, identities: Iterable[SkillIdentity], roots: dict[str, Path], home: Path):
        self.identities = {item.name: item for item in sorted(identities, key=lambda item: item.name)}
        self.roots = dict(roots)
        self.home = home
        self.state_root = home / ".local/state/agent-harness"
        self._current_files: dict[Path, set[str]] = {}
        self._current_dirs: dict[Path, set[str]] = {}
        self._files: dict[Path, set[str]] = {}
        self._dirs: dict[Path, set[str]] = {}
        for item in self.identities.values():
            current = ([] if item.retired else [item.current_source])
            current.extend(path for _, path in item.discovery if not item.retired)
            previous = [*item.previous_sources, *item.previous_discovery]
            # Current roots also identify a retired skill's canonical discovery
            # entry when an older ledger has no enabled link for that skill.
            if item.retired:
                previous.extend(path for _, path in item.discovery)
            for directory in [*current, *previous]:
                for path in path_variants(directory, home):
                    self._dirs.setdefault(path, set()).add(item.name)
                for path in path_variants(directory / 'SKILL.md', home):
                    self._files.setdefault(path, set()).add(item.name)
            if not item.retired:
                for directory in (item.current_source,):
                    for path in path_variants(directory, home):
                        self._current_dirs.setdefault(path, set()).add(item.name)
                    for path in path_variants(directory / 'SKILL.md', home):
                        self._current_files.setdefault(path, set()).add(item.name)
                for _, directory in item.discovery:
                    # An installed link can still point at the previous source
                    # while this operation moves it to the current source.
                    lexical = (Path(os.path.abspath(directory)), directory.parent.resolve() / directory.name)
                    for path in lexical:
                        self._current_dirs.setdefault(path, set()).add(item.name)
                        self._current_files.setdefault(path / 'SKILL.md', set()).add(item.name)

    @classmethod
    def build(cls, manager, previous: dict | None = None) -> SkillContext:
        if previous is None:
            state = manager.state_root / 'managed/surfaces.json'
            previous = json.loads(state.read_text()) if state.is_file() else {}
        history = previous.get('skill_history', {})
        sources = {name: [Path(source)] for name, source in previous.get('managed_skills', {}).items()}
        old_paths: dict[str, list[Path]] = {
            name: [Path(raw) for raw in paths.values()]
            for name, paths in previous.get('skill_discovery', {}).items() if name in sources
        }
        for name, record in history.items():
            sources.setdefault(name, []).extend(Path(raw) for raw in record.get('sources', []))
            old_paths.setdefault(name, []).extend(Path(raw) for raw in record.get('discovery', []))
        roots = set(manager.targets.values())
        for raw, spec in previous.get('paths', {}).items():
            dest = Path(raw)
            if spec.get('kind') != 'symlink':
                continue
            target = Path(spec['target'])
            # Migration from the pre-managed_skills ledger is limited to known
            # discovery roots or canonical skill directories in this repo.
            known = dest.parent in roots or target.parent == manager.repo / 'skills'
            if known:
                sources.setdefault(dest.name, []).append(target)
            if dest.name in sources and any(
                path_variants(target, manager.home) & path_variants(source, manager.home)
                for source in sources[dest.name]
            ):
                old_paths.setdefault(dest.name, []).append(dest)
        identities = []
        for name in sorted(manager.skills.keys() | sources.keys()):
            skill = manager.skills.get(name)
            identities.append(SkillIdentity(
                name=name,
                current_source=skill.source if skill else None,
                previous_sources=tuple(dict.fromkeys(sources.get(name, []))),
                enabled=skill.enabled if skill else None,
                discovery=tuple((target, root / name) for target, root in manager.targets.items()),
                previous_discovery=tuple(old_paths.get(name, [])),
            ))
        context = cls(identities, manager.targets, manager.home)
        context.state_root = manager.state_root
        context.pending_retired_names = context.retired_names & (set(previous.get('managed_skills', {})) | (sources.keys() - history.keys()))
        return context

    @property
    def current(self) -> tuple[SkillIdentity, ...]:
        return tuple(item for item in self.identities.values() if not item.retired)

    @property
    def retired_names(self) -> frozenset[str]:
        return frozenset(item.name for item in self.identities.values() if item.retired)

    def name_owner(self, raw: str, *, casefold: bool = False) -> str | None:
        if not casefold:
            return raw if raw in self.identities else None
        names = [name for name in self.identities if name.casefold() == raw.casefold()]
        if len(names) > 1:
            raise ValueError(f'ambiguous skill name: {raw}')
        return names[0] if names else None

    def path_owner(self, raw: str, *, directories: bool = False) -> str | None:
        text = str(raw)
        path = self.home / text[2:] if text.startswith('~/') else Path(text)
        lexical = Path(os.path.abspath(path))
        # The explicitly named current discovery entry wins over a stale
        # symlink target that has since become another skill's source.
        stable = (path.parent.parent.resolve() / path.parent.name / path.name
                  if path.name == 'SKILL.md' else path.parent.resolve() / path.name)
        lookups = ((self._current_files, self._current_dirs, (lexical,)),
                   (self._current_files, self._current_dirs, (stable,)),
                   (self._current_files, self._current_dirs, path_variants(path, self.home)),
                   (self._files, self._dirs, path_variants(path, self.home)))
        for files, dirs, variants in lookups:
            names = set().union(*(files.get(value, set()) | (dirs.get(value, set()) if directories else set())
                                  for value in variants))
            if len(names) == 1:
                return next(iter(names))
            if names:
                raise ValueError(f'ambiguous managed skill path: {raw}: {sorted(names)}')
        return None

    def ledger(self) -> dict[str, str]:
        return {item.name: str(item.current_source) for item in self.current}

    def discovery_ledger(self) -> dict[str, dict[str, str]]:
        """Discovery identity survives OFF even when no physical link exists."""
        return {item.name: {target: str(path) for target, path in item.discovery}
                for item in self.current}

    def history_ledger(self) -> dict:
        """Retired identities remain owned for projects first visited later."""
        return {item.name: {
            'sources': list(dict.fromkeys(str(p) for p in (
                *item.previous_sources, *(() if item.retired else (item.current_source,))))),
            'discovery': list(dict.fromkeys(str(p) for p in (
                *item.previous_discovery, *(p for _, p in item.discovery)))),
        } for item in self.identities.values()}
