"""Validate model-proposed list structure against the original dictation."""
from __future__ import annotations

import re


_MARKER = re.compile(r"^(?P<indent>[ \t]*)(?:[-*•]|\d+[.)])\s+(?P<body>\S.*)$")
_TOKEN = re.compile(r"(?:https?://|www\.)[^\s,;!?]+|[\w]+(?:[.'’/-][\w]+)*(?:\+\+|#)?|[%$€£₹]", re.UNICODE)
_FILLERS = {"um", "uh", "erm"}
_JOINERS = {"and"}
_ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")
_INTRO = re.compile(
    r"^(?P<heading>[^.!?]*?\b(?:need to|want to|have to|going to)\s+\w+|"
    r"[^.!?]*?\b(?:need|want|include|includes|contain|contains|require|requires)|"
    r"(?:bring|pack|buy|use|add|collect|prepare|check|install|review|send|choose|order|list))\s+(?P<items>.+)$",
    re.I,
)


def tokens(text: str) -> list[str]:
    return [word.casefold().replace("’", "'") for word in _TOKEN.findall(text)]


def clear_source_list(source: str) -> str | None:
    """Extract only obvious, punctuated enumerations with a recognizable introduction."""
    sentence = source.strip().rstrip('.')
    if '\n' in sentence or re.search(r'[!?;]|\.\s', sentence):
        return None
    match = _INTRO.fullmatch(sentence)
    if not match:
        return None
    heading, body = match['heading'], match['items']
    if ',' not in body or len(re.findall(r'\band\b', body, flags=re.I)) != 1:
        return None
    first, last = re.split(r',?\s+and\s+', body, maxsplit=1, flags=re.I)
    items = [part.strip() for part in first.split(',')] + [last.strip()]
    if len(items) < 3 or any(not item or len(item.split()) > 12 for item in items):
        return None
    if any(re.search(r'\b(?:or|but|because|then|although|sorry|actually|not)\b', item, re.I) for item in items):
        return None
    return heading + ':\n\n' + '\n'.join(f'{i}. {item[0].upper() + item[1:]}' for i, item in enumerate(items, 1))


def validate_and_number(source: str, proposed: str) -> str:
    """Accept only list formatting that accounts for source words in order.

    Ordinary prose continues through the model's normal cleanup path. List
    boundaries permit removal of explicit sequencing and shared introductions.
    """
    lines = proposed.splitlines()
    markers = [_MARKER.match(line) for line in lines]
    if sum(marker is not None for marker in markers) < 2:
        # The model sometimes leaves even clear enumerations as prose. Recover
        # those directly from the source, without inventing a shared introduction.
        fallback = clear_source_list(source)
        if fallback:
            return fallback
        return proposed

    expected = []
    boundaries = {}
    heading = []
    item_index = 0
    for line, marker in zip(lines, markers):
        if marker:
            if marker['indent']:
                return source  # Nested lists need a different structure validator.
            boundaries[len(expected)] = (heading[:], item_index)
            expected.extend(tokens(marker['body']))
            item_index += 1
        else:
            line_tokens = tokens(line)
            expected.extend(line_tokens)
            if not item_index and line_tokens:
                heading = line_tokens

    original = tokens(source)
    position = 0
    for index, word in enumerate(expected):
        while position < len(original) and original[position] in _FILLERS and original[position] != word:
            position += 1
        if index in boundaries:
            intro, number = boundaries[index]
            if position < len(original) and original[position] in _JOINERS and original[position] != word:
                position += 1
            if number < len(_ORDINALS) and original[position:position + 1] == [_ORDINALS[number]] and word != _ORDINALS[number]:
                position += 1
            # A repeated shared heading or predicate may be removed at an item boundary.
            if number and intro and original[position:position + 1] != [word]:
                for scaffold in (intro, intro[-1:]):
                    end = position + len(scaffold)
                    if original[position:end] == scaffold and original[end:end + 1] == [word]:
                        position = end
                        break
        if position >= len(original) or original[position] != word:
            return source
        position += 1
    if any(word not in _FILLERS for word in original[position:]):
        return source

    output = []
    number = 0
    for line, marker in zip(lines, markers):
        if marker:
            if number == 0 and output and output[-1].strip():
                output[-1] = output[-1].rstrip().rstrip(":.") + ":"
                output.append("")
            number += 1
            output.append(f"{number}. {marker['body']}")
        else:
            if line.strip():
                number = 0
            output.append(line)
    return "\n".join(output)
