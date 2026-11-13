# Group Collaboration Assignment

## 1. Project Goal

Build the first working layer of a multi-agent group collaboration programming system (Version 0.1).

Multiple human + AI pairs must be able to work together effectively as one group on one programming assignment, using a shared GitHub repository, without requiring a centralized Dispatcher or central coordinator.

## 2. Key Components

- **Deterministic CLI (`tools/groupctl.py`)**: Zero-dependency collaboration tool managing identity, events, state tracking, and deterministic repository mechanics.
- **Portable Agent Instructions (`AGENTS.md`)**: Teaches AI coding agents the standard collaboration command vocabulary (`SYNC`, `PUB`, `INT`, `REV`, `TEST`, `STATUS`, `FINAL`) and when to invoke `groupctl`.
- **Shared Repository Contract (`.group/`)**: Immutable event logging (`.group/events/`), membership records (`.group/members/`), and finalization artifacts (`.group/final/`).
- **3-Level Verification**: Integration goes beyond Git text merges, ensuring mechanical validation (build/test) and semantic AI review.
