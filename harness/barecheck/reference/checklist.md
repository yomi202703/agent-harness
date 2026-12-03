A finding answers a question under Characteristics with no. The
questions under Content items say what a Spec settles where the work has
it: one the work has and the Spec leaves open is a finding under
Complete, and a Spec need not say that one does not apply. A finding
names one concrete case and what goes wrong in it; for a broken writing
rule or a false statement, the case is the passage itself. A preference
for another design, the lack of a detail that changes no outcome, and
the absence of what `## Non-goals` excludes or `## Follow-ups` leaves for
later are not findings; a Scope that contradicts either section is one.
What stands under `### Judged by the owner` is verified by the owner's look at
the work, so that it has no measurable criterion is no finding.

## Characteristics

- **Necessary** (29148 5.2.5): Do the owner's words, the aim or another
  item need each item?
- **Appropriate** (29148 5.2.5): Does each item say how to build
  something only where the outcome depends on it?
- **Unambiguous** (29148 5.2.5): Does each statement have one reading? A
  finding gives two readings and a case in which they differ.
- **Complete** (29148 5.2.5, 5.2.6): Is the outcome settled for each
  state, event, input and failure the work can meet?
- **Singular** (29148 5.2.5): Can each statement be told to be met or not
  as a whole, with no part met while another is not?
- **Feasible** (29148 5.2.5, 5.2.6): Can each item be built with the
  tools and access the Spec names?
- **Verifiable** (29148 5.2.5): Can something be observed that shows
  whether each item is met?
- **Correct** (29148 5.2.5): Does the work, built as written, do what the
  aim and the owner's words say?
- **Conforming** (29148 5.2.5): Does the Spec follow each of the Spec
  writing rules?
- **Consistent** (29148 5.2.6): Can every two statements be met together?
- **Comprehensible** (29148 5.2.6): Can a reader who knows nothing of the
  investigation tell from the Spec what each term and reference means?
- **Able to be validated** (29148 5.2.6): Does the Spec say what will
  show, once the work is in use, whether it reached the aim?
- **Factual** (harness): Is each statement about an outside tool or
  service true by its current official documentation? Statements about
  the repository are not judged.
- **Stated once** (harness): Is each fact stated in one place only, and
  referred to from the others?

## Content items

- **Assumptions and dependencies** (29148 9.6): What must already hold or
  be in place that the work does not itself bring about?
- **External interfaces** (29148 9.6): Which tools, services, standards
  and files from outside does the work read, call or write, and what does
  it rely on in each?
- **System modes and states** (29148 9.5.10): Which parts of the work
  have states, and which table gives each?
- **Concurrency** (harness): Which actors can act on the same state at
  the same time, and what keeps their steps from harming one another?
- **Robustness** (SRE Design Review Checklist): What happens when a step
  fails, is killed, or meets missing or malformed input?
- **Migration and rollback** (harness): What that exists or is running
  does the work change or leave as it is, and what of it is hard to undo?
- **Alternatives considered** (SRE Design Review Checklist): Which other
  designs were considered, and why was each not taken?
- **Quality characteristics** (ISO/IEC 25010:2023): Which of functional
  suitability, performance efficiency, compatibility, interaction
  capability, reliability, security, maintainability, flexibility and
  safety does the work affect, and how?
- **Verification** (29148 9.6): What can the repository's common check
  not show, and which Follow-up shows it?
