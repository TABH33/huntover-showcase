import html
import re

LINK = re.compile(r"\[?<?https?://\S+")
TRACKING_PLACEHOLDER = re.compile(r"%%\w+%%")
MARKUP_BLOCK = re.compile(r"<(script|style)\b.*?</\1>", re.DOTALL | re.IGNORECASE)
MARKUP_TAG = re.compile(r"<[^>]+>")
LINE_BREAK_TAG = re.compile(r"<(br|/p|/div|/tr|/h\d)\b[^>]*>", re.IGNORECASE)


def html_to_text(markup: str) -> str:
    without_blocks = MARKUP_BLOCK.sub(" ", markup)
    broken = LINE_BREAK_TAG.sub("\n", without_blocks)
    return html.unescape(MARKUP_TAG.sub(" ", broken))


def clean_text(raw: str, limit: int) -> str:
    text = TRACKING_PLACEHOLDER.sub(" ", LINK.sub(" ", html.unescape(raw)))
    return " ".join(text.split())[:limit]
