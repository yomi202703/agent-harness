# chatgpt-images

## Scope

The `chatgpt-app` skill (`skills/chatgpt-app/`) asks the signed-in ChatGPT
desktop app and reads its answers. After this work it reads conversations that
hold files, sends files of every type the app accepts, saves the files of a
conversation it reads, accepts prompts in one fixed form only, uses the
reasoning effort `high` unless told otherwise, and no longer trips over text an
earlier send left in the app's input box (the composer).

"The app" is ChatGPT.app. A "read" is `fetch ID` or `read --all ID`. A "send" is
a new conversation or a `reply ID`, unless the text names one of them. Agents
run both through `scripts/agent.py`: a read in the foreground, within 300 s, and
a send in the background, where it starts `scripts/ask.py`, the direct command
line. A "managed instance" is a copy of the app the skill
starts on ports 9336 to 9339, each with its own home directory.

### The owner's words

- 2026-11-29, seeing both reads stop on `prompt ... is not plain text`:
  「あら？chatgpt appにバグある？」, 「ideaかな。あと画像も送受信できるようにしたいね.」
- 2026-12-04, on which file types to send: 「あー。全部対応できるのかな？png,jpeg,pdf,xlsx,pptxなどなどなど.　wavとかmp4とかは多分使わないだろうが,あえて何かのファイルを削る必要はない気もするが無理だったら撤退という感じでいいだろう.」
  (items 5 to 9)
- 2026-12-04, choosing that every read saves all files (b): 「全部かな。b」,
  and that files ChatGPT made are received too: 「する」 (items 3 and 4)
- 2026-12-04, on repairing the two faults with leftover text: 「直す。」
  (items 13 and 14)
- 2026-12-04: 「今chatgptのplus planを使っていてxhighが使えない状態です。highですね。ここのeffortの部分を柔軟に変更できるようにしたい.」,
  and on the default: 「いやhighだな。　もし最上位プランだと pro effortというのがあるが、それだと１時間くらい回ってしまう。」
  (items 11 and 12)
- 2026-12-04: 「正直ownerwordsを送る必要はない気がする変にプロンプトを長くする原因になってしまう。」
  and 「過去にchatgptに送った文章を分析し,どういう送信フォーマット（見出し的な)が良いかを考えて。」
  (items 10 and 15)
- 2026-12-04, shown the seven parts of item 10, the first then without a
  heading, and what becomes of the three earlier decisions that the first unit
  of item 16 supersedes:
  「OK.見出しはこの7このみで、追加も削除もスクリプトで禁止してください。」 (items 10 and 16)

### What is there today

Measured on 2026-12-04 with app version 26.1123.101703.

- M1: `_path_turns` in `scripts/ask.py` refuses a whole conversation when one
  prompt is not `content_type` `text`. Conversations
  6b0b0a07-9e4c-83ee-ac7a-426cad0ef696 and
  6ae7fa50-eb44-83ee-b0c4-0373b9628026 stop on it.
- M2: a prompt sent with images is stored as `multimodal_text`, whose parts are
  one `image_asset_pointer` object per image and the text as a string. A prompt
  sent with other files only stays `text`. Both list every file in
  `metadata.attachments` with id, name, type and size, and the stored text
  equals the typed text.
- M3: files ChatGPT makes stand in three places: a tool message's
  `image_asset_pointer` part whose `metadata.generation` is not null (a
  generated image); `image_url` and `audio_url` of the entries of a Python
  tool message's `metadata.aggregate_result.messages`; and Markdown links to
  `sandbox:` paths in the answer.
- M4: a turn that only generates an image stores no visible final answer. Its
  last message was the image, a hidden finished final message, or a hidden
  final message left `in_progress`, while the stream status was COMPLETE. A
  send of one waited 375.7 s for text, though the image was there about 25 s
  after the prompt.
- M5: for xlsx, csv, svg and tiff files, and to make an xlsx file, ChatGPT calls
  `local.handoff` and answers under another `turn_exchange_id` than the
  prompt's, which the skill refuses. With ten files it first stored a visible
  final message with the status `finished_partial_completion`, then called
  `local.handoff` for the two files left.
- M6: the app's own request service returns a download address for a file id
  (`/files/download/{file_id}`) and for a `sandbox:` path
  (`/conversation/{conversation_id}/interpreter/download`, with the message id
  and the path). Only the app's native HTTP service can read that address:
  uploaded and generated images, an image Python displayed and the xlsx and txt
  files ChatGPT made arrived whole, in one to two seconds each. For the images
  whose size was compared, the service stated the size that arrived; for a
  `sandbox:` path it stated none. A path that is not there answers
  `file_not_found`.
- M7: DevTools `DOM.setFileInputFiles` puts files, by path, on an `input`
  element that is in no document. One in-page step then moved them to the
  composer form's file input without `accept` and dispatched `change`, and the
  app attached them. The composer lists each attached file with one remove
  button under `[data-composer-attachments]`, at once, and shows
  `[role="progressbar"]` while it uploads.
- M8: sent this way or with `DataTransfer`, png, jpeg, gif, heic, svg, tiff,
  pdf, docx, pptx, xlsx, csv, html, json, md, py, txt, zip and mp4 files were
  read by ChatGPT. A wav file was attached and sent, and ChatGPT answered that
  it was unreadable. A file of an unknown type, one without an extension, and
  two files of one name were attached. An empty file was not, and the app showed
  「ファイルは空です」.
- M9: the app re-encodes a large image (a 4000×3000 PNG became a 2048×1536 WebP)
  and renames files whose name it holds already, so stored names and bytes do not
  prove which file was sent.
- M10: an upload took 2 to 3 s, and over 60 s while the shared request limit held
  the app's requests back. The record a send leaves in the page to prove that
  the page did not change expires after 60 s.
- M11: the app keeps unsent text in `.codex-global-state.sqlite` in the
  instance's home, table `settings`, scope `atom`, key
  `chatgpt-conversation-prompt-drafts-v2`. `prepare_home` empties only the older
  `.codex-global-state.json`, so the text returns after a restart. With that row
  deleted while the instance was stopped, it started with an empty composer and
  still signed in.
- M12: selecting the held text and pasting in the same JavaScript task appends
  the prompt to it. With a wait between the two inside the same evaluation, even
  `setTimeout` of 0 ms, the prompt replaced it.
- M13: the effort slider has three stops on the owner's plan (`none`, `medium`,
  `high`), so the default `max` sends nothing and exits 7. The model picker's
  button is disabled while the app loads (7.1 s in one run), and setting the
  effort in that time exits 7 too.
- M14: text of 12,000, 40,000 and 125,000 characters, pasted into the composer in
  the pieces of 4,000 the skill uses (`PASTE_CHUNK`), stayed text and became no
  attached file.
- M15: for a generated image the service stated a name with a folder before it
  and the ending `.png`, for an image and a sound Python displayed a name
  without an ending, and for none of them a type.
- M16: of 83 prompts sent between 2026-10-18 and 2026-12-01, 59 open with an
  account of what the owner asked. The answers read followed the numbers of
  numbered questions.

### Reading conversations with files

1. A read returns a conversation whatever files its prompts and answers hold. A
   prompt's text is its string parts, joined. The refusal of prompts that hold
   images (M1) is removed for reads and sends alike.
2. A turn is a prompt and what follows it up to the next prompt on the selected
   branch. Its visible final messages are those `_final_answer` accepts today,
   with the status `finished_successfully` or `finished_partial_completion`. Its
   answer is their text, in order, joined by an empty line, and empty when it has
   none; the refusal of a turn with two final answers is removed. `assistant_id`
   and `update_time` are those of the last of them, or of the last generated
   image's message when there is none, or null when there is neither. An answer
   may carry another `turn_exchange_id` than its prompt (M5); an id that occurs in
   two turns is refused, as today.
   A turn a later prompt follows is over, whatever the status of its messages.
   The last turn is settled when the stream is complete and either its last
   visible final message is `finished_successfully` with no `local.handoff` call
   after it, or it has no visible final message and holds a generated image with
   no `local.handoff` call after it. The status of its other messages does not
   matter. Otherwise the read waits and ends as it does today for an unsettled
   reply. The consistency checks of the conversation as a whole do not change.
3. Each turn `fetch` prints also has `user_files` and `assistant_files`, lists
   in the order of the conversation, empty when there is none. `user_files` are
   the prompt's files (M2), `assistant_files` those of the three places of M3.
   A file with a file id is the same file wherever that id stands. A `sandbox:`
   link is the same file only with the same path in the same answer message, so a
   file ChatGPT rewrites in a later answer is another file. One list names a file
   once. A file that stands in several lists, of one turn or of different turns,
   is named in each of them, with the same `path`.
   An entry has `name`, `mime_type` and `size`, and `path`, the absolute path of
   the saved file, or `error`, why it is not saved. `name` is the name it is
   saved under (item 4), `size` the bytes saved. For a file that is not saved,
   both are what the service states or, when it states none, the conversation, or
   else null. `mime_type` is, for a saved file too, what the conversation states,
   or null; the service is not asked for it. `read --all` prints the same names
   with path or error under the turn's text.
4. A read saves every file of item 3, through the app's own services (M6) and
   the shared request limit. They are kept under
   `~/.local/state/chatgpt-app/issued.jsonl.files/`, in one directory per
   conversation and in it one per file of item 3, so that equal names do not meet.
   The name is the last part of the name the service or, when it states none, the
   conversation gives, without characters a file name cannot hold and without
   dots at its start, or else the file id. A name without an ending (M15) gets the one for PNG, JPEG, GIF, WebP
   or WAV when the first bytes show that type. Directories are open to the
   owner's account only (0700), files too (0600). The skill never deletes or opens
   a saved file. A file's size is not bounded by the size of a DevTools message.
   A file that cannot be saved, or not before the read's time is over, does not fail the
   read: the entry has `error`, stderr names it, and the exit is 0. The table
   under `### A file being received` gives when a file is downloaded, and the one
   under `### The lock on a conversation's files` which read may do it.

### Sending files

5. `--file PATH`, given once per file, attaches files to a `send` or `reply` of
   `agent.py` and of `ask.py`, in the order given. `send_command` and
   `reply_command` in `scripts/client.py` take the paths as `files`. There is no
   list of allowed types: what the app attaches is sent. A file that is missing,
   not a regular file, unreadable or empty exits 2 before an instance is touched.
6. `agent.py` copies each file, under its name and in a directory of its own, into
   the private directory of the invocation before it returns, as it does the
   prompt, and the background send uses the copies. The attempt record holds each
   file's name, size and SHA-256.
7. Files are attached as in M7, after the prompt's text is in the composer. The
   in-page step that moves them first proves the page, as each step that writes to
   the composer does (d-ah-20261011-112436). The table under
   `### A send's files in the composer` gives the steps of every send, with files
   or without. A refusal there exits 8, says what the app showed, and removes the
   prompt and the files the send put in; when that cannot be proven the composer
   counts as uncertain, as it does today for text.
8. The step that binds a new conversation to the click accepts the outgoing user
   message with images as well as the text-only one. After the click, the stored
   prompt must hold exactly the typed text and as many files as were given;
   another text or number is the contradiction that exits 9 today.
9. A send waits for the answer by item 2's rule: a turn without answer text ends
   it with exit 0 once it is settled, and an answer after `local.handoff` is
   waited for.

### A send's files in the composer

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T1 | text in | the send goes on | the composer lists files and none were removed in this send | text in | remove them in one proven in-page step: an earlier send left them |
| T2 | text in | the send goes on | the composer still lists a file | refused | item 7's refusal |
| T3 | text in | the send goes on | files were given | attaching | move the files to the composer |
| T4 | text in | the send goes on | otherwise | ready | — |
| T5 | text in | * | — | refused | item 7's refusal |
| T6 | attaching | the composer is looked at | as many files as given, no upload in progress | ready | arm the page's record again (M10) |
| T7 | attaching | the composer is looked at | more files than given, or fewer once 10 s have passed since T3 | refused | item 7's refusal |
| T8 | attaching | the composer is looked at | otherwise | attaching | look again |
| T9 | attaching | * | — | refused | item 7's refusal |
| T10 | ready | the click step runs | page proven, text exactly the prompt, as many files as given, no upload in progress, send button enabled | clicked | click in the same step |
| T11 | ready | the click step runs | all of T10 but the button, in one of the first nine runs | ready | run again after 0.5 s, as today (`SEND_TRIES`, `SEND_EVERY_S`) |
| T12 | ready | the click step runs | otherwise | refused | item 7's refusal |
| T13 | ready | the click step's answer is lost | — | unknown | never a second click; item 8's proof is tried until the deadline |
| T14 | ready | * | — | refused | item 7's refusal |
| T15 | unknown | item 8's proof finds this send's prompt stored | — | clicked | as after T10 |
| T16 | unknown | * | — | unknown | as today: exit 9 when item 8 finds a contradiction, otherwise exit 5 at the deadline |
| T17 | clicked | * | — | clicked | item 8; never a second click |
| T18 | refused | * | — | refused | nothing is sent |

The send's deadline, and the loss or change of the page, found when the record is
armed again among them, are events of `*`. While a click step runs, a loss of the
page or the deadline is its lost answer (T13).

### A file being received

The file's own directory also holds a record of the name the file is saved under.
The state is read from the disk: saved when the file that record names is there,
whatever else the directory holds, such as what macOS or an Office program puts
beside a document. The names of the record and of a partial copy begin with a
dot, which no saved name does.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T19 | absent | the read that holds the lock reaches the file | the download succeeds and, when the service states a size, has that size | saved | write a partial copy in the same directory, then the record, then rename the copy to the recorded name |
| T20 | absent | the read that holds the lock reaches the file | otherwise | absent | delete the partial copy; `error` in the entry; the next read tries again |
| T21 | absent | * | — | absent | — |
| T22 | saved | a read reaches the file | — | saved | no download; the entry gives the recorded name and its path |
| T23 | saved | the file is removed or renamed | — | absent | — |
| T24 | saved | * | — | saved | — |

### The lock on a conversation's files

Each conversation has one lock. A read whose files are all saved does not ask for
it.

| row | current state | event | condition | next state | action |
| --- | --- | --- | --- | --- | --- |
| T25 | free | a read with an absent file asks for the lock, or waits for it | — | held | that read deletes the partial copies a killed read left, looks at each file's state again and goes on with T19 to T22 |
| T26 | free | * | — | free | — |
| T27 | held | the holding read has gone through its files, its time is over, or its process ends in any way | — | free | — |
| T28 | held | another read with an absent file asks for the lock | — | held | that read waits |
| T29 | held | the time of a waiting read is over | — | held | that read stops waiting; its files that are still absent get `error` |
| T30 | held | * | — | held | — |

### The form of a prompt

10. Every prompt, of a new conversation and of a reply, with files or without,
    has exactly these seven headings, each once and in this order, as level-two
    Markdown headings: `## Request`, `## Background`, `## Current state`,
    `## Constraints`, `## Options`, `## Unknowns`, `## Questions`. `## Request`
    is the first line, each heading stands alone on its line and has text under
    it before the next, and there is no other top-level Markdown heading of any
    level, written with `#` or by underlining.
    Lines in a fenced code block are no headings. `ask.py` checks this after it
    has trimmed the prompt, and `agent.py` with the same code before it starts the
    background send. A prompt that breaks it exits 2, and the message names each
    heading that is missing, added, repeated, out of order or empty. No option
    turns the check off. `agent.py --help` and `ask.py --help` list the headings.

### Reasoning effort

11. `DEFAULT_EFFORT` is `high`, whatever the plan offers. `--effort` takes
    `none`, `medium`, `high`, `max` and `keep`, as today, for each send. A
    level the slider has no stop for sends nothing and exits 7, and the message
    lists the levels it offers, at most up to `max`, or says that the slider could
    not be read. Pro, the stop above `max`, is never chosen.
12. While the model picker is disabled, a send waits for it, until its deadline,
    before it sets the effort or reports that it cannot (M13).

### Text an earlier send left

13. `prepare_home` also deletes the row of M11 before it starts a stopped managed
    instance, and nothing else of that database. A database that is missing, or
    without that table or row, is left as it is. One that cannot be read or
    written is reported on stderr and the instance starts; what the composer then
    holds is handled by item 14. The emptying of `.codex-global-state.json` stays
    for homes that have only that file.
14. A send whose composer holds text replaces it with the prompt. The text is
    saved first, as today (d-ah-20261020-150922). The selection and the paste stay
    in one in-page evaluation with a wait between them (M12), and after the wait
    the page, the held text and the selection are proven again immediately before
    the paste. When that proof fails, the send ends as it does today when the
    proof before a paste fails: there is no second try, nothing is pasted or
    removed, the exit is 8, and the composer counts as uncertain.

### Documents and decisions

15. `SKILL.md` no longer tells the caller to quote the owner's words. It says
    what goes under each heading of item 10: what is to be decided, the kind of
    answer and its language; the facts needed for the answer; the method, events
    and results so far; what cannot change, the owner's decisions among it, in the
    caller's own words; the options and their weak points; what is not known; and
    numbered questions. It says that a part with nothing to say holds `None.`, that
    a reply tells only what is new, that prompts are in English, that the owner's
    words are quoted only when the wording itself is what is asked about, that
    material goes with `--file` and is not pasted, and that a read saves the files.
    `reference/ui-contract.md` is rewritten where it describes the text-only
    messages, the exchange and completion rules, the draft storage, the
    replacement of held text and the effort measurements that M2 to M15 replace.
    No other `.md` file outside `docs/specs/` and `_dev/` describes them.
    `scripts/script_ownership.json` gets the caller choices and the fingerprint of
    the new `SKILL.md`. The help texts and docstrings of `agent.py`, `ask.py` and
    `client.py` state the new options, output and default.
    `latest_reply` in `client.py` returns the last turn's answer, empty when that
    turn has no text, and no longer an earlier turn's.
16. Decision units, actor owner, record: what a prompt to ChatGPT holds (items 10
    and 15); that files of every type are sent and every read saves all files
    (items 3 to 5); and the default effort (item 11). `supersedes` relations run
    from the first to d-ah-20261016-114850 (its rules that the prompt is
    self-contained, in the caller's own words, and kept as a file are taken over,
    the first for a new conversation only, since a reply rests on the conversation
    it continues; the verbatim quoting is not), to d-ah-20261026-043212 (only Spec text is
    sent) and to d-ah-20261007-030940 (the review of a Spec against the owner's
    verbatim words, which was never built). A unit, actor session, records item 2 and
    partly supersedes d-ah-20261011-022923, whose source and consistency proof
    stay.

### How it is shown to work

The repository's common check does not reach the app. In the lane, the finished
commands are therefore run against the installed app, and the Execution notes
record each run: a read of the two conversations of M1, with their files saved; a
new conversation with an image and an xlsx file; a reply with a pdf file; a send
that only generates an image; a send that makes ChatGPT create a file, and its
read; and a send into a composer that holds text. The app limits how often an
account may open conversations (HTTP 429 on `/conversation/{conversation_id}`,
for over an hour on 2026-12-04), so the runs are few and spaced, and a run that
meets the limit is repeated after it. In use, an `agent.py invocation` of a send
with files that ends 0 and a read that names saved paths show that the aim is
reached.

### What changes for what exists

Conversations already issued are read by the new rules, and no record is
converted. Saved files take disk space until the owner removes them. Files sent
also stand in the account's ChatGPT library, as files sent by hand do. A caller
that sent a prompt without the seven headings is refused; no other program in
this repository sends one. Going back to the old code restores the old behaviour;
the saved files, the files in the library and the conversations stay.

### Alternatives considered

- Pasting files into the composer: the app attached only images that way, and a
  pdf prompt was sent without its pdf.
- Building files in the page from text sent over DevTools: the DevTools message
  limit would bound the file size.
- Proving the sent files by stored name or bytes: M9.
- Saving files only with an option, or only their names: the owner chose that
  every read saves all.
- The highest effort the plan offers as the default: the owner declined it, since
  Pro runs for about an hour.
- Separate forms for replies and reviews, and leaving out headings with nothing
  under them: the owner fixed the one set of seven.

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides landing and irreversible operations.
- A worker's edits to the adopted Spec are limited to its Execution notes.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- Every repository the work touches, whether it is done in, changes or
  reads it, the repository of the lane's own worktree included and a
  repository the work itself creates excluded, is taken to hold everything the
  latest `scripts/setup_repo.py` on agent-harness's main sets up in it,
  without this work's own change to it. What a repository has since
  written into a file that `setup_repo.py` only creates is part of the
  rest of its content. This is taken as given: an
  investigation does not confirm it, and a difference from it that an
  investigation or a bare check sees is not raised. A lane that cannot
  finish because of such a difference reports that as it reports any
  other reason it cannot finish. The work does not handle any way a
  repository differs from it, whatever the cause. This item does not
  bind what the work's own Scope sets out to change. What the hosting
  service holds or allows, and the rest of a repository's content, are
  not covered by this item.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing. What the Spec rests on is not an
  example: a real path, observed output, the owner's words, the id of a record.

## Non-goals

- `render-check`, and `read ID` without `--all`, which reads the visible viewer,
  stay about the last answer's text; they neither show nor save files.
- The skill does not judge whether ChatGPT could read a file it was sent.
- Files are not removed from the ChatGPT library, and no conversation is deleted.
- The choice of the model is not offered.
- What stands under the seven headings is not checked beyond its being there.

## Execution notes

Lane 022042-1, 2026-12-04, ChatGPT.app 26.1123.101703. Every run below used the
lane worktree's scripts, not the installed skill link.

### What was built

- Items 1, 2, 9: `scripts/ask.py`. Items 3, 4: new
  `scripts/conversation_files.py`. Items 5 to 8: `ask.py`, `agent.py`,
  `client.py`. Item 10: new `scripts/prompt_form.py`. Items 11 to 14: `ask.py`.
- Item 15: `SKILL.md`, `reference/ui-contract.md`, `reference/faq.md`,
  `scripts/script_ownership.json`, help texts and docstrings.
- Item 16: d-ah-20261204-175938 (prompt), d-ah-20261204-175940 (files),
  d-ah-20261204-175941 (effort) and d-ah-20261204-175942 (turns). The effort unit
  also partly supersedes d-ah-20260930-015443, which had set `max`.
- Outside the items: `cdp.py` reads 64 KiB at a time instead of 4 KiB, since a
  downloaded chunk arrives as one message of several megabytes.

### Runs against the app

| run | result |
| --- | --- |
| `agent.py fetch` 6b0b0a07-9e4c-83ee-ac7a-426cad0ef696 | exit 0 in 9.0 s; 18 turns, two of them with no answer text and a generated image; 8 files saved, mode 0600 in 0700 directories |
| `agent.py fetch` 6ae7fa50-eb44-83ee-b0c4-0373b9628026 | exit 0 in 6.4 s; 13 turns; 4 files saved |
| `agent.py send` with a PNG and an xlsx into a composer holding text (invocation b936d19782000bef9940d5cc24d6016f) | exit 8, nothing clicked: the selection proof after the wait failed (below) |
| the same after the fix, into a composer holding a multi-line draft with empty lines and one attached file (dfcf09c0b73bde63c18bae77fd2e4ebf) | exit 0 in 63.8 s; the 52 characters of draft were saved and replaced, the leftover file removed, both files attached; conversation 6b12822c-39f4-83ee-8b51-b3187decbc94 |
| `agent.py fetch` of it | the stored prompt equals the sent one; the answer named what each file holds; both files saved with the sent sizes; ChatGPT had answered after `local.handoff` under another `turn_exchange_id` |
| `agent.py reply` with a pdf (54a839ab9109d7d29fa1d39fd0ccc1d4), then fetch | exit 0; the answer gave the word written in the pdf; the pdf saved; the two earlier files were not downloaded again |
| `agent.py send` asking only for an image (2c3169beecdf7cf3d5d9f6f4db6f1e79), then fetch | exit 0 in 64.7 s; answer `""`, `assistant_id` set, the PNG saved; conversation 6b1284a0-d40c-83ee-a831-45cc86cc135b |
| `agent.py send` asking for an xlsx file (d866da7425f509ea2ee44d32e46ed369), then `read --all` | exit 0 in 109.4 s, answered after `local.handoff`; the `sandbox:` file saved and named with its path under the answer, with the requested rows; conversation 6b1285ee-b6f0-83ec-aed7-ca349a62ddca |
| `agent.py reply` with 9,437,184 random bytes under a Japanese name with spaces (e00365dd8e8f3066cbf0a45023280f4f), then fetch | exit 0; the saved file has the sent SHA-256, so a file larger than one 4 MiB chunk arrives whole. The Mac slept during this run; its send stages add up to about 175 s |
| a prompt without the headings; an empty file; a missing path; a directory | exit 2, no instance touched |
| `ask.py --effort max` | exit 7: the window is at `high`, the slider offers `none, medium, high`; nothing typed |
| an empty file let past the command line's check, with a PNG, click disabled | T7: the PNG alone was listed, the message carried the app's 「ファイルは空です」, exit 8, composer left with no text and no file |
| a reply with two files, click disabled | the click step saw 2 files; refused, exit 8, composer left with no text and no file |
| `delete_draft_row` on a copy of a managed home's database | 59 rows to 58, the draft row gone; a missing database is left; a file that is no database is reported |

The two runs with the click disabled replaced `click_send` in a disposable
wrapper around `ask.run()`.

### Found while running

- One task after a selection, the editor states it inside its paragraphs, not
  on the composer element, so the full-content proof as first written refused every
  replacement of held text (f-ah-20261204-180405). The proof now asks that only
  the editor's filler nodes lie outside either end of the range.
- `reference/faq.md` also described the completion rule and the draft storage,
  which item 15 took to be described nowhere else (f-ah-20261204-175752).
- Conversation 6b12399f-4e3c-83ee-8da0-91e9fc266367 ends its last turn with a
  `finished_partial_completion` message, a `local.handoff` call and a reasoning
  recap, and still did over ten hours later. Under item 2 that turn is not
  settled, so a read of it ends as unsettled until another prompt follows. This
  was judged from its graph; no `fetch` of it was run.

### Not exercised in the app

- A click step whose answer is lost (T11 to T16), a download that fails (T20) and
  two reads contending for one conversation's lock (T28, T29). The file states
  and the lock's wait were run in a disposable simulation without the app.
- A restart of an instance whose home holds unsent text; M11 measured it.

### Left in the account

The runs created three conversations and uploaded made-up test files to the
library, among them small probe files from reading the composer and the 9 MiB
random file. Their downloaded copies stay under
`~/.local/state/chatgpt-app/issued.jsonl.files/`, as do the files saved by the
two reads of M1.

The review of round 2 found that the form check took a code block opened on a
list item's own line, or a quote continued without its mark, for headings or for
a block that hides them, and refused valid prompts; `sandbox:` links after such a
code block were missed too. Both are fixed in `prompt_form.py`, shown by
reproducing tests without the app.

No permanent test was added: nothing here is an owner-approved guarantee with a
test.
