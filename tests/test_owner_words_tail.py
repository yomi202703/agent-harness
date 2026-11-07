"""Owner words are read from the end of the transcript, stopping once found."""
import importlib.util
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))


def load(relative, name):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def command(name, words):
    return {'type': 'user', 'origin': {'kind': 'human'}, 'message': {'role': 'user', 'content':
            f'<command-name>/{name}</command-name>\n<command-args>{words}</command-args>'}}


def write(path, records):
    path.write_text(''.join(json.dumps(r, ensure_ascii=False) + '\n' for r in records), encoding='utf-8')


def counting(module, monkeypatch):
    parsed = []
    loads = module.json.loads

    def count(text, *args, **kwargs):
        parsed.append(1)
        return loads(text, *args, **kwargs)
    monkeypatch.setattr(module.json, 'loads', count)
    return parsed


def test_the_latest_owner_words_are_found_without_reading_the_whole_transcript(tmp_path, monkeypatch):
    inv = load('scripts/investigate.py', 'investigate_tail_latest')
    other = {'type': 'assistant', 'message': {'role': 'assistant', 'content': 'x' * 100}}
    transcript = tmp_path / 't.jsonl'
    write(transcript, [command('investigate', 'old words'), *[other] * 1000,
                       command('investigate', 'new words'), other])
    parsed = counting(inv, monkeypatch)
    assert inv.check_owner_words(transcript, [])[-1] == 'new words'
    assert len(parsed) <= 3


def test_given_owner_words_stop_the_read_once_all_are_found_and_keep_their_order(tmp_path, monkeypatch):
    inv = load('scripts/investigate.py', 'investigate_tail_given')
    other = {'type': 'assistant', 'message': {'role': 'assistant', 'content': 'x'}}
    transcript = tmp_path / 't.jsonl'
    write(transcript, [*[other] * 1000, command('investigate', 'first'), other,
                       command('investigate', 'second'), other])
    parsed = counting(inv, monkeypatch)
    assert inv.check_owner_words(transcript, ['first', 'second']) == ['first', 'second']
    assert len(parsed) <= 5


def test_adoption_words_stop_at_the_latest_adopt_naming_the_investigation(tmp_path, monkeypatch):
    import investigate
    import todo_v3
    other = {'type': 'assistant', 'message': {'role': 'assistant', 'content': 'x'}}
    transcript = tmp_path / 't.jsonl'
    write(transcript, [*[other] * 1000, command('adopt', 'team-repo'), other,
                       command('adopt', 'other-spec'), other])
    parsed = counting(investigate, monkeypatch)
    assert todo_v3.adoption_words(transcript, 'team-repo') == '/adopt team-repo'
    assert len(parsed) <= 5
