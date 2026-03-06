# Layer Separation Rules

**Date:** 2026-03-06  
**Status:** Active  
**Tags:** `architecture`, `layers`, `imports`

## Summary

The codebase is organized into strict layers with one-way import dependencies. This prevents circular dependencies and keeps each layer focused.

## Layers (top → bottom)

| Layer    | Folder          | Responsibility                        | Can import from        |
| -------- | --------------- | ------------------------------------- | ---------------------- |
| CLI      | `src/main.py`   | User I/O, argument parsing            | pipeline, schemas      |
| Pipeline | `src/pipeline/` | Orchestration, calls agents in order  | agents, schemas, utils |
| Agents   | `src/agents/`   | LLM calls, prompt engineering         | schemas, config        |
| Schemas  | `src/schemas/`  | Pydantic models (data contracts only) | nothing                |
| Config   | `src/config.py` | Settings from `.env`                  | nothing                |
| Utils    | `src/utils/`    | Pure helpers (no business logic)      | schemas, config        |

## Key Rule

> **Agents never call other agents directly.** The pipeline layer orchestrates all inter-agent communication.

This ensures agents remain independently testable and reusable.

## Why This Matters

- **Testability:** Each agent can be unit-tested with mock inputs, no pipeline setup needed.
- **Debuggability:** When something breaks, you know exactly which layer to look at.
- **Extensibility:** New agents or pipeline stages can be added without touching existing agents.
