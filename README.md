# Sentinel AI Agent Security — Living Brief

A self-updating brief on securing enterprise AI agents with Microsoft Sentinel.

Derived from ["Securing Enterprise AI Agents with Microsoft Sentinel"](https://techcommunity.microsoft.com/blog/coreinfrastructureandsecurityblog/securing-enterprise-ai-agents-with-microsoft-sentinel/4542583)
by SantoshPargi (2026-07-31), and continuously reconciled against Microsoft Learn.

**Live page:** https://thomaswillner.github.io/sentinel-ai-agent-security/

## How it works

Two independent update axes:

1. **The source article changes** — detected exactly via the Khoros REST API (`last_edit_time` + body hash).
2. **Microsoft reality drifts away from the article** — every named entity is pinned to an
   authoritative `learn.microsoft.com` URL and re-measured on each run.

Daily and manual runs on `main` sweep both sources, build and test the brief, and propose
changes to `state/reconciliation.json` in a pull request. A pending refresh stays unchanged
during review. A maintainer approves the workflow runs and reviews the diff and checks.
Daily runs, manual runs and pushes to `main` all check live sources and publish only the
committed snapshot to Pages after the gates pass. Generators never touch the network or the clock,
so builds are byte-reproducible.

## Design rules

- **Fail closed.** Unreachable source, unverifiable claim or failed gate aborts the run and
  publishes nothing. `UNREACHABLE` is never counted as a pass.
- **No LLM in the build path.** Facts are extracted from live pages; narrative is fingerprinted
  and flagged for review when its source moves.
- **Derived brief, not a reproduction.** No Microsoft prose or imagery is republished. Diagrams
  are generated from `model/diagram.yaml`; prose is our own synthesis, with attribution and links.

## Exit codes

`0` success · `2` drift needs review · `3` inconclusive/unreachable · `4` gate failure

The refresh tests use Bash and Node.js to run the workflow scripts with local fixtures.

## Layout

| Path | Role |
|---|---|
| `model/` | Canonical model: watched entities, figures, content |
| `src/sasb/` | Sources (network), generators (pure), gates |
| `state/reconciliation.json` | Per-entity verdicts with evidence and timestamps |
| `dist/` | Generated site: HTML, SVG, PNG, PDF, PPTX |

Spec: `docs/superpowers/specs/2026-08-18-sentinel-ai-agent-security-design.md`
