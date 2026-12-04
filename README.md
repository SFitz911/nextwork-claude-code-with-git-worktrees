# Claude Code with Git Worktrees

> 📚 **NextWork learning project.** This is a practice project I built while working through NextWork's [Claude Code with Git Worktrees](https://nextwork.ai/projects/7b738cc2-e7c9-5626-9562-c1dc9a733fc6) guide. It is part of my **Learning** portfolio and is fully separate from my production projects.

**Category:** Learning › Claude Code  
**Status:** ✅ Completed

**Proof:** Official NextWork write-up: [web](https://nextwork.ai/build_a_rag_api_with_fastapi_sfitz9111/docs/7b738cc2-e7c9-5626-9562-c1dc9a733fc6) · [PDF](proof/claude-code-with-git-worktrees.pdf)

## Overview

A git worktree gives each AI session its own folder and branch from one repository, so several sessions can edit at once without overwriting each other. The hard part is afterwards: the branches all touched the same files, so merging means real conflicts. I ran each step as a separate headless Claude Code session and kept the transcripts, the branch graph and the worktree list as evidence.

## Summary

I ran the whole thing in real Claude Code. Three `claude -w` sessions ran at the same time, each in its own worktree and branch, and each added one feature to a small budget tracker: spending categories, a monthly summary with charts, and CSV export/import with date checks. A fourth session merged the three branches into main and fixed real conflicts. For the secret mission I had Claude write a `feature-builder` subagent with `isolation: worktree`, then a session started two of them at once and they built a `delete` command and per-category spending limits in their own worktrees; a last session merged those too. The result is one tracker with 11 commands and 68 passing tests.

The checks behind this are in [`docs/verification.txt`](docs/verification.txt).

## Skills & tools

Claude Code worktrees (`claude -w`), Parallel sessions, Subagents with `isolation: worktree`, Git merging and conflict resolution, Python unittest

## What I built

- `budget.py` and `test_budget.py`: the finished tracker (add with categories, list, delete, balance, categories, summary, budget limits, check, chart text/HTML, export, import) and its 68 tests.
- `prompts/`: the exact prompt for each session. `docs/session-log.md` is the readable log of every session: tool calls, refusals and replies, including the first subagent attempt that failed.
- `docs/git-graph.txt` and `docs/worktrees.txt`: the final merge graph (three feature merges, then two subagent merges) and the worktree and branch list while the agent worktrees existed. `docs/worktree-evidence.png` is those two outputs rendered as an image (not a window screenshot).
- `.claude/agents/feature-builder.md`: the subagent with `isolation: worktree`, drafted by Claude Code in `prompts/agent-author.txt`. `CLAUDE.md`: the working rules every session read.
- `docs/command-reference.md`: the command reference Claude wrote after trying every example. `tests/run.sh`: unit tests plus an end-to-end run in a temporary folder.

## How to run

```bash
python3 budget.py add 2026-12-02 -12.50 lunch --category food
python3 budget.py summary
python3 budget.py chart --html chart.html
# worktree sessions, from your own repo:
claude -w feat-name   # a new worktree and branch under .claude/worktrees/
```

## Verification

I ran the verification command on 2026-12-03. The full output is in [`docs/verification.txt`](docs/verification.txt).

```bash
bash tests/run.sh
```

## Notes

The three feature sessions started at 18:28:03 and finished at 18:28:50 (Chicago time), about 45 seconds each, so they really overlapped. The first merge was clean; the next two conflicted in `budget.py` and `test_budget.py` (the `add` signature, the argument parser and the test classes) and Claude kept both sides. Export doesn't write categories, a gap Claude flagged and I left alone. My first attempt to run the two subagents failed: headless sessions can't ask permission, so the subagents' chained shell commands were refused and nothing was committed. That transcript is kept in the log. I fixed it by telling them to use one plain command per call, then reran. Also, `CLAUDE.md` says never to touch main and the merge prompts asked Claude to merge on main, so it pointed out the clash and went ahead.

---

Original project: <https://nextwork.ai/projects/7b738cc2-e7c9-5626-9562-c1dc9a733fc6> · Part of my NextWork Learning portfolio ([hub](https://github.com/SFitz911/nextwork-portfolio)).
