"""Explicit opt-in commands recognized before transcript cleanup."""
import re


SEND_COMMAND = re.compile(r"(?:send\s+it(?:\s*[,;.]?\s*enter)?|press\s+enter|(?:just\s+)?do\s+it)[.!?]*", re.I)


def split_send_command(text: str) -> tuple[str, bool]:
    return ("", True) if SEND_COMMAND.fullmatch(text.strip()) else (text, False)


EDIT_COMMANDS = {
    "bold": r"(?:bold(?: it| the selected text)?|make (?:it|the selected text) bold)",
    "italic": r"(?:italic(?:ize|ise)?(?: it| the selected text)?|make (?:it|the selected text) italic)",
    "underline": r"(?:underline(?: it| the selected text)?)",
    "uppercase": r"(?:(?:make|convert) (?:it|the selected text) (?:to )?upper\s*case|upper\s*case)",
    "lowercase": r"(?:(?:make|convert) (?:it|the selected text) (?:to )?lower\s*case|lower\s*case)",
    "grammar": r"(?:fix (?:the )?(?:grammar(?: and punctuation)?|punctuation)|correct (?:the )?grammar)",
    "bullets": r"(?:(?:make|convert|turn) (?:it|the selected text) (?:into |to )?(?:a )?(?:bullet points?|bulleted list)|bullet points?)",
    "markdown_bold": r"(?:markdown bold(?: it)?)",
    "markdown_italic": r"(?:markdown italic(?:ize|ise)?(?: it)?)",
}


def selected_command(text: str) -> str | None:
    phrase = re.sub(r"[.!?]+$", "", text.strip()).strip()
    phrase = re.sub(r"^(?:please|can you|could you)\s+", "", phrase, flags=re.I)
    return next((command for command, pattern in EDIT_COMMANDS.items() if re.fullmatch(pattern, phrase, re.I)), None)


def transform_selection(command: str, text: str, cleanup=None) -> str:
    if command == "uppercase":
        return text.upper()
    if command == "lowercase":
        return text.lower()
    if command == "markdown_bold":
        return f"**{text}**"
    if command == "markdown_italic":
        return f"*{text}*"
    if command not in ("grammar", "bullets") or cleanup is None:
        raise ValueError("This editing command requires an available cleanup model")
    result = cleanup.apply(text, "semi-formal", structure="lists" if command == "bullets" else "prose", context="general")
    if not result.strip():
        return text
    if command == "grammar":
        return result
    marker = re.compile(r"^\s*(?:[-*•]|\d+[.)])\s+", re.M)
    if len(marker.findall(result)) >= 2:
        from .list_format import validate_and_number
        validated = validate_and_number(text, result)
        if marker.search(validated):
            return marker.sub("- ", validated)
    if len(marker.findall(result)) == 1:
        from .list_format import tokens
        if tokens(marker.sub("", result)) == tokens(marker.sub("", text)):
            return marker.sub("- ", result)
    # An explicit list command can at least format existing lines while preserving
    # their content if the normalizer declines to infer an enumeration.
    return "\n".join("- " + marker.sub("", line).strip() for line in text.splitlines() if line.strip())
