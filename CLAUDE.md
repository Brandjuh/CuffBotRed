# CuffBotRed — Project Instructions

Red-DiscordBot V3 cogs for the owner's precinct server. This repo took over from
`Brandjuh/CuffBot` (the retired Node bot) on 2026-07-31 — the owner runs
**Red-DiscordBot exclusively** now, and new work is Python cogs here.

All artifacts — code, comments, docs, commit messages, state files — are written
in **English**. Chat may follow the owner's language (often Dutch).

## Working method (the relay)

Nothing survives between sessions except the repository. Every session:

1. **Orient** — read `STATE.md` (snapshot + resume point) and the latest
   `SESSION_LOG.md` entry. Treat both as claims, not truth.
2. **Verify** — run the Verification block in `STATE.md` before building on it.
3. **Build** — pure game/domain logic stays importable **without Red installed**
   (the CI's first tier enforces this); the Discord layer is exercised by the
   with-Red tier. Match the structure the `enigmic` cog established.
4. **Test** — `pytest` green in BOTH tiers before shipping. Mutation-test every
   new guard before trusting it: a test that has never been seen to fail is a
   guess about your own code.
5. **Document** — each cog keeps its `README.md` current (commands, gameplay,
   install), and `info.json` honest (requirements, end-user data statement).
6. **Record** — update `STATE.md`, append (never rewrite) to `SESSION_LOG.md`.
7. **Ship** — commit, push a `claude/…` branch, open a PR, **wait for CI to go
   green, then self-merge** (the owner's standing mandate from the CuffBot era:
   "voortaan zelf mergen"). Reset the working branch onto main afterwards.

Session numbering continues the CuffBot relay (S138 was the takeover).

## Repo conventions

- One cog = one top-level directory with `info.json`, importable as a package;
  the repo root `info.json` describes the repo for Red's Downloader.
- Owner installs with: `[p]repo add cuffbotred <url>` →
  `[p]cog install cuffbotred <cog>` → `[p]load <cog>`.
- Never commit tokens or user data. `.gitignore` already covers the usual.
- Deprecation warnings from discord.py/Red are maintenance signals — fix them
  when they appear in OUR code; note upstream ones in `STATE.md`.

## Deep background

The full history of the working method (and 57 hard-won process lessons) lives
in `Brandjuh/CuffBot` → `.claude/skills/run-skill-generator/`. When a process
question comes up, that skill's references are the precedent.
