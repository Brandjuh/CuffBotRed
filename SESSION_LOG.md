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

## Session 139 — 2026-08-05

**Goal:** owner — *"Zorg ervoor dat ik alleen hoef te laden."* Make installation
frictionless: no branch arguments, no Settings visits.

**The friction was the default branch.** GitHub still has the first PR's
working branch (`claude/enigmic-discord-cog-idc43t`) as the repository default,
and Red's Downloader clones the default branch — so a bare `[p]repo add` would
have installed pre-takeover code forever. No session tool can change repository
settings (verified against the toolset), so the branch was made IRRELEVANT
instead of flipped: (1) fast-forwarded it to main's head (clean ff — the old
head is an ancestor of main), and (2) added
`.github/workflows/mirror-default.yml`, which force-pushes main onto the legacy
branch on every merge. Both refs verified identical via `ls-remote`. The
workflow's own header documents its removal condition: delete it (and the
branch) the moment the owner flips the default to `main` in Settings.

**Result — the owner's one-time setup, no branch argument needed:**
`[p]load downloader` → `[p]repo add cuffbotred <url>` →
`[p]cog install cuffbotred enigmic` → `[p]load enigmic`. Loading persists
across restarts (Red remembers loaded cogs); Pillow auto-installs via
`info.json` requirements; future work arrives with `[p]cog update`.

**Handoff:** no scheduled work. When the owner flips the default branch, remove
the mirror per STATE.md.

## Session 140 — 2026-08-05

**Goal:** owner clarified the S138 request — *"Ik vroeg om de cog lokaal te
downloaden zodat die in cogs staat, ik wil geen repo added."* The intended
deployment is a LOCAL cog via `[p]addpath`, not the Downloader.

**Delivered:** a runtime-only zip of `enigmic/` (16 files, tests and caches
stripped, verified by script) handed to the owner in chat, plus both install
routes (unzip-anywhere + a headless one-liner pulling the GitHub archive) and
the Pillow note (`[p]pipinstall pillow` — the local route loses the
Downloader's auto-install of `info.json` requirements).

**Recorded for every future session (STATE.md):** merges do NOT reach the bot
by themselves on this route — each shipped change ends with handing the owner
a fresh folder + `[p]reload enigmic`. The S139 mirror workflow stays (harmless,
and still correct if the Downloader route is ever used), but it no longer
carries the update path.

**Handoff:** no scheduled work.
