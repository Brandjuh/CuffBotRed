# CuffBotRed — Project State

> Written by the latest session. Claims, not truth — run the Verification block
> before building on anything here.

**Last updated:** Session 142 · 2026-08-05
**Phase:** Two cogs: `enigmic` (the game) and `updater` (S141 — merges land on the
bot by themselves; the owner's local-path install self-updates every 15 minutes).
S142 runs ON the bot machine itself (`~/redcogs` is now a git checkout) — see
"Environment facts" and "Open problems".

## Verification block — run before trusting the rest

| Check | Command | Expected |
|---|---|---|
| History matches the log | `git log --oneline -5` | Matches latest `SESSION_LOG.md` entries |
| Pure tier (no Red) | `python -m venv venv && venv/bin/pip install pytest pillow && venv/bin/python -m pytest -q` | 289 pass (275 enigmic + 14 updater core), skips = the Discord layers |
| Full tier (with Red) | `venv/bin/pip install "Red-DiscordBot>=3.5.0" && venv/bin/python -m pytest -q` | **353 pass** (330 enigmic + 23 updater), 0 warnings from our code |
| Cog loads | `venv/bin/python -c "from enigmic.enigmic import Enigmic; print(len(Enigmic.__cog_commands__))"` | `44` |
| CI | `.github/workflows/tests.yml` | Two tiers: pure (3.10/3.11/3.12, asserts Red absent) + with-Red (3.11) |

## What exists (verified S138 · 2026-08-05)

- **Cog `enigmic`** — an original murder-mystery deduction puzzle (~6,200 lines
  source, ~2,500 lines tests). Grid placement game: one character per row and
  column, walkable cells only, clue satisfaction; the murderer is the lone
  suspect sharing the victim's room. Eight solver-validated bundled cases, a
  daily case, solver-powered hints (eliminate → forced placement → reveal),
  statistics, leaderboards, admin-importable custom cases, Pillow-rendered
  boards. 44 commands under `[p]enigmic` (aliases `enigma`, `crimepuzzle`;
  the `detective` alias was DROPPED in S142 — it collided with another
  command on the owner's bot) + `[p]enigmicset` admin group. Requires
  Red ≥ 3.5.0, Python ≥ 3.10, Pillow.
- Built by a prior Claude session in 6 commits (API review + runtime audit
  included); taken over in S138 with the full suite verified under real
  redbot 3.5.24 / discord.py 2.7.1.

## Environment facts

- Verified in the takeover container: Python 3.11.15; `pip install
  Red-DiscordBot` works through the proxy; full suite runs in ~5 s.
- **S142 ran on the bot machine itself** (Raspberry Pi, Python 3.11.2,
  `~/redcogs`). `~/redcogs` is now a full git checkout of this repo (S142
  replaced the loose S140-style folder copy), so the working tree doubles as
  the deployed cog path. The venv lives at `~/redcogs/venv` (gitignored).
  **This machine has NO GitHub push credentials** — no `gh`, no PAT, no SSH
  key. Sessions here can commit locally but cannot push; shipping needs the
  owner to add credentials or push from elsewhere.
- discord.py 2.7 deprecates the `TextInput.label` accessor. Its
  `warn_deprecated()` sets `simplefilter("always")` itself right before
  warning, so an outer "ignore" filter can NEVER suppress it — read
  `to_component_dict()` (the wire payload) instead of the accessor. (S138,
  fixed in `test_cog_integration.py`.)
- The owner's live bot is a Red instance on their machine; this repo reaches it
  via `[p]repo add` + `[p]cog update`. There is no self-update chain to
  maintain here — Red's Downloader IS the update chain.

## How updates reach the bot (S141) — the `updater` cog

The S140 consequence ("merges do not reach the bot by themselves") is CLOSED:
the `updater` cog checks GitHub every 15 minutes, downloads new commits (the
exact sha, never a moving branch), byte-compiles as a gate, swaps atomically
with restorable backups, reloads managed cogs (itself LAST, detached — a
self-reload tears down the cog and cancels the loop task, so it fires only
after the sha is stored and the result recorded), and announces in the
configured channel. A refused update keeps the old code and is retried next
tick because the sha is only stored after a successful swap. Owner surface:
`[p]cogupdater status/check/channel/interval/enable`. Shipping a change now
ends at MERGE — nothing to hand the owner.

## How the owner deploys (S140, superseded by S141 for updates) — LOCAL cog, not the Downloader

The owner installs Enigmic as a **local cog**: the `enigmic/` folder copied into
a cog directory on the bot machine, registered once with `[p]addpath`, loaded
with `[p]load enigmic`. The Downloader/`[p]repo add` route is explicitly NOT
used ("ik wil geen repo added"). Consequence every future session must know:
**merges to this repo do NOT reach the bot by themselves.** After shipping a
change, hand the owner a fresh copy of the folder (zip of `enigmic/` minus
`tests/`, or the one-liner below) and `[p]reload enigmic`:

```
cd ~/redcogs && curl -L -o cbr.zip https://github.com/Brandjuh/CuffBotRed/archive/refs/heads/main.zip \
  && unzip -q cbr.zip 'CuffBotRed-main/enigmic/*' && rm -rf enigmic \
  && mv CuffBotRed-main/enigmic . && rm -rf CuffBotRed-main cbr.zip
```

Pillow must exist in Red's own environment (`[p]pipinstall pillow`, or pip in
the venv) — the Downloader would have auto-installed it; the local route does
not.

## ⚠️ The default-branch mirror (S139) — remove when Settings are fixed

GitHub's DEFAULT branch for this repo is still `claude/enigmic-discord-cog-idc43t`
(the very first PR's working branch). Red's Downloader installs from the default
branch, and the session tooling cannot change repository settings — so
`.github/workflows/mirror-default.yml` force-pushes main onto that branch on
every merge, keeping the two refs identical. The moment the owner flips the
default branch to `main` (Settings → General → Default branch), DELETE the
workflow and the legacy branch — the mirror would otherwise recreate it.

## Open problems / blockers

- **S142's commit is LOCAL-ONLY** (branch `claude/s142-drop-detective-alias`
  on the bot machine): the `detective` alias was removed because it collides
  with another command on the owner's bot. ⚠️ If the `updater` cog is loaded,
  its 15-minute converge-onto-main WILL revert the local file change until
  this commit reaches GitHub main. Ship it as soon as push access exists
  (owner adds a PAT/SSH key/`gh auth`, or pushes from another machine), then
  PR → CI green → merge per the standing mandate. The owner's queued feature wishes from the CuffBot era (steal
  rework, chat-kill announcement, US timezone aliases) are suspended pending
  their re-statement as Red-cog work — do not resurrect them unasked.

## Resume point

Ship the S142 local commit (see "Open problems") the moment push access
exists. Otherwise no scheduled work. Next session: take the owner's next request; otherwise
verify this block and say so. When adding a SECOND cog, mirror enigmic's
structure (pure logic importable without Red; two-tier tests; README per cog;
repo-root README table updated).
