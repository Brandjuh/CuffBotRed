# Updater

The CuffBotRed self-updater: **merges to GitHub land on the bot by
themselves** — no `[p]repo add`, no `[p]cog update`, no shell access.

Every `interval` minutes (default 15) the cog asks GitHub for the head of
`Brandjuh/CuffBotRed@main`. On a new commit it:

1. downloads the archive of **that exact commit** (never a moving branch);
2. stages the managed packages (`enigmic`, `updater`) next to the live ones;
3. **byte-compiles** the staged code — a syntax error refuses the update and
   keeps the old code running;
4. best-effort installs any `info.json` requirements with pip (failures are
   reported, never fatal);
5. swaps each package in with a restorable backup (same-filesystem atomic
   renames; a half-failed swap restores everything);
6. reloads the managed cogs that are loaded — **itself last, detached**, so
   the running update never pulls its own code out from under itself;
7. announces the result in the configured channel (nobody is pinged).

## One-time setup

The cog lives in the same local cog directory as the others (`[p]addpath`
already done for Enigmic):

```
[p]load updater
[p]cogupdater channel #your-log-channel   (optional but recommended)
[p]cogupdater status
```

On its first tick (2 minutes after load) it converges the directory on the
current `main` — so even if the hand-delivered zip was older, the bot heals
itself.

## Commands (bot owner only)

| Command | Does |
|---|---|
| `[p]cogupdater status` | Installed commit, last check + result, settings |
| `[p]cogupdater check` | Check GitHub right now |
| `[p]cogupdater channel [#channel]` | Announcements on/off |
| `[p]cogupdater interval <minutes>` | Check cadence (minimum 5) |
| `[p]cogupdater enable <true/false>` | Pause/resume automatic checks |

## Design notes

Inherited from the CuffBot era's updater rebuild: count what must exist for
the mechanism to work (here: exactly one thing — HTTPS to GitHub); gate
before swap; every swap reversible; and the self-repairing system must never
need itself to be working in order to be repaired — a failed self-reload
leaves the OLD updater running until the next tick.
