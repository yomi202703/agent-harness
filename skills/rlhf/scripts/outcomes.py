
OUTCOMES = {
    0: ("completed", ""),
    1: ("application or local proof could not be read", "report the diagnostic to the owner"),
    2: ("usage error", "correct the command as the diagnostic says"),
    3: ("not signed in", "ask the owner to sign in to the managed instance named above"),
    5: ("send or reply outcome unknown before proof; a reply's id stays issued",
        "inspect the attempt and conversation before deciding whether to submit again"),
    6: ("every window busy, another reply to the conversation running, or the instance awaiting "
        "its restart after an uncertain send; nothing sent",
        "wait for the active operation or that restart to finish"),
    7: ("requested reasoning effort not established; nothing sent",
        "report the effort failure; do not send until the requested effort can be verified"),
    8: ("pre-click refusal; composer state is recorded", "report the pre-click refusal"),
    9: ("stored prompt or conversation snapshot contradicted; any printed id remains issued",
        "inspect the attempt and conversation; any new submission is a separate operation"),
    10: ("conversation id not issued by this tool", "use only an id this tool issued"),
    11: ("issued response not proven settled", "fetch the issued id later; never resend"),
    12: ("fetch blocked by a rate limit (HTTP 429, or 503 with Retry-After); no conversation snapshot returned",
         "wait for the rate-limit interval, then fetch the same issued id; never resend"),
}
EXIT_MEANING = {code: meaning for code, (meaning, _) in OUTCOMES.items() if code}
REASONS = {
    "prompt_source": "give one UTF-8 prompt with --prompt-file PATH|- or one prompt argument",
    "reply_selector": "drop --port, --window and --all; the issued id alone selects a reply",
    "reply_word": "use reply ID --prompt-file PATH|-; a new prompt equal to 'reply' goes by file",
    "prompt_size": "send less material in one prompt; no instance was touched",
    "prompt_form": "give the prompt the headings --help lists, in order, each with text; no instance was touched",
    "file": "give --file a readable, non-empty regular file; no instance was touched",
    "proof_unread": "report the unreadable proof file to the owner; fetch only after it is repaired",
    "mode": "report the managed instance's mode failure for repair",
    "work": ("tell the owner the managed window shows ChatGPT Work, with the account access the "
             "ERROR line names; do not send again while it shows that"),
    "render": "inspect the reported rendering differences against reference/ui-contract.md",
    "show": "retry show after the viewer is free",
    "off_switch": "do not use ChatGPT; the owner removes that file to resume",
    "owner_only": "ask the owner to perform this specific action through the direct CLI",
    "not_started": "nothing was sent: the deadline passed before ask.py started; launch it again",
    "composer_read": "earlier composer text was unreadable and left untouched; inspect the managed composer before retrying",
    "composer_save": "earlier composer text could not be saved and was left untouched; repair private attempt storage before retrying",
    "composer_size": "earlier composer text is too large to replace with this prompt and was left untouched; inspect the managed composer before retrying",
    "gemini_trust": ("ask the owner to grant the Accessibility permission, in System Settings, Privacy & "
                     "Security, to the process the error names; nothing was typed"),
    "gemini_signin": "ask the owner to unlock the Mac and sign in to Gemini.app with its chat window showing; nothing was typed",
    "gemini_window": "start Gemini.app, signed in, with its chat window showing; nothing was typed",
    "gemini_chat": "report the window state the error names; nothing was typed",
    "gemini_mode": "report that Gemini would not show Chat as its input mode; nothing was typed",
    "gemini_model": "report that Gemini's model selector would not show 4 Neon at its highest level; nothing was typed",
    "gemini_row": "the conversation is not among Gemini.app's loaded sidebar rows, so it is not read",
    "gemini_unreadable": "report the window shape the error names to the owner; never resend",
    "gemini_option": "give a Gemini operation only --timeout, --file and --prompt-file",
    "composer_changed": "composer text changed before it could be replaced and was left untouched; inspect the managed composer before retrying",
}


def format_outcome(code, *, phase=None, click="no", issued_id=None,
                   known_conversation_id=None,
                   composer="clean", reason=None, port=None, path=None,
                   saved_composer_path=None,
                   retry_after=None,
                   **_):
    action = OUTCOMES.get(code, OUTCOMES[1])[1]
    if code == 9:
        action = OUTCOMES[9][1]
        if issued_id:
            action = f"conversation {issued_id} remains issued; {action}"
        elif known_conversation_id:
            action = f"known conversation {known_conversation_id}; this attempt established no new id; {action}"
        else:
            action = f"no id was issued; {action}"
    elif code == 12:
        wait = 60 if retry_after is None else retry_after
        action = (f"wait {wait} seconds, then run `ask.py fetch {issued_id}`; "
                  "never resend the prompt" if issued_id else
                  "report the missing issued id to the owner; never resend")
    elif code == 11:
        action = (f"run `ask.py fetch {issued_id}` again later; never resend the prompt"
                  if issued_id else "report the missing issued id to the owner; never resend")
        if phase == "fetch" and issued_id and retry_after is not None:
            action = (f"wait {retry_after} seconds, then run `ask.py fetch {issued_id}`; "
                      "never resend the prompt")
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
    if code == 3 and port:
        action += f" (`ask.py signin --port {port}`)"
    if path:
        action += f"; file {path}"
    if saved_composer_path:
        action += f"; earlier composer text saved at {saved_composer_path}"
    if code == 8 and composer == "clean" and reason != "proof_unread":
        action = "nothing was sent; " + action
    if composer != "clean":
        action += "; composer may hold text; inspect it before editing that composer"
    return action


def help_text():
    return "\n".join(f"{code}: {meaning}" for code, (meaning, _) in OUTCOMES.items())
