# CuffBotRed

A collection of cogs for [Red-DiscordBot V3](https://github.com/Cog-Creators/Red-DiscordBot).

## Cogs

| Cog | Description |
| --- | --- |
| [Enigmic](enigmic/README.md) | An original murder-mystery deduction puzzle game. Place suspects and a victim on a grid using logical clues to unmask the murderer. |
| [Updater](updater/README.md) | Self-updater for a LOCAL cog-path install: merges to this repository land on the bot by themselves — checked every 15 minutes, compile-gated, atomically swapped, auto-reloaded. |

## Installation

```
[p]load downloader
[p]repo add cuffbotred <repository-url>
[p]cog install cuffbotred enigmic
[p]load enigmic
```

Replace `<repository-url>` with the URL of this repository.

## Development

Tests for the pure game logic run without a Discord connection:

```
pip install pillow pytest
python -m pytest enigmic/tests
```
