# Graph Navigation System

The `graph/` folder is the index that makes this doc system navigable in ~600 tokens.

## Files

| File | Purpose |
|---|---|
| `catalog.yaml` | Every document as a node — id, path, type, status, tags |
| `edges.yaml` | Typed relationships between nodes |
| `topics.yaml` | Topic taxonomy — groups nodes by domain |
| `aliases.yaml` | Short names mapped to canonical node IDs |

## How to Add a Doc

1. Create the file in the appropriate `pipeline/` subfolder
2. Add an entry to `catalog.yaml` with the correct `type`, `status`, and `tags`
3. Add edges to `edges.yaml` for any relationships to existing docs
4. Update `topics.yaml` if it belongs to an existing topic grouping
5. Add an alias to `aliases.yaml` if it will be frequently referenced

## Node ID Convention

Format: `{type}-{component}-{topic}` in kebab-case.

Examples:
- `explanation-pipeline-icp-scoring`
- `reference-pipeline-lead-schema`
- `howto-pipeline-add-search-source`
- `adr-001-openrouter`

## Edge Relation Types

| Relation | Meaning |
|---|---|
| `depends-on` | Reader should read the target first |
| `elaborates` | Target goes deeper on the same topic |
| `implements` | Target is the code implementing this doc |
| `adr-for` | Target is the decision record for this doc |
| `how-to-for` | Target is a how-to guide for the task described here |

## AI Agent Navigation Workflow

1. Read `catalog.yaml` — find the node closest to your need
2. Check `aliases.yaml` — use short names if you know roughly what you need
3. Check `topics.yaml` — narrow down by topic domain
4. Follow `edges.yaml` — find prerequisite or deeper docs
5. Open the doc at `path`
