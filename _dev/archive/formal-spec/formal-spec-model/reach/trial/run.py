"""Trial of the new review: one fresh turn with item 1's checklist and item 7's text.

run.py LABEL SPEC_TEXT_FILE SPEC_PATH   -> out/LABEL/{first-prompt.txt,first-answer.json,...}, out/LABEL.json
"""
import json, re, sys, tempfile, time
from pathlib import Path

H = Path("~/harness/agent-harness")
W = Path("~/harness/investigate-formal-spec")
T = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path[:0] = [str(H / "harness/barecheck/scripts"), str(H / "harness/workers/scripts"), str(H / "scripts")]
import bare, investigate  # noqa: E402

label, text_file, spec_path = sys.argv[1:4]
spec = Path(text_file).read_text()
own = (W / "docs/specs/formal-spec.md").read_text()
item = re.search(r"1\. \*\*The checklist\.\*\*.*?(?=\n2\. \*\*)", own, re.S)[0]
item = "\n".join(l[3:] if l.startswith("   ") else l for l in item.splitlines())
opening = " ".join(l[2:] for l in re.search(r"(?:^> .*\n?)+", item, re.M)[0].splitlines())
chars = re.search(r"Characteristics, judged.*?\n\n(.*?)\n\nContent items", item, re.S)[1]
content = re.search(r"Content items, which.*?\n\n(.*)", item, re.S)[1]
LABELS = re.findall(r"^- \*\*(.+?)\*\*", chars + "\n" + content, re.M)
assert len(LABELS) == 23, LABELS

REVIEW = """Review the current Spec supplied at the end of this prompt. Use it as your
sole repository material and the source of settled design and scope decisions.
Treat each exclusion under `## Non-goals` as settled. If a Scope item requires
an excluded behaviour, report the contradiction in the Scope item. Treat
`## Follow-ups` as later work.

Judge the Spec against the checklist below. Report only what the checklist's
opening paragraph counts as a finding, and give each finding the label of the
checklist item it falls under.

Take the state transition tables, and the listed properties of a model, as
settled within the bounds the configurations set. Do not report that a bound is
too small. Report a row or property that disagrees with the Spec's text, a model
assumption that contradicts it, and a state, event or actor the text describes
that a table or the model leaves out.

Search the web only to verify the Spec's statements of outside tools and
services against their current official documentation.

Give each finding one or more passages: for a contradiction, every place that
takes part in it, and for a missing case, every place that should cover it. A
passage is the supplied path of the Spec, the one-based line number it starts on
counted from the start of the Spec, and its literal text, which may span lines.
Return an empty findings list when you find none.
"""
passage = bare.file_source("the Spec's supplied path")
bare.INVESTIGATION_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["findings"], "properties": {
        "findings": {"type": "array", "items": {
            "type": "object", "additionalProperties": False, "required": ["label", "finding", "passages"],
            "properties": {"label": {"type": "string", "enum": LABELS},
                           "finding": {"type": "string", "description": "the finding, with its concrete case"},
                           "passages": {"type": "array", "minItems": 1, "items": passage}}}}}}
bare.findings_of = lambda answer, kinds: answer["findings"]
prompt = (REVIEW + "\n# The checklist\n\n" + opening + "\n\n## Characteristics\n\n" + chars
          + "\n\n## Content items\n\n" + content.strip() + "\n\n# The Spec writing rules\n\n" + investigate.SPEC_RULES
          + f"\n\n# The current Spec at {spec_path}\n\n" + spec)
out = T / "out" / label
out.mkdir(parents=True, exist_ok=True)
(out / "spec.md").write_text(spec)
choice = {"provider": "claude", "model": "claude-opus-5-5", "effort": "high"}
start = time.time()
with tempfile.TemporaryDirectory() as work:
    findings = bare.run_check(work, prompt, 1800, choice=choice, record_dir=out, investigation=True)
secs = round(time.time() - start)
lines = spec.splitlines()
squash = lambda t: " ".join(t.split())
for f in findings:
    for p in f["passages"]:
        p["literal"] = squash(p["text"]) in squash(spec)
(T / "out" / f"{label}.json").write_text(json.dumps({"seconds": secs, "findings": findings}, ensure_ascii=False, indent=1))
print(label, secs, "s", len(findings), "findings", sum(len(f["passages"]) for f in findings), "passages,",
      sum(not p["literal"] for f in findings for p in f["passages"]), "not literal")
