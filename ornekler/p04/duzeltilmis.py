from datetime import datetime
from html import escape


def format_date(ts: int) -> str:
    return datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M")


def render_comment(comment: dict) -> str:
    author = escape(comment["author"])
    body = escape(comment["body"]).replace("\n", "<br>")
    return (
        '<article class="comment">'
        f"<header><strong>{author}</strong> "
        f"<time>{format_date(comment['created_at'])}</time></header>"
        f"<p>{body}</p>"
        "</article>"
    )


def render_comments(comments: list[dict]) -> str:
    if not comments:
        return "<p>No comments yet.</p>"
    return "\n".join(render_comment(c) for c in comments)
