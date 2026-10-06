"""Replay detector fixtures without installs; stdout is the detector's exact bytes.

Run from the repository root with TOOL CASE (version, clean, findings, or nested).
Ruff findings use stdin so its JSON filename is stable across temporary trees.
"""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

TOOLS = {
    'vulture': Path.home() / '.local/bin/vulture',
    'deadcode': Path.home() / '.local/bin/deadcode',
    'ruff': Path.home() / '.local/bin/ruff',
    'knip': Path('/opt/homebrew/bin/knip'),
}


def capture(tool, case):
    with tempfile.TemporaryDirectory(prefix='deadcode-capture-') as directory:
        root = Path(directory).resolve()
        argv = [str(TOOLS[tool])]
        stdin = None
        if case == 'version':
            argv += ['--version']
        elif tool == 'knip':
            (root / 'knip.json').write_text('{"entry":["index.js"],"project":["**/*.{js,ts}"]}\n')
            (root / 'package.json').write_text(
                '{"name":"fixture","version":"1.0.0","type":"module","main":"index.js","scripts":{"start":"node index.js"}'
                + (',"dependencies":{"unused-dep":"1.0.0"}' if case == 'nested' else '') + '}\n')
            (root / 'index.js').write_text('' if case == 'clean' else
                "import { used } from './lib.js';\nimport { used as tsUsed } from './src/lib.ts';\nconsole.log(used, tsUsed);\n")
            if case != 'clean':
                (root / 'src').mkdir()
                for file in ('lib.js', 'src/lib.ts'):
                    (root / file).write_text('export const used = 1;\nexport const unused = 2;\n')
                (root / ('orphan.ts' if case == 'nested' else 'orphan.js')).write_text('export const orphan = 1;\n')
            argv += ['--directory', str(root), '--reporter', 'json', '--no-progress',
                     '--include', 'files,exports,types,nsExports,nsTypes,dependencies', '--no-config-hints']
        else:
            source = 'print(1)\n' if case == 'clean' else 'import os\nimport os as renamed\n\ndef foo():\n    pass\n'
            (root / 'referenced.py').write_text(source)
            if tool == 'vulture':
                argv += ['--min-confidence', '60', 'referenced.py']
            elif tool == 'deadcode':
                argv += ['--no-color', 'referenced.py']
            else:
                argv += ['check', '--isolated', '--no-cache', '--select', 'F401,F841', '--output-format', 'json', '-']
                stdin = source.encode()
        result = subprocess.run(argv, cwd=root, input=stdin, capture_output=True, timeout=180,
                                env={**os.environ, 'NO_COLOR': '1', 'PYTHONDONTWRITEBYTECODE': '1'})
        allowed = {0, 3} if tool == 'vulture' else {0, 1}
        if result.returncode not in allowed or result.stderr:
            raise RuntimeError(f'{argv}: {result.returncode}: {result.stderr!r}')
        return result.stdout


if __name__ == '__main__':
    sys.stdout.buffer.write(capture(*sys.argv[1:]))
