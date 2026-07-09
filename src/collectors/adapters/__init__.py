from src.collectors.adapters.bluesky import collect as collect_bluesky
from src.collectors.adapters.newdatas import collect as collect_newdatas
from src.collectors.adapters.rss import collect as collect_rss
from src.collectors.adapters.twitter import collect as collect_twitter

__all__ = [
    "collect_bluesky",
    "collect_newdatas",
    "collect_rss",
    "collect_twitter",
]
