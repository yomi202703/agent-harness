# ui-tune

## Aim

The chat page's sidebar shows the main sessions at all times, and the
investigations and lanes of the repositories the owner chooses (Scope
item 2) (owner, 2026-12-12: 「そもそもなのだが、main(とされているもの)を常時表示、それ以外(investigate,lane)はその対象repo単位で切り替えるようにしたい。」).
In its UI and UX the page is the same as t3code (`pingdotgg/t3code`,
MIT-licensed, read at 9a9c4114 of 2026-12-12) (owner, 2026-12-12: 「いや、ui/uxに関しては全てt3codeと同じにしてください。」).
The page keeps its own code and is rewritten to t3code's layout and
behaviour; t3code's web frontend is not taken in (owner, 2026-12-12:
「A」, to the choice between the two). t3code's name, logos, icons and
trade dress are not used (its `TRADEMARK.md`), and agent-harness is a public repository: the
page takes t3code's layout and behaviour, while its colours, surfaces
and finish are its own (owner, 2026-12-13, told copying t3code's colours nears its trade dress: 「OK.」). The look is plain and
quiet: flat dark surfaces and thin borders, without glow, gradient or
blur, colour kept for states and kinds (owner, 2026-12-13, of the
prototype's glowing box: 「もっと質素な感じにできない？」, then 「はい」 to
the same for the rest). A repository is named by its name
alone, without the two-letter mark t3code sets before a project's name
(owner, 2026-12-13: 「ahとかtdとかみたいなのいらないや」).
The page is agent-harness's (`harness/page/static/`, served by
`harness/page/server.py`, its view built by
`harness/supervisor/page_view.py`); kotodane (`app/main.js`) only opens it,
so the change is made in agent-harness (owner, 2026-12-13, told the lane
first opened for this work in kotodane could change nothing:
「あらぁ？でもkotodaneのuiをいじるはずなんだけどな」, then 「はい」 to
ending that lane and doing the work in agent-harness;
f-ah-20261213-231606).

## Scope

1. The main sessions are the sessions started in agent-harness's main
   checkout through the page; they show at all times, whichever
   repository is chosen. A session started through the page in another
   repository is not a main session (owner, 2026-12-12:
   「基本的に,agentharness以外で起動したものはmainにはなりません。何故ならagentharnessのmainを意味するのはagentharnessで起動したものですから.」).
   The main session running in herdr is listed under メイン too, its
   thread read only as item 9 says (owner, 2026-12-13, once item 9 let it show: 「載せる」). The
   Supervisor registers each session started in herdr with its runtime
   and session id but marks none of them main; it binds an
   investigate agent through its investigation's herdr ledger and a lane's
   worker through its work record, so the view must tell the main
   session from those.
   A session started in another repository is listed under that
   repository, with its investigations and lanes, when that repository is
   chosen, as t3code lists a project's threads when the sidebar is narrowed
   to that project (owner, 2026-12-12, of the questions then open:
   「ここら辺は全部t3codeを踏襲しましょう」).
2. The repositories whose investigations and lanes show are chosen as
   t3code narrows its sidebar to projects: a filter button at the top of
   the sidebar
   opens a menu of すべてのプロジェクト and each repository by its name as
   the page shows it today, each with a check, more than one may be
   checked, and the choice is kept across reloads (owner, 2026-12-12:
   「切り替えはトグルがいいかな」, then 「2 プルダウンで選ぶ」; then,
   asked whether t3code's way replaces that pull-down: 「はい」). The main
   sessions head the list under メイン, above the rest,
   whatever is checked; with no main session, that place holds
   メインを始める, which opens a new thread in agent-harness (owner,
   2026-12-13, of the prototype that showed no main at the top:
   「mainが一番上にくるようにしてほしい。」). The sidebar has no search
   button (owner, 2026-12-13: 「検索はいらないや」).
   Under メイン comes one section, スレッド, holding the investigations,
   the sessions started in other repositories, and the farm's lanes.
   Each lane is a row of its own, with or without an agent at work
   (owner, 2026-12-13, of lanes with no agent left out: 「farm laneが見えていないわ。farmとinvestigateを分けられたらなぁって感じたんだけど。」),
   and it sits indented directly under the investigation whose Spec it
   implements; a lane
   whose investigation is not listed follows the group's other rows
   (owner, 2026-12-13, of lanes in their own section: 「farmとinvestigateは近くにないと、どれがどれのとかがわからない」).
   The view gives each lane its investigation, as
   the lane record names it (`spec`). A lane's row is one line, its state told by
   the state's icon; its round and stage, the stage in words, are the row's tooltip and show when the lane is
   opened (owner, 2026-12-13, of a second line under each lane:
   「こういう後片付けとか実装中とかっていらなくない？右のsvgが物語っているように見えるけど」).
   So do the lines kept-wait added under each lane, one for each of the
   lane's items held by its investigate agent, saying what that item waits
   on (the view's `waits`): they are not under the row, but in its tooltip
   and shown when the lane is opened, as its stage is (owner, 2026-12-13,
   offered this beside the band of item 6 and showing them nowhere: 「a」).
   Nor is an agent's idle command, which stuck-cmd shows today on its
   agent's line (its command line, time idle, processes, and the stop
   time or the processes that could not be stopped): it is in the row's
   tooltip and, in the thread, in the line of background work at the end
   of the conversation (item 7) (owner, 2026-12-14, review 1: 「ok」).
   A lane and its worker are one row: a round closes its writer before
   starting its reviewer and a closed agent is not listed,
   so one worker at most is listed; opening the lane opens its worker's
   conversation, following the next worker when one starts, or with no
   worker its round and stage alone (owner, 2026-12-13, review 2: 「ok」), the header naming the lane, the role (実装担当 or
   レビュー担当) and the round (owner, 2026-12-13, of a worker named
   「r1 writer」: 「こいつ誰なんだろうなぁって。」, then, of the lane and
   its worker on two rows: 「まとめていいでしょう。」).
   The threads are grouped by repository, as t3code's
   project folders:
   each group has a header with the repository's name, a dot when a
   thread there wants the owner, the count, and a chevron that folds it,
   the folding kept across reloads, and a hover button that starts a new
   thread in that repository; a row inside holds one line, the kind's
   icon, the title and the state's icon (owner, 2026-12-13, of a repository named on every row: 「これスレッド、repo単位にまとめられない？」).
3. A session is started as t3code starts a thread (owner, 2026-12-12, of t3code's picker: 「はい」). 新規作成 at the top of the sidebar opens, in the main pane, the heading 「[repository ▾] で何を
   作りますか？」 over the box for what is sent first; the repository in
   the heading is picked from the repositories holding
   `.agent-harness.json`, and starts at the one the sidebar is narrowed
   to, else the one last used, else the first. The model button under
   the box opens t3code's picker: a rail of the vendors (Claude, Codex), a
   searchable list of the chosen vendor's models with a check on the one
   chosen and the older ones behind さらに表示, and a column 推論レベル
   of the efforts the chosen model offers, with no line describing
   anything (owner, 2026-12-12: 「説明文とかはいらない」). The models and
   efforts are those agent-harness last read
   from each vendor, so the picker needs no agent running. The picker
   starts at the model and effort last picked in it; until one is picked it starts at デフォルト,
   which passes no model and no effort, so the vendor's own default runs.
   Starting it starts a session in the chosen repository, a main session
   when that is agent-harness, with what was written as its first
   message, and opens its conversation. The ＋ メイン button of each
   repository goes (owner, 2026-12-12, asked where a main may start:
   「いや、claudeと同じにするか」).
4. The page's own text and controls hold no emoji and no pictographic
   character; an icon the page shows is an SVG (owner, 2026-12-12, of a folder emoji: 「絵文字全て禁止で」,
   then 「使うならsvgで」). The SVGs are Lucide's, the set t3code imports
   from `lucide-react`, kept in the page's code with Lucide's whole licence, its ISC notice and
   the MIT notice of its icons from Feather (owner, 2026-12-13, told t3code's icons are Lucide's: 「OK.」; then, of the check: 「ok」). What an agent writes is shown
   as it is written, emoji included (owner, 2026-12-12, of emoji in an agent's text: 「いいえ」).
5. The page is drawn at 1.3 times t3code's sizes (a 14px body, a 256px
   sidebar), everything in the same proportion, and is always dark, in
   its own dark colours (Aim), whatever the system's setting (owner,
   2026-12-12: 「あとちっちゃくね？」, then, of a dark prototype at 1.2
   times: 「はい」; 2026-12-13, trying sizes on the prototype:
   「サイズは1.3が結構ちょうどいいかも」). The text is in Inter, and Noto
   Sans JP where Inter has no glyph (SIL Open Font License), shipped as
   the page's own files with each font's copyright notice and OFL text (owner, 2026-12-13, of the check: 「ok」), as its policy loads
   no font from elsewhere; the page's CSP gains `font-src 'self'` for
   them, since its `default-src 'none'` refuses them today (owner,
   2026-12-14, review 1: 「ok」); there is no font or size setting (owner,
   2026-12-13, of the prototype's choosers set to these and 1.3:
   「これらはこれ固定で変更できる設定消していいよ」).
6. A lane's reason for stopping is not shown in the sidebar: the
   lane's line there shows the stopped state, and the reason shows, two
   lines of it with a button for the whole, in a band above the
   conversation of any agent of that lane, which the owner can close, as
   t3code shows a thread's error in a closable band above the
   conversation (owner, 2026-12-12, of the reason's red text under a
   lane: 「レーンのこの文章すごい邪魔だな。」, then
   「ここら辺は全部t3codeを踏襲しましょう」). A thread's state in the
   sidebar (作業中, 完了, 承認待ち, 上限, 停止) is shown by an SVG icon in
   the state's colour, with no word beside it; the word is the icon's
   tooltip and its accessible name (owner, 2026-12-13, of the prototype's
   state words: 「完了とか,文字で示すよりsvgで示してほしい」).
7. The page's controls sit where t3code (at 9a9c4114) has them, under
   t3code's Japanese names; the row of word buttons above the
   conversation goes, and the header's right holds only the button for
   the thread details panel (owner, 2026-12-12, shown each control beside t3code's: 「はい」). With no thread selected the header
   holds no title, no word standing in for one (owner, 2026-12-13, of
   「スレッドを選んでください」 there: 「いらないね」), and the selected
   row is marked by its background alone, with no bar at its left edge
   (owner, 2026-12-13: 「この左の縦線いらない」). The controls:
   - Interrupting: while a turn runs, the send button becomes a round
     stop button (中断),
     and Escape stops too, as t3code binds it: with the focus in the empty
     box or outside any field, not when it closes a menu or the find bar;
     a key with `isComposing` or `keyCode` 229 is the input method's,
     never Escape's nor Enter's (owner, 2026-12-13, of two reviews: 「ok」).
   - Sending during a turn: the message is queued; queued messages show
     above the box, each with 今すぐ送信, which sends it into the turn; ⌘Enter sends one into
     the turn at once. The checkbox 今すぐ割り込む goes (owner, 2026-12-14, review 1: 「ok」).
   - Model and effort: a line under the box, as the Claude app's, holds
     the thread's working folder on the left and its model and effort on
     the right, which opens the picker (Scope item 3); a herdr thread
     shows its folder alone; the header's モデル and Effort go
     (owner, 2026-12-13, picking the Claude app's placing:
     「あとモデルとかどのフォルダとかeffortとか」, 「つまりstatuslineも」).
   - Permissions: switched under the box's ⋯ among t3code's names, each
     agent offered only the modes it may switch to while it runs, as
     t3code offers each provider only its `supportedRuntimeModes` (owner, 2026-12-13, of a review: 「OK.」). A Claude session is offered
     要承認, 編集を自動承認 and 自動 (`default`, `acceptEdits`, `auto`),
     自動 always, since Claude may refuse it for reasons the page cannot
     know beforehand (the model, the provider, the CLI version, a
     setting's `disableAutoMode`, Anthropic's side) (owner, 2026-12-14, review 1: 「ok」); a switch Claude
     refuses is said and the mode shown stays (owner, 2026-12-13, review 2: 「ok」);
     フルアクセス (`bypassPermissions`) is not offered, since a Claude
     session started without it allowed cannot switch into it. A Codex
     session is offered 要承認, 自動 and フルアクセス (the page's
     `read-only`, `auto` and `full-access`). Plan mode is not among the
     permissions and has no button of its own, as t3code's web shows none:
     it stays the page's `/plan`, in the menu of the agent's commands;
     `dontAsk` is not offered (owner, 2026-12-14, review 1: 「ok」). The mode shown
     is the one the session reports, and a chip shows it in the box when
     it differs from the mode the session was started in; agent-harness
     starts a main Claude session in `auto`.
   - Stashing a draft: ⌘S; a tab 退避 with the count on the box's top
     edge opens 退避したプロンプト, each restored or deleted.
   - Background work: a line at the end of the conversation, the count of
     background tasks with 詳細 and 停止.
   - The agent's checklist: タスク in the thread details panel.
   - The agent's commands: the menu that `/` opens in the box, which
     lists the page's functions for the agent's vendor, those 機能 lists
     today; one picked there runs as it runs from 機能 today, not as a
     line sent to the agent; the header's 機能 goes (owner, 2026-12-14, review 1: 「ok」).
   - An approval asked for: a card with a shield, what is asked and its
     detail, 拒否 and 承認, and このセッションでは常に許可 under ⋯.
   - Attaching: a button in the box where t3code has its own, in place
     of today's label 画像 (owner, 2026-12-14, review 1: 「ok」).
   - Closing the sidebar: its toggle, with back and forward beside it,
     stays fixed at the top left, over the header when the sidebar is
     closed, and ⌘B toggles it, as the Claude app keeps them, with
     新規作成 a row of the sidebar under them (owner, 2026-12-13: 「閉じたら何も見えなくなる」,
     then, picking the Claude app's sidebar top).
   - Earlier parts of a conversation: a thread opens on its last events,
     as today (1500), and while earlier ones remain a divider at the top
     reads 以前のターンを読み込む (以前のターンを読み込んでいます… while
     loading) and loads the next earlier part, as does scrolling up at
     the top, the reading position kept, as t3code does.
     The server must give the events before a given one. Item 9's threads too (owner, 2026-12-13, of the first load: 「だいぶ載せる量が少ないのね」, then,
     offered t3code's form: 「はい」).
   - Keys: t3code's default keys
     for every function the page has; ⌘F opens a find bar that searches
     the whole thread, earlier events included, as t3code's `chat.find`;
     herdr's ctrl+b keys stay only where they meet none of them (owner,
     2026-12-13, told ⌘F does nothing in kotodane: 「同じにしたいです。」).
   Where t3code has no such control, the page does as follows:
   - Opening every tool call's detail at once: none; each opens alone, as
     in t3code.
   - Searching what was sent (履歴を検索 and Ctrl+R): none; ↑ and ↓ in an
     empty box call back what was sent, as in t3code.
   - Ending an agent: エージェントを終了… in the menu that ⋯ after the
     thread's title opens, as the Claude app's header, after a
     confirmation (owner, 2026-12-13, picking the Claude app's header).
   - The Supervisor's notices: a pill above the sidebar's foot, closed
     with 通知を閉じる, as t3code warns of the machine's load.
   - A thread's kind is shown by an SVG icon before its title, with no
     word beside it; the word (メイン, セッション, 調査, レーン) is the
     icon's tooltip and accessible name (owner, 2026-12-13, asked whether
     the kinds go to icons as the states did: 「はい」). An investigation and a
     lane differ in shape and colour: Lucide's telescope in amber, and
     its git-branch in cyan (owner, 2026-12-13: 「laneagentとinvagent（keptagent)の区別がつくアイコンが欲しい」).
8. The sidebar has no section of finished threads (t3code's 対応済み,
   which the prototype had filled with agents whose process had ended).
   An agent closed on purpose (a lane thrown away, an agent ended through
   the page) is not listed, nor is a lane thrown away (owner, 2026-12-13, review 2: 「ok」). An agent whose process died and whose
   automatic resume failed is listed in its place with the state 失敗,
   and its thread holds, above the box, a bar saying so with 再開, which
   takes its conversation up in a new agent as the page's `/restart`
   does, for a Codex agent as for a Claude one, both being taken up by the
   Supervisor's `continue_as` (owner, 2026-12-14, review 1: 「ok」). This is because the
   Supervisor already resumes, when it starts again, every hosted agent
   not closed on purpose, so taking one up by hand is wanted only when that fails
   (owner, 2026-12-13: 「でも俺の使い方的に、laneをどんどん捨てていくから大量にexitが残るよ」,
   then 「再開したくなるのはねぇ。そもそもエミュレーター自体が落ちた時とかくらいなんだよね。全落ちして、どうしようもなくなった時」,
   then, offered this: 「OK.」). The view tells the two apart. An agent that belongs to no repository, such
   as one a test started in a temporary folder, is not listed.
9. Until every agent leaves herdr (leave-herdr's Follow-up
   t-ah-a9c21aa1c32af73c7eb0ae9cf0f8156d), the thread
   of an agent running in herdr shows its conversation, read only, from
   the record its vendor writes of the session, found from the runtime
   and the session id the Supervisor holds for it
   (with Claude Code's `config_dir`); the box sends it plain
   messages alone, submitted to its pane as `herdr agent prompt` does, as the harness's
   own delivery submits them (owner, 2026-12-14, review 1: 「ok」);
   approving, interrupting,
   switching model or permission and every other control stay in herdr,
   which the thread says above the box, and the server refuses them;
   find, earlier turns and a tool call's detail work as in any thread
   (owner, 2026-12-13, review 2: 「ok」). The page and herdr are not kept
   in step both ways, since a vendor session cannot be driven from
   two places at once (owner,
   2026-12-13, asked about mirroring herdr: 「はい」). The main session running in herdr is one of these
   threads (item 1).

## Verification

- Test: End to end, the page opened in a browser on the data in
  `_dev/explore/references/ui-tune-fixture/`: in each state a file of
  `_dev/explore/references/ui-tune-aria/` names, the page's accessibility
  tree equals that file child for child, no word, control or element
  more or less; the page acts on exactly the keys of
  `_dev/explore/references/ui-tune-keys.txt` and on no other.
- Test: End to end, in a thread whose agent runs a turn: Escape stops it
  only as item 7 says, and a key marked `isComposing` or `keyCode` 229
  stops nothing and sends nothing.
- Test: A property, over generated conversations longer than 1500
  events: a thread opens on the last 1500, and loading earlier parts
  until none remain gives every event once, in order.
- Test: End to end, on a Supervisor holding a lane thrown away, a closed
  agent and an agent in no repository: none of them is listed.
- Test: End to end, a message typed in a herdr thread reaches its pane,
  and the server refuses every other control asked on that thread.
- Test: End to end, a Claude session refusing `auto`: the page says so
  and shows the mode the session reports.
- Test: The page makes no request outside its origin under a CSP
  that differs from today's only by `font-src 'self'`, and ships Lucide's licence and each font's notice and OFL text.
- Test: End to end, on a lane holding items that wait with its
  investigate agent: each item's line of what it waits on is in the
  lane's tooltip and shows when the lane is opened, and the sidebar holds
  no line of it under the lane's row.
- Test: Mutation testing of the code that orders and nests the sidebar's
  rows; the item says which alterations no test noticed.
- Owner: In kotodane's window the page looks as
  `_dev/explore/references/ui-tune-prototype.png` does, and Japanese typed
  in the box converts and commits as in other apps.

## Preconditions

## Constraints

- The worker completes the work in the lane's worktree within the lane
  contract. The owner decides irreversible operations, and the farm merges the
  finished lane's PR.
- What can be measured now is measured now, not left for later. When a
  measurement needs the owner's action, everything that action makes
  measurable is measured once the owner has taken it.
- The Spec writes no illustrative example: no made-up value, path, name or
  text that stands for a kind of thing.
- A worker's edits to the adopted Spec are limited to its Execution notes.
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

## Non-goals

## Execution notes

Choices made where the Spec left room, and premises that did not hold
(lane 38a37069-1).

- Keys: the list says the page acts on no other key, so herdr's ctrl+b
  keymap is gone whole. The box keeps a text box's own keys, which the list
  does not name: Enter and Shift+Enter, ↑ and ↓ (sent messages and the
  completion list), Tab and → (the suggestion), Enter in the find bar.
- Attaching (item 7): no reference tree holds an attach button, so it shows
  only in a thread whose hosted agent is running; an image can be pasted
  into the box of any thread the page drives, the new thread's included.
- The fixture's investigations carry no `spec`; a lane sits under an
  investigation when its `spec` is that investigation's, or
  `docs/specs/<name>.md` when the view gives none.
- A failed investigation heads its group, as the reference tree `failed.yaml`
  has it; one whose state is unknown ends it.
- A Codex app-server keeps no input queue, so a message queued during a Codex
  turn waits in the open page and is sent when the turn ends.
- A Claude agent's mode was recorded as soon as it was asked for, so a refused
  `auto` showed as `auto`. It is now recorded when Claude Code answers. The
  refusal is tested on a switch during a session; what Claude Code itself does
  when a session cannot start in `auto` was not exercised.
- The prototype shows a state on the main session's row, and the reference
  tree shows none for a session whose state is unknown; the tree was followed.
- The Verification's tests were `tests/test_page_tree.py` (the reference trees
  of `_dev/explore/references/`, which is not tracked) and
  `tests/test_page_ui.py`, driving the page in a browser through Playwright,
  served by `tests/page_fixture_server.py`.
- Main's test-prune (a705e4768, 7164964b0), merged into the lane at dbaf6878c,
  deleted `tests/test_chat_page.py`, whose `Chat` `tests/test_page_ui.py`
  imported, and makes `scripts/check_test_evidence.py` refuse a `contract`
  line a lane adds. Run once on the merged tree, with `Chat` moved to a module
  that is not a test module, the 26 tests passed; the lane then drops both
  test files, their eleven lines and the fixture server. The Playwright pins,
  the stand-in's refusal of a mode (`STAND_IN_REFUSE_MODE`) and the config
  key `page.home` stay: the lane tests run in the environment of
  `harness/requirements.txt` and use all three.
- Mutation testing of the sidebar's ordering and nesting code: 43 single
  alterations, 7 unnoticed. Four are in how agent-harness's repository is
  found when the view marks none as home, which neither source of the view
  does; two in the role and round of a lane conversation's title when the
  worker or the lane lacks them; one (dropping the check that a lane has a
  `spec`) changes nothing. Run again with only the reference-tree test, once
  `tests/test_page_ui.py` was gone: 21 alterations of `sidebar.js`, 8
  unnoticed (a lane nested under two investigations, a nested lane not
  marked nested, the lanes no investigation holds put before the other
  sessions, a lane with no Spec nested anyway, the home the view marks not
  taken first, the choice ignored, the main sessions only of the chosen
  repositories, a lane row standing for its first agent).
- Not exercised: a real herdr, a real vendor, and the two owner checks
  (kotodane's window, Japanese conversion).
