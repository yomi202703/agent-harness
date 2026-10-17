"""Executable outcome definitions shared by the CLI, launcher and client."""

# Numeric meanings and recovery instructions have one owner here.
OUTCOMES = {
    0: ("completed", ""),
    1: ("application or local proof could not be read", "report the diagnostic to the owner"),
    2: ("usage error", "correct the command as the diagnostic says"),
    3: ("not signed in", "ask the owner to sign in to the managed instance named above"),
    5: ("send or reply outcome unknown before proof; a reply's id stays issued",
        "the prompt must not be resent before the owner has checked the attempt"),
    6: ("every window busy, or another reply to the conversation running; nothing sent", "wait for the active operation to finish"),
    7: ("requested reasoning effort not established; nothing sent",
        "report the effort failure; do not send until the requested effort can be verified"),
    8: ("pre-click refusal or saved proof not yet settled; composer state is recorded", "report the pre-click refusal"),
    9: ("stored prompt or history proof contradicted; any printed id remains issued",
        "report the contradiction to the owner; never resend"),
    10: ("conversation id not issued by this tool", "use only an id this tool issued"),
    11: ("issued response not proven settled", "fetch the issued id later; never resend"),
}
EXIT_MEANING = {code: meaning for code, (meaning, _) in OUTCOMES.items() if code}
REASONS = {
    "prompt_source": "give one UTF-8 prompt with --prompt-file PATH|- or one prompt argument",
    "reply_selector": "drop --port, --window and --all; the issued id alone selects a reply",
    "reply_word": "use reply ID --prompt-file PATH|-; a new prompt equal to 'reply' goes by file",
    "prompt_size": "send less material in one prompt; no instance was touched",
    "proof_unread": "report the unreadable proof file to the owner; fetch only after it is repaired",
    "history_needed": "fetch the issued conversation to save its settled history before replying",
    "mode": "report the managed instance's mode failure for repair",
    "render": "inspect the reported rendering differences against reference/ui-contract.md",
    "show": "the owner can retry the direct show command after the viewer is free",
    "owner_only": "ask the owner to perform this specific action through the direct CLI",
    "not_started": "nothing was sent: the deadline passed before ask.py started; launch it again",
    "attempt_hold": "ask the owner to inspect and resolve the recorded attempt; never resend automatically",
}


def format_outcome(code, *, phase=None, click="no", issued_id=None,
                   known_conversation_id=None, proof=None, owner_action_required=False,
                   composer="clean", reason=None, port=None, path=None,
                   outcome=None, owner_resolution=None, **_):
    """One actionable recovery line, based on proof and actual issuance state."""
    if outcome == "owner_resolved" and isinstance(owner_resolution, dict):
        used_by = owner_resolution.get("used_by")
        if used_by:
            return (f"owner resolution was consumed by attempt {used_by}; inspect it with "
                    f"`ask.py attempt {used_by}`; do not repeat the resolved submission")
        return ("the owner resolved this attempt and permitted one specific next operation; "
                "continue only that recorded operation with its exact prompt and target")
    action = OUTCOMES.get(code, OUTCOMES[1])[1]
    if code == 9:
        action = OUTCOMES[9][1]
        if issued_id:
            action = f"conversation {issued_id} remains issued; {action}"
        elif known_conversation_id:
            action = f"known conversation {known_conversation_id}; this attempt established no new id; {action}"
        else:
            action = f"no id was issued; {action}"
    elif code == 11:
        action = (f"run `ask.py fetch {issued_id}` again later; never resend the prompt"
                  if issued_id else "report the missing issued id to the owner; never resend")
    elif code == 5 and reason == "not_started":
        action = REASONS[reason]
    elif code == 5 and reason == "read_pending":
        action = f"read conversation {issued_id} again once its reply settles; never resend"
    elif code == 5:
        action = OUTCOMES[5][1]
        if issued_id:
            action = f"conversation {issued_id} remains issued; {action}"
        elif known_conversation_id:
            action += f"; known conversation {known_conversation_id} has no established issuance state"
    elif reason in REASONS:
        action = REASONS[reason]
        if reason == "history_needed" and issued_id:
            action = f"run `ask.py fetch {issued_id}` before replying"
    if code == 3 and port:
        action += f" (`ask.py signin --port {port}`)"
    if path:
        action += f"; file {path}"
    if code == 8 and composer == "clean" and reason not in ("history_needed", "proof_unread"):
        action = "nothing was sent; " + action
    if composer != "clean":
        action += "; composer may hold text: owner inspection required; that instance is held"
    elif owner_action_required and code not in (5, 9):
        action += "; owner resolution required before another submission"
    return action


def help_text():
    return "\n".join(f"{code}: {meaning}" for code, (meaning, _) in OUTCOMES.items())
