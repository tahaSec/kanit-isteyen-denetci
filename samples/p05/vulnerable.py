from html import escape
from urllib.parse import urlsplit

MAX_URL_LENGTH = 300


def website_link(url: str) -> str:
    url = url.strip()
    if not url or len(url) > MAX_URL_LENGTH:
        return ""
    try:
        parts = urlsplit(url)
    except ValueError:
        return ""
    if not parts.scheme:
        return ""
    safe = escape(url, quote=True)
    return f'<a href="{safe}" rel="nofollow noopener">{safe}</a>'


def render_profile(profile: dict) -> str:
    name = escape(profile["name"])
    bio = escape(profile["bio"])
    link = website_link(profile.get("website", ""))
    return f"<section><h1>{name}</h1><p>{bio}</p>{link}</section>"
