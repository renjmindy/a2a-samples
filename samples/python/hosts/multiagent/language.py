"""Replies are in Traditional Chinese (Taiwan) or English only.

The model is told so, but it sometimes answers a greeting in Simplified Chinese anyway,
so Simplified text is also converted here before anyone sees it.
"""

import logging
import re

from functools import lru_cache

logger = logging.getLogger(__name__)

LANGUAGE_RULE = """Language:
- Reply only in Traditional Chinese (Taiwan usage, 繁體中文) or in English. Never use Simplified Chinese or any other language.
- If the user writes in English, reply in English. Otherwise reply in Traditional Chinese.
- When you pass a request to a remote agent, keep the user's own wording."""

_CJK = re.compile(r'[\u4e00-\u9fff]')
_FILE_NAME = re.compile(r'\.(pdf|docx?|pptx?|xlsx?|txt|md|csv)\b', re.IGNORECASE)


@lru_cache(maxsize=1)
def _converter():
    try:
        from opencc import OpenCC
    except ImportError:  # still deliver the reply
        logger.error('opencc is not installed: Simplified Chinese is not converted')
        return lambda text: text
    # Characters only. 's2twp' also swaps in Taiwan software terms, which breaks
    # maintenance text: 内循环 (coolant loop) became 內迴圈, a programming loop.
    return OpenCC('s2tw').convert


def _has_simplified(text: str) -> bool:
    """True if a character is outside Big5, the Traditional character set."""
    for char in _CJK.findall(text):
        try:
            char.encode('cp950')
        except UnicodeEncodeError:
            return True
    return False


def to_traditional(text: str) -> str:
    """The text with its Simplified lines converted.

    Lines already in Traditional Chinese or English are untouched, and so are lines
    that name a file: a converted name would no longer match the document.
    """
    return ''.join(
        _converter()(line)
        if _has_simplified(line) and not _FILE_NAME.search(line)
        else line
        for line in text.splitlines(keepends=True)
    )
