# bitbucket-landing: a repository hosted on Bitbucket lands through Bitbucket pull requests the same way one hosted on GitHub lands through GitHub pull requests

## Scope

### The owner's words (verbatim, 2026-11-12)

「先にbitbucketverの想定もした方が良いだろうね」 (idea row `t-ah-20261112-152603`)

「じゃあinvestigateする必要があるね。つまり今,github前提で書かれているケースを全て洗い出し、それをbitbucketケースに変えるということです。そしてbitbucketを使う場合においてもprを出してmergeまで進めるようにする、つまりやり方をgithubに合わせるが、それをbitbucket仕様に変更するという感じですね」

Asked whether TDF's Bitbucket main, today a history-less export made by
TDF's `scripts/export_bitbucket.py`, becomes TDF's real main with its full
history (so that a lane PR can merge into it, as on GitHub), keeps the
export, or leaves TDF on local landing, the owner answered 「1a」: TDF's full
history is pushed to Bitbucket and Bitbucket's main is TDF's real main.

Asked whether the farm talks to Bitbucket through the Bitbucket Cloud REST
API 2.0 with an Atlassian API token kept in the macOS Keychain, or through
Atlassian's Teamwork Graph CLI (`twg`) as it uses `gh`, the owner answered
「a」: the REST API, with the token in the Keychain.

Asked whether that token is a new one issued for agent-harness with pull
request and repository read and write scopes, registered once by the owner
as the Keychain item below, or the token lab_akatsuki_pipeline's git already
uses, the owner answered 「3a」: a new token for agent-harness.

Asked which work places `.agent-harness.json` in TDF, MSprimary and
lab_akatsuki_pipeline, the owner asked back 「配置するためのsetupコマンド作る？」.
Asked whether that setup command is made in this work and run on the three
repositories by farm-any-repo (`t-ah-20261112-140011`), made and run here, or
left to farm-any-repo, the owner answered 「a」: it is made here, and
farm-any-repo runs it.

Asked whether Bitbucket's main carries merge restrictions that would refuse
the farm's own merges, the owner answered 「私はしているね。私しかできないって感じですお。　でもこれ考える必要あるの？その時の例外処理については今考えなくていいと思うよ。」:
main is restricted so that only the owner merges, and the token is the
owner's account's, so the farm's merges pass as the owner's; a refused
merge is not provided for.

Asked whether a run with `--landing-remote` also does today's shaping or
only writes the setting, after hearing that the option names the remote the
PR lands on, the owner answered 「まあその時にいい感じの指定するでいいと思うわ」:
the run names what it wants at the time, so the option writes only the
setting and shaping is today's separate run.

Asked whether Bitbucket remotes are recognised only on `ssh.bitbucket.org`
(lab_akatsuki_pipeline's HTTPS remote then switched to SSH) or in both the
SSH and HTTPS forms, the owner first said 「ssh.bitbucket.orgしか想定する必要がない気がするんだけど、だってそうでないものは今後使えないものでしょ？」
and then answered 「a」: only `ssh.bitbucket.org`.

The owner also asked that MSprimary and lab_akatsuki_pipeline be taken as
references beside TDF.

### The Bitbucket repositories this serves

All three are in workspace `concierge_tarou` on Bitbucket Cloud:

| repository | remote name | remote URL form | Bitbucket main |
| --- | --- | --- | --- |
| TDF (`lab_tdf_agent`) | `bitbucket` | `git@ssh.bitbucket.org:concierge_tarou/lab_tdf_agent.git` | full history, after TDF's own switch from the export |
| MSprimary (`lab_primarylife`) | `bitbucket` | `git@ssh.bitbucket.org:concierge_tarou/lab_primarylife.git` | full history; an ancestor of local main |
| lab_akatsuki_pipeline | `origin` | HTTPS on `bitbucket.org` with the token-auth user (to switch to SSH) | full history; an ancestor of local main |

None holds a
`.agent-harness.json` yet. Today each lands by a local merge on the owner's
machine and a push of main.

### Where agent-harness assumes GitHub today

Every place that would stop or misjudge a repository hosted on Bitbucket:

- `scripts/repo_policy.py`: `parse_config` accepts only `service` `"github"`
  and checks `repository` as `owner/name`; `configured_remote` recognises the
  configured repository only by a `github.com[:/]owner/name` URL.
- `harness/farm/integrate.py`: `gh_json` and `gh_read` run the `gh` command
  against GitHub's REST API; `pr_read` and `pr_identity` read GitHub's pull
  request object (`number`, `base.repo.full_name`, `base.ref`,
  `head.repo.full_name`, `head.ref`, `head.sha`, `merged`, `state`,
  `html_url`); `finish_merged` merges a yolo row's PR with GitHub's merge
  endpoint and its `sha` guard, and judges merged by `merged`;
  `choose_outcome` (`integrate.sh LANE --outcome ...`) takes a PR as open
  only when `merged` is false and `state` is `open`; `publish_ready` lists open PRs by
  `head=owner:branch`, sets a `farm/acceptance` commit status, opens or
  updates the PR and reads it back. The PR body's length limit cites GitHub.
- `scripts/land_records.py`: refuses any remote whose URL lacks `github.com`,
  then lists, opens and merges the records PR through `integrate.gh_read` and
  `integrate.gh_json`.
- `harness/farm/row_material.py`: `remote` lists and closes a lane's open PRs
  with `gh pr list` and `gh pr close`.
- `harness/farm/controller.py`, `harness/farm/spec.py`,
  `skills/herdr-ops/scripts/_spec.py`: log lines, docstrings and comments
  that name GitHub's main or a merge on GitHub; their behaviour already
  follows the configured remote.

The other places that name GitHub are not about where a repository is hosted
(a source URL in `harness/config/infrastructure-monitor.md` and
`harness/quota/statusline.py`, the WebFetch domains `skills/herdr-ops/scripts/outside_check.py`
withholds, a noreply address in `skills/herdr-ops/scripts/smoke_live.py`,
skill manuals and icons) and are left as they are.

### Finished behaviour

1. **`.agent-harness.json` can name Bitbucket.** `scripts/repo_policy.py`
   accepts `service` `"bitbucket"` beside `"github"`. For Bitbucket,
   `repository` is `workspace/repo_slug`, and `configured_remote` recognises
   the configured repository by one rule, as it recognises
   `github\.com[:/]owner/name` for GitHub: an SSH remote URL on
   `ssh.bitbucket.org` whose path is `workspace/repo_slug`, optionally
   ending in `.git` (`git@ssh.bitbucket.org:workspace/repo_slug.git`). No
   other Bitbucket URL form is recognised. The remote's name is whatever
   `remote` says (`bitbucket` or `origin` above). `landing_mode` stays
   `"pr"` only.
2. **One hosting interface, two services.** Every pull request operation the
   farm and `scripts/land_records.py` perform goes through one interface in
   `harness/farm/integrate.py` chosen by `service`: list the open PRs from a
   branch into main, open one, update its title and description, read one, merge one at
   the head the farm published, close one without merging, and attach the
   farm's acceptance result to a commit. GitHub keeps its present calls
   through `gh`. Bitbucket uses the Bitbucket Cloud REST API 2.0
   (`https://api.bitbucket.org/2.0/repositories/{workspace}/{repo_slug}/...`):
   `pullrequests` (list with `state=OPEN` and a `source.branch.name`
   filter, create), `pullrequests/{id}` (read with GET, update the
   title and description with PUT),
   `pullrequests/{id}/merge` with `merge_strategy` `merge_commit`,
   `pullrequests/{id}/decline` (close without merging), and
   `commit/{hash}/statuses/build` with `state` `SUCCESSFUL`, key
   `farm-acceptance` and `refname` `lane/<lane>`, the PR's source branch,
   which is what links a Bitbucket commit status to the PR. A read is retried on a server error (5xx) as `gh_read`
   retries today; a write is not, except the records merge of
   `scripts/land_records.py`, which keeps its present retry while GitHub is
   still computing mergeability right after the push (HTTP 405), for GitHub
   only. Nothing is installed for this: the calls
   are plain HTTPS requests from Python.
3. **The Bitbucket credential is read from the macOS Keychain.** Each
   Bitbucket call authenticates with HTTP Basic: the Atlassian account's
   email as user and an Atlassian API token as password, both from one
   generic-password item of the login Keychain whose service is
   `agent-harness-bitbucket`. The email is the item's account attribute
   (`"acct"` in the output of `security find-generic-password -s
   agent-harness-bitbucket`); the token is its password, printed alone by
   `security find-generic-password -s agent-harness-bitbucket -w`. The token
   is never written to a file, a log, a PR body or a command line.
4. **Every caller reads one PR form.** The interface returns a PR from either
   service in one form: its number, its link, its title, its description, its source
   and destination repository and branch, its source commit, and a state
   that is one of open, merged, or closed without merge. Every reader of a PR uses that form:
   `pr_identity`, `choose_outcome`, `finish_merged`, `publish_ready`'s
   read-back of the pushed head, and `scripts/land_records.py`. For GitHub
   the form comes from the present fields (`number`, `html_url`, `title`, `body`,
   `base`, `head`, `merged`, `state` `open`). For Bitbucket: number `id`, link
   `links.html.href`, title `title`, description `description`, `destination` and `source` (`repository.full_name`,
   `branch.name`, `commit.hash`), and `state` `OPEN` as open, `MERGED` as
   merged, `DECLINED` or `SUPERSEDED` as closed without merge. Bitbucket
   returns an abbreviated source commit hash, so a published head matches
   when it begins with that hash.
5. **Merge at the published head.** Bitbucket's merge takes no expected head,
   so before each merge the farm (a yolo row's lane in `finish_merged`) and
   `scripts/land_records.py` read the PR and merge only when its source
   commit is the head they pushed.
6. **The same landing, to Bitbucket's specification.** For a repository
   whose `.agent-harness.json` names Bitbucket:
   - a ready lane is published as one PR from `lane/<lane>` into the
     configured main on Bitbucket, carrying its record commit, exactly as on
     GitHub; the owner's merge of it on Bitbucket is the landing, and
     `integrate.sh LANE` then fast-forwards local main to the remote's main
     and removes the lane;
   - `scripts/todo_v3.py idea` and `investigate.py adopt` land their records
     branch through `scripts/land_records.py`, whose check that the
     configured remote's URL is the configured repository uses the same
     URL recognition as item 1 for the configured service (in place of
     today's `github.com` substring check), and which opens and merges the
     records PR on Bitbucket and fast-forwards local main, returning
     `"landed": true` with the PR's `number` and `url` from that one form,
     as it returns them for GitHub today;
   - the controller's `follow_main` and lane material removal act on the
     configured remote as they do now, closing a removed lane's open PR by
     declining it.
7. **No message names a service the repository does not use.** Log lines,
   refusals and docstrings in the files above that say "GitHub's main" or
   "merge on GitHub" say the configured remote's main, or name the
   configured service.
8. **`scripts/setup_repo.py --root PATH --landing-remote NAME` writes the landing
   setting.** Given a remote name, setup reads that remote's URL and writes
   `.agent-harness.json` at the root: `service` from the URL's host
   (`github.com` gives `"github"`; `ssh.bitbucket.org` gives
   `"bitbucket"`), `repository` from the URL's path (`owner/name` or
   `workspace/repo_slug`, without `.git`), `remote` as given, `main_branch`
   from the remote's default branch (`refs/remotes/NAME/HEAD`, which all
   three repositories above hold), and
   `landing_mode` `"pr"`; `scripts/repo_policy.py`'s `parse_config` accepts
   what it writes. With `--landing-remote`, setup writes only
   `.agent-harness.json` and does none of today's shaping; shaping stays
   today's run without the option, made when wanted. Setup commits and
   stages nothing, as it does today. Without `--landing-remote`, setup
   behaves as today.
9. A repository with no `.agent-harness.json` keeps its present local
   landing.

## Non-goals

- TDF's own switch from the export to its full history on Bitbucket, and
  retiring its `scripts/export_bitbucket.py` and `scripts/import_bitbucket_pr.py`:
  that is work in TDF, not in agent-harness.
- Running `scripts/setup_repo.py --landing-remote` on TDF, MSprimary and
  lab_akatsuki_pipeline: that is farm-any-repo (`t-ah-20261112-140011`).
- Switching lab_akatsuki_pipeline's `origin` from HTTPS to
  `git@ssh.bitbucket.org:concierge_tarou/lab_akatsuki_pipeline.git` before
  its setup: that is farm-any-repo (`t-ah-20261112-140011`).
- Each repository's Phase 0 confirmation (`scripts/repo_policy.py
  confirm-publication refs/heads/main`, then `scripts/repo_policy.py
  install`), without which `publication_ready` refuses the first lane PR:
  asked whether it is farm-any-repo's, run after setup, or setup's own, the
  owner answered 「aとの決定をmainに送ってmainがそのfarmに送りましょう」: it is
  farm-any-repo's, and the main session carries that decision to it.

## Owned paths
