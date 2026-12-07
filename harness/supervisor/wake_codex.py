"""One queue operation on a recorded thread; no delivery judgement."""
from pathlib import Path
import importlib.util
import subprocess


def client():
    path = Path(__file__).resolve().parents[2] / 'harness/workers/scripts/codex_client.py'
    spec = importlib.util.spec_from_file_location('supervisor_codex_client', path)
    module = importlib.util.module_from_spec(spec)
    # dataclasses resolves its declaring module in sys.modules.
    import sys
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def wake(target):
    if not target.get('thread'):
        return dict(result='nothing_sent', reason='codex_thread_missing', accepted=False)
    try:
        argv = client().queue_argv_unchecked(target['thread'], target['text'])
        result = subprocess.run(argv, capture_output=True, text=True, timeout=20)
        return dict(result='submitted' if result.returncode == 0 else 'outcome_unknown',
                    accepted=result.returncode == 0, reason=None if result.returncode == 0 else 'queue failed')
    except FileNotFoundError:
        return dict(result='nothing_sent', reason='codex executable unavailable', accepted=False)
    except (OSError, subprocess.SubprocessError) as error:
        return dict(result='outcome_unknown', reason=str(error), accepted=False)
