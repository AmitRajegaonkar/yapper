"""Conservative, configurable formatting for developer dictation."""
from __future__ import annotations

import os
import re
import time
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path


DEFAULT_TERMS = {
    "SLI": ["s l i"], "SLO": ["s l o"], "SLA": ["s l a"],
    "API": ["a p i"], "CLI": ["c l i"], "SDK": ["s d k"],
    "URL": ["u r l"], "JSON": ["j s o n"], "SQL": ["s q l"],
    "GGUF": ["g g u f"], "CPU": ["c p u"], "GPU": ["g p u"],
    "HTML": ["h t m l"], "CSS": ["c s s"], "HTTP": ["h t t p"],
    "HTTPS": ["h t t p s"], "UI": ["u i"], "UX": ["u x"],
    "C++": ["c plus plus"], "C#": ["c sharp"], "GitHub": ["git hub"],
    "TypeScript": ["type script"], "JavaScript": ["java script"],
    "ONNX": ["o n n x"], "PostgreSQL": ["postgre s q l"],
    "SQLite": ["s q lite"], "Node.js": ["node dot j s"],
    "Python": [], "Docker": [], "Kubernetes": [],
    "WebSocket": ["web socket"], "Vulkan": [], "CUDA": [],
}

UNITS = {"pixel": "px", "pixels": "px", "millisecond": "ms", "milliseconds": "ms",
         "kilobyte": "KB", "kilobytes": "KB", "megabyte": "MB", "megabytes": "MB",
         "gigabyte": "GB", "gigabytes": "GB", "percent": "%",
         "rem": "rem", "rems": "rem"}
SMALL = dict(zip("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), range(20)))
TENS = dict(zip("twenty thirty forty fifty sixty seventy eighty ninety".split(), range(20, 100, 10)))
SCALES = {"thousand": 1000, "million": 1000000, "billion": 1000000000}
NUMBER_WORDS = set(SMALL) | set(TENS) | set(SCALES) | {"hundred", "and", "point", "minus", "negative"}
NUMBER_PATTERN = r"(?<![\w.])(?:(?:(?:minus|negative)\s+)?[+-]?\d+(?:\.\d+)?|(?:" + "|".join(sorted(NUMBER_WORDS - {"and"}, key=len, reverse=True)) + r")(?:[ -]+(?:" + "|".join(sorted(NUMBER_WORDS, key=len, reverse=True)) + r"))*)"
QUANTITY = re.compile(NUMBER_PATTERN + r"\s+(" + "|".join(map(re.escape, sorted(UNITS, key=len, reverse=True))) + r")(?!\w)", re.I)
FORMATTED_QUANTITY = re.compile(r"(?<![\w.])[+-]?\d+(?:\.\d+)?(?:" + "|".join(map(re.escape, sorted(set(UNITS.values()), key=len, reverse=True))) + r")(?!\w)")


def number(text: str) -> str | None:
    text = re.sub(r"^(?:minus|negative)\s+(?=\d)", "-", text, flags=re.I)
    if re.fullmatch(r"[+-]?\d+(?:\.\d+)?", text):
        return text
    words = re.split(r"[ -]+", text.lower())
    sign = ""
    if words[0] in ("minus", "negative"):
        sign, words = "-", words[1:]
    if not words or words[-1] == "and":
        return None
    fraction = ""
    if "point" in words:
        at = words.index("point")
        decimals = words[at + 1:]
        if not decimals or any(w not in SMALL or SMALL[w] > 9 for w in decimals):
            return None
        fraction = "." + "".join(str(SMALL[w]) for w in decimals)
        words = words[:at]
    total = group = 0
    previous = ""
    last_scale = float("inf")
    for word in words:
        if word == "and":
            if previous not in {"hundred", *SCALES}:
                return None
        elif word in SMALL or word in TENS:
            if previous in SMALL or previous in TENS and (word not in SMALL or not 0 < SMALL[word] < 10):
                return None
            group += SMALL[word] if word in SMALL else TENS[word]
        elif word == "hundred":
            if not 1 <= group <= 9 or previous not in SMALL:
                return None
            group *= 100
        elif word in SCALES:
            if not group or SCALES[word] >= last_scale:
                return None
            last_scale = SCALES[word]
            total += group * last_scale
            group = 0
        else:
            return None
        previous = word
    if not words and not fraction:
        return None
    return sign + str(total + group) + fraction


def normalize_pack(pack):
    if not isinstance(pack, dict) or len(pack) > 500:
        raise ValueError("Use a JSON object with up to 500 technical terms")
    for term, aliases in pack.items():
        if not isinstance(term, str) or not 0 < len(term.strip()) <= 100 or not isinstance(aliases, list) or len(aliases) > 20 or any(not isinstance(alias, str) or not 0 < len(alias.strip()) <= 100 for alias in aliases):
            raise ValueError("Each term needs a list of spoken aliases")
    return {term.strip(): [alias.strip() for alias in aliases] for term, aliases in pack.items()}


@lru_cache(maxsize=8)
def term_pattern(items):
    variants = defaultdict(set)
    for term, aliases in items:
        for alias in (term, *aliases):
            variants[alias.casefold()].add(term)
    mapping = {alias: next(iter(terms)) for alias, terms in variants.items() if len(terms) == 1}
    pattern = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, sorted(mapping, key=len, reverse=True))) + r")(?!\w)", re.I) if mapping else None
    return pattern, mapping


def _tokens(value):
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", value)
    return tuple(re.findall(r"[a-z0-9]+", value.lower()))


SKIP_DIRS = {"node_modules", "build", "dist", "venv", "__pycache__", "vendor", "target", "graphify-out"}


@lru_cache(maxsize=4)
def workspace_index(root, refresh_bucket):
    aliases = defaultdict(set)
    count = 0
    for folder, dirs, files in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d.lower() not in SKIP_DIRS and not Path(folder, d).is_symlink())
        for name in sorted(files):
            path = Path(folder, name)
            if name.startswith(".") or path.is_symlink():
                continue
            relative = path.relative_to(root).as_posix()
            for alias in {_tokens(name), _tokens(path.stem), _tokens(relative), _tokens(str(Path(relative).with_suffix("")))}:
                if alias:
                    aliases[alias].add(relative)
            count += 1
            if count >= 20000:
                # A partial index cannot establish uniqueness.
                return {}
    return dict(aliases)


FILE_CUE = re.compile(r"\b(?:tag|reference|open|read|edit|update|change|inspect)\s+(?:the\s+)?file\s+|\bfile\s+", re.I)
FOLDER_CUE = re.compile(r"^\s+(?:inside|in|from)\s+(?:the\s+)?([\w./ -]+)", re.I)
FOLDER_MENTION = re.compile(r"\b(?:in|inside)\s+(?:the\s+)?([\w./ -]+?)\s+(?:we have|there is|there are|you can find)\s+", re.I)


def resolve_files(text, root):
    if not root or not (FILE_CUE.search(text) or FOLDER_MENTION.search(text)) or not Path(root).is_dir():
        return text
    index = workspace_index(str(Path(root).resolve()), int(time.monotonic() // 15))
    words = list(re.finditer(r"[\w.\-/]+", text))
    edits = []
    for cue in FILE_CUE.finditer(text):
        following = [w for w in words if w.start() >= cue.end()][:12]
        if not following or text[cue.end():following[0].start()].strip():
            continue
        for length in range(len(following), 0, -1):
            start, end = following[0].start(), following[length - 1].end()
            while end > start and text[end - 1] in ".-":
                end -= 1
            span = text[start:end]
            tokens = tuple(t for t in _tokens(span) if t not in {"dot", "underscore", "slash"})
            candidates = index.get(tokens, set())
            if not candidates:
                continue
            qualifier = FOLDER_CUE.match(text[end:])
            if qualifier:
                folder_tokens = _tokens(qualifier.group(1))
                for size in range(len(folder_tokens), 0, -1):
                    matching = {path for path in candidates if _tokens(Path(path).parent.as_posix()) == folder_tokens[:size]}
                    if matching:
                        candidates = matching
                        break
            if len(candidates) == 1:
                relative = next(iter(candidates))
                if Path(root, relative).is_file():
                    reference = '@"' + relative + '"' if " " in relative else "@" + relative
                    if not edits or start >= edits[-1][1]:
                        edits.append((start, end, reference))
            break
    for cue in FOLDER_MENTION.finditer(text):
        folder_tokens = _tokens(cue.group(1))
        following = [w for w in words if w.start() >= cue.end()][:12]
        matches = []
        for first in range(min(4, len(following))):
            for last in range(first, len(following)):
                start, end = following[first].start(), following[last].end()
                while end > start and text[end - 1] == ".":
                    end -= 1
                span = text[start:end]
                if re.search(r"[!?;,]", span):
                    break
                tokens = tuple(t for t in _tokens(span) if t not in {"dot", "underscore", "slash"})
                if len(tokens) < 2:
                    continue
                candidates = {path for path in index.get(tokens, ()) if _tokens(Path(path).parent.as_posix()) == folder_tokens}
                if len(candidates) == 1:
                    relative = next(iter(candidates))
                    if Path(root, relative).is_file():
                        reference = '@"' + relative + '"' if " " in relative else "@" + relative
                        matches.append((len(tokens), start, end, reference))
        if matches:
            longest = max(match[0] for match in matches)
            best = {(start, end, reference) for size, start, end, reference in matches if size == longest}
            if len(best) == 1:
                start, end, reference = next(iter(best))
                if not any(start < other_end and end > other_start for other_start, other_end, _ in edits):
                    edits.append((start, end, reference))
    for start, end, reference in sorted(edits, reverse=True):
        text = text[:start] + reference + text[end:]
    return text


def format_text(text, pack, root=None):
    text = resolve_files(text, root)
    protected = []
    pattern, mapping = term_pattern(tuple((key, tuple(aliases)) for key, aliases in pack.items()))

    def format_part(part):
        def term(match):
            result = mapping[match.group().casefold()]
            protected.append(result)
            return result

        def quantity(match):
            unit = match.group(1)
            value = number(match.group()[:-len(unit)].strip())
            if value is None:
                return match.group()
            result = value + UNITS[unit.lower()]
            return result

        if pattern:
            part = pattern.sub(term, part)
        part = QUANTITY.sub(quantity, part)
        protected.extend(match.group() for match in FORMATTED_QUANTITY.finditer(part))
        return part

    # Keep resolved references, existing paths and backtick spans byte-for-byte.
    parts = re.split(r'(`[^`\n]+`|@"[^"\n]+"|@[^\s]+)', text)
    for part in parts[1::2]:
        protected.append(part)
    return "".join(format_part(part) if i % 2 == 0 else part for i, part in enumerate(parts)), Counter(protected)


def finalize(raw, cleaned, pack, root=None):
    original, required = format_text(raw, pack, root)
    result, found = format_text(cleaned, pack, root)
    # The cleanup model can retain already formatted references/quantities.
    # Count exact literals as well as newly resolved matches.
    for term in required:
        found[term] = max(found[term], len(re.findall(r"(?<!\w)" + re.escape(term) + r"(?!\w)", result)))
    return original if required - found else result
