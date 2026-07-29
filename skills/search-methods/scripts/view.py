"""Human-readable YAML view of the mechanism and contradiction ledgers.

Read-only. The JSONL files stay the truth; this is a rendering, so it can be
regenerated and thrown away without losing anything.
"""

import json


def _yaml_scalar(value):
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    return json.dumps(value, ensure_ascii=False)


def _block(record, fields, indent="  "):
    lines = []
    for field in fields:
        if field in record:
            lines.append(f"{indent}{field}: {_yaml_scalar(record[field])}")
    return "\n".join(lines)


def render(led):
    out = ["mechanisms:"]
    for mech in led.latest("mechanism"):
        out.append(f"- id: {mech['id']}")
        out.append(_block(mech, ("what", "prevents", "applies_to", "status",
                                 "sightings")))
    out.append("contradictions:")
    for con in led.latest("contradiction"):
        out.append(f"- id: {con['id']}")
        out.append(_block(con, ("between", "what_conflicts", "cause", "resolution",
                                "dug_at", "grounds")))
    return "\n".join(line for line in out if line) + "\n"
