# Agent Skills

This directory contains [Agent Skills](https://agentskills.io) for the AIP
Gateway — structured instructions that teach an AI coding agent (Claude Code,
Codex, and others) how to operate this project. The layout follows the
[`google/skills`](https://github.com/google/skills) convention: each skill is a
folder with a `SKILL.md` entry point and a `references/` directory of
load-on-demand detail docs.

## Available skills

| Skill | Purpose |
|-------|---------|
| [`aip-gateway-setup`](aip-gateway-setup/SKILL.md) | Install, configure, validate, run, and verify the AIP Gateway as a policy proxy in front of an MCP/A2A server. |

## Installing

With the [`skills` CLI](https://agentskills.io):

```bash
npx skills add sunilp/aip-gateway
```

The installer lets you pick skills, choose which agent harnesses to configure,
and install at project or global scope.

## Skill format

Each `SKILL.md` begins with YAML frontmatter:

```yaml
---
name: aip-gateway-setup
metadata:
  version: "1.0.0"
  category: Security
description: >-
  One or two sentences describing what the skill does and when to use it.
---
```

The body stays lean — an overview, prerequisites, and a numbered
setup/usage walkthrough — and links into `references/*.md` for depth, so an
agent loads only the detail it needs.
