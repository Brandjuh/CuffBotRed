"""CuffBotRed self-updater - merges to GitHub land on the bot by themselves.

The cog class is imported lazily inside :func:`setup` so the pure update
mechanics in :mod:`updater.core` stay importable and testable without redbot
or discord installed (the CI's first tier enforces exactly that).
"""


async def setup(bot):
    """Load the Updater cog into Red."""
    from .updater import Updater

    await bot.add_cog(Updater(bot))
