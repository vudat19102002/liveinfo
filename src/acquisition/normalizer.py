from __future__ import annotations

import re

from lxml import etree
from lxml import html as lxml_html

_NON_CONTENT_TAGS = {
    "canvas",
    "head",
    "noscript",
    "script",
    "style",
    "svg",
    "template",
}

_PREFERRED_CONTAINER_TAGS = {
    "article": 50,
    "main": 40,
}

_PREFERRED_CONTAINER_CLASSES = {
    "article-body": 45,
    "article-content": 45,
    "content": 15,
    "entry-content": 45,
    "post-body": 45,
    "post-content": 45,
}

_BLOCK_TAGS = {
    "blockquote",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "p",
    "pre",
}


def _strip_non_content_nodes(root) -> None:
    for node in list(root.iter()):
        tag = getattr(node, "tag", None)
        if isinstance(tag, str) and tag.lower() in _NON_CONTENT_TAGS:
            parent = node.getparent()
            if parent is not None:
                parent.remove(node)


def _collapse_text(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def _fallback_normalize_text(candidate: str) -> str:
    text = candidate
    for tag in ("head", "style", "script", "noscript", "template", "svg", "canvas"):
        text = re.sub(rf"<{tag}\b[^>]*>.*?(</{tag}\s*>|$)", " ", text, flags=re.IGNORECASE | re.DOTALL)
    text = re.sub(r"<[^>]+>", " ", text)
    return _collapse_text(text)


def _collect_block_text(node) -> list[str]:
    lines: list[str] = []
    tag = getattr(node, "tag", None)
    if isinstance(tag, str) and tag.lower() in _NON_CONTENT_TAGS:
        return lines
    if isinstance(tag, str) and tag.lower() in _BLOCK_TAGS:
        text = _collapse_text(node.text_content())
        if text:
            lines.append(text)
        return lines

    for child in getattr(node, "iterchildren", lambda: [])():
        lines.extend(_collect_block_text(child))
    if lines:
        return lines

    if isinstance(tag, str) and tag.lower() not in {"html", "body"}:
        text = _collapse_text(node.text_content())
        if text:
            return [text]

    return lines


def _matches_container_hint(value: str, hint: str) -> bool:
    return re.search(rf"(?:^|[\s_-]){re.escape(hint)}(?:$|[\s_-])", value.lower()) is not None


def _score_content_candidate(node) -> int:
    tag = getattr(node, "tag", None)
    if not isinstance(tag, str):
        return 0

    score = _PREFERRED_CONTAINER_TAGS.get(tag.lower(), 0)
    attributes = " ".join(str(node.get(name, "")) for name in ("id", "class")).strip()
    if not attributes:
        return score

    normalized = attributes.lower()
    for hint, hint_score in _PREFERRED_CONTAINER_CLASSES.items():
        if _matches_container_hint(normalized, hint):
            score = max(score, hint_score)

    return score


def _content_candidate_key(node) -> tuple[int, int, int]:
    text = _collapse_text(node.text_content())
    depth = sum(1 for _ in node.iterancestors())
    return _score_content_candidate(node), len(text), depth


def _select_content_root(root):
    tag = getattr(root, "tag", None)
    if not isinstance(tag, str):
        return root

    search_root = root
    if tag.lower() == "html":
        body = root.find(".//body")
        if body is not None:
            search_root = body

    candidates = []
    if _score_content_candidate(search_root):
        candidates.append((*_content_candidate_key(search_root), search_root))

    for node in search_root.iterdescendants():
        score = _score_content_candidate(node)
        if score:
            candidates.append((*_content_candidate_key(node), node))

    if not candidates:
        return search_root

    best_score, _, _, best_node = max(candidates, key=lambda item: (item[0], item[1], item[2]))
    if best_score < 15:
        return search_root
    return best_node


def normalize_html_to_text(raw_html: str | None) -> str:
    if not raw_html:
        return ""

    candidate = raw_html.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    try:
        root = lxml_html.fromstring(candidate)
    except (TypeError, ValueError, etree.ParserError, etree.XMLSyntaxError):
        return _fallback_normalize_text(candidate)

    tag = getattr(root, "tag", None)
    if isinstance(tag, str) and tag.lower() in _NON_CONTENT_TAGS:
        return ""

    _strip_non_content_nodes(root)
    content_root = _select_content_root(root)

    lines = _collect_block_text(content_root)
    if not lines:
        lines = [_collapse_text(content_root.text_content())]

    text = "\n".join(line for line in lines if line)
    if text:
        return text
    return _fallback_normalize_text(candidate)
