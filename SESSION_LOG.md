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

## Session 141 — 2026-08-05

**Goal:** owner — *"Ik wil de route dat jij hem er gewoon zelf opzet. Zoals je
de rest ook hebt gedaan."* The CuffBot-era experience: merges land on the bot
by themselves.

**Built: the `updater` cog** — the Red-flavoured rebuild of the old bot's
S127 updater, shaped for the owner's LOCAL cog-path install (no Downloader,
no repo add). Pure mechanics in `updater/core.py` (stdlib only): GitHub-shaped
archive extraction restricted to managed packages with loud rejection of
traversal/absolute/symlink members, a byte-compile gate, same-filesystem
atomic swaps with restorable backups, and batch restore when a later swap
fails. The cog (`updater/updater.py`): 15-minute tick (first after 2 minutes,
which also CONVERGES a hand-delivered zip onto main), exact-sha archive
downloads, best-effort pip for `info.json` requirements (reported, never
fatal), reload of loaded managed cogs, announcements with no pings, and an
owner group `[p]cogupdater` (status/check/channel/interval/enable).

**The design flaw the tests caught before it shipped:** the self-reload was
scheduled inside the apply step, and every later `await` could hand the loop
to it — in real Red the self-unload cancels the updater's own task, so the
update could die before storing the sha. Restructured: swap → store sha →
reload others → announce → record → THEN schedule the detached self-reload,
with a test pinning that nothing self-reloads before `check_once` returns.

**Verification:** pure tier 289, full tier **353 pass**; **9/9 mutations
killed** (compile gate off, traversal tolerated, swap without restore,
refused-update-stores-sha, in-band self-reload, missing package skipped,
restore skipped, reload failure swallowed, empty-sha trigger). CI now runs
the whole repo (`python -m pytest`) in both tiers instead of enigmic only.

**Handoff:** after THIS PR merges, the delivery loop is closed end to end:
merge → ≤15 min → bot updated and reloaded. The owner performs one last
manual delivery (the zip now includes `updater/`) and never again.

## Session 142 — 2026-08-05

**Goal:** owner — *"Neem de Enigmic cog over, en plaats hem lokaal. De alias
Detective is al in gebruik, fix dat."* First session running ON the bot
machine itself (`~/redcogs` on the owner's Raspberry Pi).

**Placed locally as a git checkout, not a folder copy.** `~/redcogs` already
held loose copies of `enigmic/` and `updater/`; verified them byte-identical
to origin/main, then attached the real repo (`.git` moved in, tracked files
restored, `main` checked out). The working tree now doubles as the deployed
cog path — and future sessions on this machine have full history and the
relay files.

**The alias fix:** dropped `detective` from the `[p]enigmic` hybrid group's
aliases (`enigmic.py`) — it collided with a command already on the owner's
bot. Kept `enigma` and `crimepuzzle`; deliberately did NOT invent a
replacement alias (it could collide just as invisibly). README updated.

**Verification on the Pi:** pure tier 289 pass; with Red installed **353
pass**; cog loads with 44 commands — all matching STATE.md's expected values.

**The blocker that resolved mid-session — push access.** At first this
machine had no `gh`, no PAT, no SSH key (probed all three), so the fix was
committed locally with a recorded warning that the `updater` cog's
converge-onto-main would keep reverting it. Then the owner said *"Installeer
GH en push het"*: `gh` 2.23 installed via apt, owner authenticated in-session
(`gh auth login`, logged in as Brandjuh), `gh auth setup-git` wired in.
Pushed the branch, opened PR #6, CI green in both tiers, self-merged
(`99ba120`), fast-forwarded local `main`. The bot machine can now run the
full ship ritual itself.

**Handoff:** no scheduled work.

## Session 143 — 2026-08-06

**Goal:** owner — *"Enigmic ziet er een beetje saai uit. Objects worden als
object getypt, waarom niet een zelf gemaakt grafisch icoontje?"* Replace the
lettered object chips with drawn pictograms.

**Delivered — `enigmic/icons.py`:** 20 hand-drawn line-art pictograms
(table, clock, telescope, piano, fireplace, crate, chest, armor, rack, wine
rack, globe, kettle, bust, painting, podium, font, spotlight, trophy, press,
cake) painted with Pillow primitives in unit coordinates, so one painter
serves both the board (blocking objects centered at 60% of the cell,
walkable ones tucked bottom-right at 34%) and the legend (20 px). Matching
is keyword-based on `f"{id} {name}"`, first match wins, the specific before
the generic ("crated painting" → painting, not crate). The legend's
"Objects:" text line became graphical rows: pictogram + name, wrapped to the
board width. **Fallback preserved:** an unmatched custom object keeps the
classic symbol chip (board and legend), so exotic cases cannot break.

**Why the wine rack got its own icon:** ski rack and wine rack both mapped
to the generic lattice and appear TOGETHER on hard_case_01 — clues reference
objects by name, so two identical icons on one board would be ambiguous.
Wine rack now renders shelves with bottles seen end-on.

**Verification:** all 8 bundled boards rendered and visually inspected
(three of them read back as images in-session); every bundled object
resolves to a pictogram (pinned by test); 46 new tests in
`test_icons.py` (matcher order, case-insensitivity, painter registry
completeness, every painter leaves a mark at 64 px AND 20 px, unknown kind
raises). Full tier on the Pi: 399 collected for enigmic+updater, enigmic
376/376 green.

**Recorded, not caused by S143:** `updater/tests/test_cog.py` is
order-sensitive on the Pi — 1–2 failures in a full-repo run that pass in
isolation and vary between runs; reproduced on clean main before my change.
See STATE.md → Open problems.

**Handoff:** none beyond the open problem above.
