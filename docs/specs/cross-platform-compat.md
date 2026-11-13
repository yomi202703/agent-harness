## Scope

The owner said: 「あと下記を今度考えることをtodoに残しておいて」. The owner attached a ChatGPT answer. That answer is not the owner's words; it is summarised here:

- What is wanted is not WSL. It is cross-platform compatibility and reproducibility of the environment.
- Approach 1 is Docker, which hides OS differences behind one Linux container. It cannot remove CPU-architecture or kernel differences.
- Approach 2 is a CI matrix, for example GitHub Actions on macOS, Windows and Ubuntu. It tests on each OS instead of hiding the differences.
- Other tools named:
  - lockfiles or Nix, to pin dependency versions;
  - multi-platform builds, for ARM and x86;
  - tests run under CPU and memory limits.
- For an Apple Silicon Mac plus Linux on AWS, the answer named Docker, a CI matrix and per-architecture tests as the likely combination.
- The open distinction the answer ended on: is the goal to run the same Linux environment from any OS, or to run the same code natively on macOS, Windows and Linux? The two need different solutions.

Finished behaviour: not settled yet. This row is a note to think about later. When it is taken up, create `docs/cross-platform.md` for the settled approach. The Acceptance stays the placeholder until the owner settles which of the two goals applies and what finished looks like.

## Owned paths

- `docs/cross-platform.md`

## Acceptance

`python3 scripts/todo_v3.py acceptance-missing --row t-ah-20261020-022512`

## Source text

# Cross-platform compatibility and reproducible environments

## Scope

The owner said: 「あと下記を今度考えることをtodoに残しておいて」. The owner attached a ChatGPT answer. That answer is not the owner's words; it is summarised here:

- What is wanted is not WSL. It is cross-platform compatibility and reproducibility of the environment.
- Approach 1 is Docker, which hides OS differences behind one Linux container. It cannot remove CPU-architecture or kernel differences.
- Approach 2 is a CI matrix, for example GitHub Actions on macOS, Windows and Ubuntu. It tests on each OS instead of hiding the differences.
- Other tools named:
  - lockfiles or Nix, to pin dependency versions;
  - multi-platform builds, for ARM and x86;
  - tests run under CPU and memory limits.
- For an Apple Silicon Mac plus Linux on AWS, the answer named Docker, a CI matrix and per-architecture tests as the likely combination.
- The open distinction the answer ended on: is the goal to run the same Linux environment from any OS, or to run the same code natively on macOS, Windows and Linux? The two need different solutions.

Finished behaviour: not settled yet. This row is a note to think about later. When it is taken up, create `docs/cross-platform.md` for the settled approach. The Acceptance stays the placeholder until the owner settles which of the two goals applies and what finished looks like.

## Owned paths

## Acceptance

## Execution notes
