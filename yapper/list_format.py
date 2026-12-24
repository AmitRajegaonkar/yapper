"""Validate model-proposed list structure against the original dictation."""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from functools import lru_cache


_MARKER = re.compile(r"^(?P<indent>[ \t]*)(?:[-*•]|\d+[.)])\s+(?P<body>\S.*)$")
_TOKEN = re.compile(r"(?:https?://|www\.)[^\s,;!?]+|[\w]+(?:[.'’/-][\w]+)*(?:\+\+|#)?|[%$€£₹]", re.UNICODE)
_FILLERS = {"um", "uh", "erm"}
_JOINERS = {"and"}
_ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth")


def tokens(text: str) -> list[str]:
    return [word.casefold().replace("’", "'") for word in _TOKEN.findall(text)]


_CONTRACTIONS = {"can't": "can not", "cannot": "can not", "won't": "will not",
                 "i'm": "i am", "it's": "it is", "that's": "that is", "there's": "there is",
                 "gonna": "going to", "wanna": "want to", "gotta": "got to"}
_NEGATION = {"not", "never", "no", "neither", "nor", "without"}
_PROTECTED = re.compile(r"`[^`\n]+`|\b[A-Z]{2,}[A-Z0-9]*\b|\b\w+(?:\+\+|#)|https?://[^\s]+|\b[\w-]+\.[\w-]+\b")
_REPAIR_WORDS = re.compile(r"\b(?:sorry|actually|I mean|I meant|make that|scratch that|correction|instead)\b", re.I)


def _comparison_words(text: str) -> list[str]:
    from .developer import NUMBER_PATTERN, number
    text = text.lower().replace('’', "'")
    text = re.sub(r"\b(?:" + "|".join(map(re.escape, _CONTRACTIONS)) + r")\b",
                  lambda match: _CONTRACTIONS[match.group()], text)
    text = re.sub(r"\b(\w+)n't\b", r"\1 not", text)
    text = re.sub(r"\b(\w+)'(re|ve|ll)\b", lambda match: match[1] + ' ' + {'re': 'are', 've': 'have', 'll': 'will'}[match[2]], text)
    text = re.sub(NUMBER_PATTERN, lambda match: number(match.group()) or match.group(), text, flags=re.I)
    return [word for word in tokens(text) if word not in _FILLERS | {'hmm', 'uhh', 'umm', 'er'}]


def preserve_prose(source: str, proposed: str) -> str:
    """Reject suspicious normalization while allowing contractions and filler removal."""
    original, edited = _comparison_words(source), _comparison_words(proposed)
    if not original:
        return proposed if not edited else source
    if not edited:
        return source
    repairs = bool(_REPAIR_WORDS.search(source))
    # Numeric values and negation must be preserved, unless an explicit repair
    # removes a previously spoken value. Never accept a newly invented value.
    for guard, allow_repair in ((lambda word: bool(re.search(r'\d', word)), True),
                                (lambda word: word in _NEGATION, False)):
        before, after = [w for w in original if guard(w)], [w for w in edited if guard(w)]
        if before != after:
            remaining = iter(before)
            if not repairs or not allow_repair or not all(any(w == value for w in remaining) for value in after):
                return source
    if any(literal.casefold() not in proposed.casefold() for literal in _PROTECTED.findall(source)):
        return source
    matcher = SequenceMatcher(None, original, edited, autojunk=False)
    if matcher.ratio() < (0.55 if repairs else 0.78):
        return source
    return proposed


@lru_cache(maxsize=1)
def _english_parser():
    import spacy
    return spacy.load("en_core_web_sm", exclude=["ner", "lemmatizer"])


def grammatical_list(text: str) -> str | None:
    """Format a coordinated enumeration using grammatical dependencies."""
    if ',' not in text or '\n' in text or text.rstrip().endswith('?') or any(
        quote in text for quote in ('"', '“', '”')
    ):
        return None
    try:
        doc = _english_parser()(text)
    except (ImportError, OSError):
        return None
    sentences = list(doc.sents)
    if len(sentences) != 1:
        return None
    for head in doc:
        if head.dep_ == 'conj' or head.pos_ not in ('NOUN', 'PROPN', 'ADJ', 'NUM'):
            continue
        items = sorted([head, *head.conjuncts], key=lambda token: token.i)
        # The parser sometimes attaches the first noun phrase to the shared
        # governing verb separately, especially with technical names/numbers.
        if len(items) == 2:
            candidates = head.head.children if head.head != head else doc[:head.i]
            siblings = [t for t in candidates if t.i < head.i and
                        t.pos_ == head.pos_ and t.dep_ != 'conj' and
                        any(token.text == ',' for token in doc[t.i:head.i])]
            if siblings:
                items.insert(0, siblings[-1])
        if len(items) < 3:
            continue
        item_ids = {item.i for item in items}
        spans = []
        for item in items:
            members = []
            stack = [item]
            while stack:
                token = stack.pop()
                members.append(token)
                stack.extend(child for child in token.children
                             if child.i not in item_ids and child.dep_ not in ('cc', 'punct')
                             and not any(member.i in item_ids - {item.i} for member in child.subtree))
            start, end = min(t.i for t in members), max(t.i for t in members) + 1
            spans.append(doc[start:end])
        if not all(spans[i].end <= spans[i + 1].start for i in range(len(spans) - 1)):
            continue
        gaps = [doc[a.end:b.start] for a, b in zip(spans, spans[1:])]
        if not all(gap and all(t.text == ',' or
                               (t.pos_ == 'CCONJ' and t.lower_ in _JOINERS)
                               for t in gap) for gap in gaps):
            continue
        if not any(any(t.pos_ == 'CCONJ' for t in gap) for gap in gaps):
            continue
        if any(not t.is_punct for t in doc[spans[-1].end:]):
            continue
        heading = doc[:spans[0].start].text.rstrip(' ,:')
        if not heading:
            continue
        # Use the exact source spans so technical terms and quantities survive.
        return heading + ':\n\n' + '\n'.join(
            f'{i}. {span.text[0].upper() + span.text[1:]}' for i, span in enumerate(spans, 1)
        )
    return None


def validate_and_number(source: str, proposed: str) -> str:
    """Accept only list formatting that accounts for source words in order.

    Ordinary prose continues through the model's normal cleanup path. List
    boundaries permit removal of explicit sequencing and shared introductions.
    """
    lines = proposed.splitlines()
    markers = [_MARKER.match(line) for line in lines]
    if sum(marker is not None for marker in markers) < 2:
        # S1-mini may leave an enumeration in prose. Use grammatical coordination
        # rather than guessing a heading from particular words or phrases.
        candidate = proposed if tokens(source) == tokens(proposed) else source
        fallback = grammatical_list(candidate)
        if fallback:
            return fallback
        # A long dictation can contain both prose and one or more clear lists.
        if ',' in candidate and '\n' not in candidate:
            try:
                sentences = list(_english_parser()(candidate).sents)
            except (ImportError, OSError):
                sentences = []
            if len(sentences) > 1:
                formatted = [grammatical_list(sentence.text) for sentence in sentences]
                if any(formatted):
                    pieces = []
                    for sentence, result in zip(sentences, formatted):
                        if result:
                            pieces.append('\n\n' + result + '\n\n')
                        else:
                            pieces.append(sentence.text + ' ')
                    return ''.join(pieces).strip()
        return preserve_prose(source, proposed)

    expected = []
    boundaries = {}
    heading = []
    item_index = 0
    for line, marker in zip(lines, markers):
        if marker:
            if marker['indent']:
                return source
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
