"""Lightweight voice-command auto-correction and intent resolution."""
from difflib import get_close_matches
import re

from backend.schemas import Step

# Common speech-to-text misrecognitions and phonetic typos.
PHRASE_FIXES = (
    (r"\byou\s+tube\b", "youtube"),
    (r"\b(?:utube|yutube|youtbe|youutbe)\b", "youtube"),
    (r"\b(?:git\s+hub|get\s*hub|gitub|githab|githb|get\s+hab|kit\s*hub)\b", "github"),
    (r"\b(?:wiki\s+pedia|wikipidea|wikepedia)\b", "wikipedia"),
    (r"\b(?:gogle|gugle|googel)\b", "google"),
    (r"\bbook\s+mark\b", "bookmark"),
    (r"\b(?:new|close|next|previous|reopen|first|last|other|the|all)\s+taps?\b",
     lambda m: re.sub(r"taps?$", lambda w: "tabs" if w.group(0).endswith("s") else "tab", m.group(0))),
)

WORD_FIXES = {
    "cloes": "close",
    "cloze": "close",
    "klose": "close",
    "opne": "open",
    "opn": "open",
    "serch": "search",
    "sarch": "search",
    "seach": "search",
    "scrol": "scroll",
    "skroll": "scroll",
    "refesh": "refresh",
    "refreh": "refresh",
    "relod": "reload",
    "reloade": "reload",
    "bak": "back",
    "forword": "forward",
    "forwad": "forward",
    "histoey": "history",
    "histry": "history",
    "downlods": "downloads",
    "donloads": "downloads",
    "swich": "switch",
    "swtich": "switch",
    "tabz": "tabs",
    "tabes": "tabs",
}

FILLER_PREFIX = re.compile(
    r"^(?:(?:um|uh|ah|so|well|please|can you|could you|would you|i want you to|i want to)\s+)+",
    re.I,
)

CANONICAL_COMMANDS = {
    "new tab": ("new tab", ""),
    "open new tab": ("new tab", ""),
    "open a new tab": ("new tab", ""),
    "close tab": ("close tab", ""),
    "close this tab": ("close tab", ""),
    "close current tab": ("close tab", ""),
    "close the tab": ("close tab", ""),
    "close all tabs": ("close all tabs", ""),
    "close all the tabs": ("close all tabs", ""),
    "close other tabs": ("close all tabs", ""),
    "close all other tabs": ("close all tabs", ""),
    "next tab": ("next tab", ""),
    "previous tab": ("previous tab", ""),
    "reopen tab": ("reopen tab", ""),
    "restore tab": ("reopen tab", ""),
    "list tabs": ("list tabs", ""),
    "show tabs": ("list tabs", ""),
    "what tabs are open": ("list tabs", ""),
    "show controls": ("show controls", ""),
    "click search bar": ("search bar", ""),
    "click the search bar": ("search bar", ""),
    "click on the search bar": ("search bar", ""),
    "show buttons": ("show controls", ""),
    "show links": ("show controls", ""),
    "read page": ("read page", ""),
    "read this page": ("read page", ""),
    "scroll up": ("scroll up", ""),
    "scroll down": ("scroll down", ""),
    "scroll to top": ("scroll to top", ""),
    "scroll to bottom": ("scroll to bottom", ""),
    "reload": ("reload", ""),
    "refresh": ("reload", ""),
    "back": ("back", ""),
    "go back": ("back", ""),
    "go backward": ("back", ""),
    "move back": ("back", ""),
    "move backward": ("back", ""),
    "previous page": ("back", ""),
    "forward": ("forward", ""),
    "go forward": ("forward", ""),
    "move forward": ("forward", ""),
    "next page": ("forward", ""),
    "history": ("history", ""),
    "show history": ("history", ""),
    "open history": ("history", ""),
    "downloads": ("downloads", ""),
    "open downloads": ("downloads", ""),
    "bookmark": ("bookmark", ""),
    "bookmark this page": ("bookmark", ""),
    "new window": ("new window", ""),
    "open a new window": ("new window", ""),
}

LEADING_VERBS = ("open", "visit", "close", "switch", "search", "scroll", "reload", "reopen", "find", "show", "read", "list")


def autocorrect_text(text: str) -> str:
    """Clean filler words and fix common voice-recognition typos."""
    cleaned = text.strip()
    if not cleaned:
        return ""
    # Preserve literal dictation after "type ".
    if re.match(r"^type\s+", cleaned, re.I):
        return cleaned

    cleaned = re.sub(r"\s+", " ", cleaned)
    cleaned = FILLER_PREFIX.sub("", cleaned).strip()
    cleaned = cleaned.rstrip(".?!,").strip()

    for pattern, replacement in PHRASE_FIXES:
        cleaned = re.sub(pattern, replacement, cleaned, flags=re.I)

    words = cleaned.split(" ")
    fixed_words = []
    for i, word in enumerate(words):
        low = word.lower()
        if low in WORD_FIXES:
            fixed_words.append(WORD_FIXES[low])
        elif i == 0 and low not in LEADING_VERBS and low.isalpha() and len(low) >= 4:
            match = get_close_matches(low, LEADING_VERBS, n=1, cutoff=0.8)
            fixed_words.append(match[0] if match else word)
        else:
            fixed_words.append(word)
    cleaned = " ".join(fixed_words)

    low = cleaned.lower()
    if low not in CANONICAL_COMMANDS and len(low) >= 5 and len(words) <= 4:
        match = get_close_matches(low, CANONICAL_COMMANDS.keys(), n=1, cutoff=0.82)
        if match:
            return match[0]
    return cleaned


REPEAT_WORDS = {
    "once": 1,
    "twice": 2,
    "thrice": 3,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
}
REPEAT_PATTERN = re.compile(
    r"^(.+?)\s+(once|twice|thrice|(?:[1-5]|one|two|three|four|five)\s+times?)$",
    re.I,
)


def expand_repeated_command(text: str) -> list[Step]:
    """Expand repeated voice commands (e.g. 'scroll down twice', 'go back 3 times') into ordered Steps."""
    match = REPEAT_PATTERN.match(text.strip())
    if not match:
        return []
    base = autocorrect_text(match[1]).lower()
    raw_count = match[2].lower().split()[0]
    count = int(raw_count) if raw_count.isdecimal() else REPEAT_WORDS.get(raw_count, 0)
    if not 1 <= count <= 5 or base not in CANONICAL_COMMANDS:
        return []
    action, value = CANONICAL_COMMANDS[base]
    return [Step(action=action, value=value) for _ in range(count)]


def autocorrect_command(text: str) -> tuple[str, list[Step]]:
    """Return (corrected_text, steps) for high-confidence voice intents, or [] to let the planner decide."""
    phrase = " ".join(text.lower().split()).rstrip(".!?,").removeprefix("please ")
    direction = re.sub(r"^(?:go|move) ", "", phrase)
    if re.fullmatch(r"back(?:wards?)?(?: (?:one )?page| to (?:the )?(?:home ?page|previous page))?|(?:to )?(?:the )?previous page", direction):
        return phrase, [Step(action="back")]
    if re.fullmatch(r"forwards?(?: (?:one )?page| to (?:the )?next page)?|(?:to )?(?:the )?next page", direction):
        return phrase, [Step(action="forward")]
    if re.fullmatch(r"(?:please )?(?:click(?: on)?|select|open|go to) (?:the )?(?:youtube )?"
                    r"home(?: ?page)?(?: button| link| icon)?[.!?,]*", " ".join(text.split()), re.I):
        return text, [Step(action="site home")]
    corrected = autocorrect_text(text)
    low = corrected.lower()

    if low in CANONICAL_COMMANDS:
        action, value = CANONICAL_COMMANDS[low]
        return corrected, [Step(action=action, value=value)]

    repeated = expand_repeated_command(corrected)
    if repeated:
        return corrected, repeated

    open_and_search = re.match(
        r"^(?:open|visit|go to)\s+(?:the\s+)?(youtube|github|wikipedia|google)[,\s]+(?:and\s+|then\s+)?(?:search(?:\s+for)?|look\s+up|find)\s+(.+)$",
        corrected,
        re.I,
    )
    if open_and_search:
        return corrected, [
            Step(action="open", value=open_and_search[1].lower()),
            Step(action="search", value=open_and_search[2].strip()),
        ]

    site_search = re.match(
        r"^(?:search\s+(youtube|github|wikipedia|google)\s+for\s+(.+)|(?:search(?:\s+for)?|look\s+up|find)\s+(.+?)[.,!?]*\s+(?:in|on)\s+(youtube|github|wikipedia|google))$",
        corrected,
        re.I,
    )
    if site_search:
        site = (site_search[1] or site_search[4]).lower()
        query = (site_search[2] or site_search[3]).strip()
        return corrected, [Step(action="open", value=site), Step(action="search", value=query)]

    open_match = re.match(r"^(?:open|visit|go to)\s+(?:the\s+website\s+)?([a-z0-9.-]+(?:\s+dot\s+[a-z]{2,})?)$", corrected, re.I)
    if open_match:
        target = open_match[1].strip()
        if target.lower() in {"youtube", "github", "wikipedia", "google"} or " dot " in target.lower() or "." in target:
            return corrected, [Step(action="open", value=target)]

    close_match = re.match(r"^close\s+(?:the\s+)?(?:tab\s+)?(\d+|first|last|one|two|three|four|five|six|seven|eight|nine|ten)$", corrected, re.I)
    if close_match:
        return corrected, [Step(action="close", value=close_match[1].lower())]

    locate_match = re.match(
        r"^click\s+(?:on\s+)?(?:the\s+)?((?:first|second|third|fourth|fifth|last|top)\s+(?:video|link|result|button|item)(?:\s+.*)?)$",
        corrected,
        re.I,
    )
    if locate_match:
        return corrected, [Step(action="locate", value=locate_match[1].strip())]

    switch_match = re.match(r"^(?:switch to|go to tab|open tab)\s+(?:the\s+)?(?:tab\s+)?(.+?)(?:\s+tab)?$", corrected, re.I)
    if switch_match:
        return corrected, [Step(action="switch", value=switch_match[1].strip())]

    return corrected, []
