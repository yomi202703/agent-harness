#!/usr/bin/env python3
"""Check publication stages when a session changes harness skill sources."""

import json
from pathlib import Path
import subprocess
import sys


def main():
    try:
        payload = json.load(sys.stdin)
        cwd = Path(payload.get('cwd') or Path.cwd())
        result = subprocess.run(['git', '-C', str(cwd), 'rev-parse', '--show-toplevel'],
                                capture_output=True, text=True)
        if result.returncode:
            return 0
        root = Path(result.stdout.strip())
        tracked_marker = subprocess.run(['git', '-C', str(root), 'cat-file', '-e', 'HEAD:scripts/skillctl.py'],
                                        capture_output=True).returncode == 0
        if not (root / 'scripts/skillctl.py').is_file() and not tracked_marker:
            return 0
        changed = subprocess.check_output(
            ['git', '-C', str(root), 'status', '--porcelain', '--untracked-files=all', '--', 'registry.toml', 'skills'], text=True
        )
        if not changed.strip():
            return 0
        # Installed links point at the main checkout, so a linked worktree gets
        # the portable source check only, as the commit gate does since 1079df71.
        dirs = subprocess.check_output(
            ['git', '-C', str(root), 'rev-parse', '--path-format=absolute', '--git-dir', '--git-common-dir'],
            text=True).split()
        linked = Path(dirs[0]).resolve() != Path(dirs[1]).resolve()
        result = subprocess.run([sys.executable, str(root / 'scripts/check_skill_lifecycle.py'),
                                 '--repo', str(root)] + ([] if linked else ['--live']),
                                cwd=cwd, capture_output=True, text=True)
        if result.returncode:
            reason = result.stdout + result.stderr
            print(json.dumps({'decision': 'block', 'reason': reason}))
            return 0
        return 0
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        print(f'ERROR skill lifecycle hook could not run: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
