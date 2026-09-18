# 自分の確認を証拠にしない

節: 確かめ方 / 対照の作り方 / 数の持ち主 / 探す前に読んだもの

Read this before writing that something was confirmed. Every rule here comes from a check that was run and whose answer was never read.

## 確かめ方
Put one observation on one line. `ls A; ls B` hides the boundary in the output, so an empty result on one side reads as the neighbour's output and the mistake travels into a report and into the lanes.

The recurring shape is not skipping the check. It is running the check and not reading what it returned: a schema written from memory while the source sat open, a binary assigned to a lane without looking at what `failed_files` means, two listings on one line. The check was made in all three.

A recomputation that contradicts a lane is a candidate, not a correction. Two lanes reporting that a path expression resolves wrongly is evidence; main rebuilding the expression by hand and concluding otherwise is a second reading, and a transcription that drops one segment looks exactly like a refutation. Execute the line rather than copying it.

An expected value written into a brief is something the executor will satisfy. Stating a count that is wrong invites the count being made right by changing the subject, so run the check once yourself and take the expectation from what it returned. Getting this wrong twice in a row is the ordinary case, because the second attempt is written with the same confidence as the first.

## 対照の作り方
A reproduction is only a reproduction if the specimen sits in the scope the claim is about. A mechanism whose scopes are layered refuses at one layer by design, so a failure seen at the wrong layer proves nothing and looks like proof. Build the control at the layer the claim names.

Before reverting a change because a verification step turned red, measure attribution. Isolate the parent commit in a detached worktree and run the same suite there: that separates "red already" from "made red" in one pass. The trap is that a fresh worktree has no ignored files, so a test sweeping a directory with `rglob` goes green there while the live tree stays red. Green in a fresh clone is not a proof of innocence.

When attribution lands elsewhere, the run stays blocked rather than closing. Reverting does not turn it green, so removing the change is not the repair, and the owner decides.

A path a detector produced is resolved the way the code at that line resolves it, not against the repository root. A module-relative `HERE / "_data" / ...` is present while the doc comment beside it reads as root-relative, and the same directory name existing at both levels is where this is most likely. The writing that invites the wrong resolution is a real finding for doc-sync; the absence is not.

## 数の持ち主
A place corrected repeatedly is not wrong, it has the wrong owner. A count that has to be re-fixed every time the thing it counts changes belongs to whatever prints it, so point at the printer and stop carrying the number.

Before comparing two runs of the same metric, fix the population. A corpus scattered across live directories outside the repository lets the same script measure a different set each time, and the difference reads as a defect rather than as a moved denominator.

## 探す前に読んだもの
Reading about a subject is not searching for it. A document describing the target, quoted in the session's own opening, is not a substitute for looking: a fixture demonstrating the exact requirement can already exist, with specs reading it, while a new one is written beside it. Before creating a fixture, a specimen or a script, grep for the property rather than the name. Something nothing tests is itself a sign that it duplicates what already passes.
