# Multi-Agent Group Collaboration Software (Version 0.1)

A decentralized, repository-anchored group collaboration framework designed for human + AI developer pairs working together without a central Dispatcher.

Based on specifications `specs/00_group_collaboration_assignment.md` through `specs/07_testing_and_finalization.md`.

## Features
- **Deterministic CLI (`tools/groupctl.py`)**: Zero-dependency Python tool for git bookkeeping, membership, event emission, inspection, and test tracking.
- **Cross-Platform AI Rules (`AGENTS.md`)**: Prompt and behavioral contract defining 7 shorthand commands (`SYNC`, `PUB`, `INT`, `REV`, `TEST`, `STATUS`, `FINAL`).
- **Sample StateFlow Project (`src/`)**: A modular state machine and workflow evaluator ideal for simulating interface changes, merge conflicts, semantic reviews, and finalization reports.

## Quick Start
```bash
# Run status
uv run python tools/groupctl.py status

# Run test suite
uv run python -m unittest discover tests
```
