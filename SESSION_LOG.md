# CuffBotRed — Session Log

Append-only. Newest entry last. Session numbering continues the
`Brandjuh/CuffBot` relay (S0–S137 live there).

## Session 138 — 2026-08-05

**Goal:** owner — *"https://github.com/Brandjuh/CuffBotRed — Neem de Enigmic cog
over."* Take over the Enigmic cog as maintainer.

**What taking over meant in practice:**

1. **Verified before believing.** Cloned at `6d64ae0` (6 commits, built by a
   prior Claude session). Pure tier: 275 pass + 1 skip (the Discord layer
   without discord.py — by design). Installed `Red-DiscordBot 3.5.24`
   (discord.py 2.7.1) in a venv: **full suite 330 pass**; the cog class loads
   under real Red with 44 registered commands; every file compiles; zero
   TODO/FIXME markers. The cog is genuinely healthy — this is an adoption, not
   a rescue.
2. **Fixed the one real maintenance signal.** Six DeprecationWarnings fired
   from `test_cog_integration.py` reading `TextInput.label` — *despite* the
   test wrapping the read in `simplefilter("ignore", DeprecationWarning)`.
   Probed why rather than assuming: discord.py's `warn_deprecated()` calls
   `simplefilter("always")` itself immediately before warning, so an outer
   ignore-filter is structurally defeated — suppression can never work. Fix:
   read `to_component_dict()["label"]` — the wire payload, which is also the
   truer assertion (it is literally what Discord receives) — and drop the now
   unused `import warnings`. Suite: **330 pass, 0 warnings from our code.**
   (Two remaining warnings under `-W default` come from `aiohttp_json_rpc`,
   a Red transitive dependency — upstream, not ours.)
3. **Established the relay scaffolding**: `CLAUDE.md` (working method, repo
   conventions, pointer to the CuffBot-era skill for precedent), `STATE.md`
   (verification block + verified inventory), this log.

**Context for the record:** this repo supersedes the Node bot. The owner
pivoted to Red-DiscordBot exclusively (recorded in `Brandjuh/CuffBot` S137);
the answer to "what do I build now" arrived as this takeover.

**Handoff:** no scheduled work; see `STATE.md → Resume point`.
