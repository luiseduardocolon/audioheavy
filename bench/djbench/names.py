"""Tidy file tags into "Title (Mix) - Artist ft Guest".

The pattern is the DJ's own, from the track lists they typed on Mixcloud. Only
the packaging changes: capitals, separators, and tags like [Free Download] or
| Official Video. Titles, artists and remixes keep their words. Tags that rules
can't untangle go in a private file of corrections made by hand.
"""

from __future__ import annotations

import re
import unicodedata

GENRE = (
    r"(?:groove|latin|latino|afro|tech|deep|tribal|tropical|techno|house|edm|electro|nu|nudisco|"
    r"disco|music|progressive|melodic|dance|pop|trance|classic|guaracha|classics|uk|&)"
)
# A bracket or tail that names a version is part of the title.
VERSION = re.compile(
    r"\b(?:re)?mix\b|\brmx\b|\bedit\b|\bbootleg\b|\bmashup\b|\brework\b|\bre-?make\b|\bdub\b|"
    r"\bversion\b|\bextended\b|\bvip\b|\bflip\b|\brefix\b|\bcut\b",
    re.IGNORECASE,
)
PROMO = re.compile(
    r"\s*[/,-]?\s*\b(?:dropunited exclusive|exclusive|free d(?:ownload|l)|free|out now|premiere|"
    r"official(?: music)?(?: lyrics?)?(?: video| audio| visuali[sz]er)?|unofficial video|"
    r"music video|lyrics? video|audio only|4k|hd|hq|320kbps)\b\s*",
    re.IGNORECASE,
)
SMALL = {"a", "and", "at", "for", "from", "in", "is", "of", "on", "or", "the", "to", "with"}
# Short words that are only ever capitals because someone was shouting.
PLAIN = set(
    "a an and at by for from get go i in is it me my new no not of on one or out she the to up "
    "we with you your can all day girl like now que el la las los de del en mi tu yo un una con y "
    "se si te lo le al es no ti por six ten two sun ron yes".split()
)
KEEP_CAPS = set(
    "INXS PNAU ATFC BZRP ATCG LYCA TSHA VIP DJ EP LP TV USA UK NRG LSD DTMF JPA ACDC ABBA AVIRA "
    "GSW NHAN BYNX KSO KSHMR YMCA NYE MGMT SDJM GAGH DLMT NNTS MVRK JDCS HNTR CHRSTPHR MOTT "
    "OMNOM HYPERBEAM CHAAP GRIND SNAP CID SIDEPIECE HAYLA DOD NERO DONT BLINK WTF GOAT PATT "
    "MMFG EDX MIJA MOTI".split()
)
# Names that capitals alone can't settle.
SPELLED = {"Blond:Ish": "Blond:ish", "La Riots": "LA Riots", "Dj ": "DJ ", "Michaelbm": "MichaelBM"}
FEAT = r"(?:feat(?:uring|\.)?|ft\.?|f/)"


def _title_case(word: str) -> str:
    word = re.sub(r"[^\W_]+(?:['’][^\W_]+)?", lambda m: m[0][0].upper() + m[0][1:].lower(), word)
    return re.sub(r"\bO(['’])([a-z])(?=[a-z]{2})", lambda m: "O" + m[1] + m[2].upper(), word)


def _shouts(core: str) -> bool:
    """All capitals, or nearly, as in INoLVIDABLE."""
    letters = [c for c in core if c.isalpha()]
    capitals = sum(c.isupper() for c in letters)
    return capitals == len(letters) or (len(letters) > 3 and capitals / len(letters) > 0.7)


def capitals(text: str) -> str:
    """Calm shouted words, and leave initials and stage names alone."""
    letters = [c for c in text if c.isalpha()]
    shouting = len(letters) > 3 and sum(c.isupper() for c in letters) / len(letters) > 0.85
    words = []
    for i, word in enumerate(text.split(" ")):
        core = re.sub(r"[^\w]", "", word)
        plain = re.sub(r"[\d_]", "", core)
        if (
            len(plain) < 2
            or not _shouts(plain)
            or core.upper() in KEEP_CAPS
            or "." in word.strip(".")
        ):
            words.append(word)
        elif len(plain) >= 4 or shouting or core.lower() in PLAIN:
            small = i and core.lower() in SMALL and not word.startswith("(")
            words.append(word.lower() if small else _title_case(word))
        else:
            words.append(word)
    return " ".join(words)


def _joined(names: str) -> str:
    """ "A, B, C" and "A · B" become "A, B & C", without repeats."""
    kept: list[str] = []
    for name in (part.strip(" ,") for part in re.split(r"\s*·\s*|,\s*&\s*|,\s+and\s+|,\s*", names)):
        if name and name.lower() not in (other.lower() for other in kept):
            kept.append(name)
    # "A, B & C" is already right; "Lucas & Steve, C" still needs its last "&".
    last = ", " if len(kept) > 1 and " & " in kept[-1] else " & "
    return last.join(filter(None, [", ".join(kept[:-1]), kept[-1] if kept else ""]))


def people(text: str) -> str:
    text = re.sub(r"\{.*?\}|\[[^\]]*\]", "", text)
    text = re.sub(r"\s+[|★◙✘].*$", "", text)
    text = re.sub(rf"\s*[(\[]?\b{FEAT}\s+([^()\[\]]*)[)\]]?", r" ft \1", text, flags=re.IGNORECASE)
    groups = [_joined(group) for group in text.split(" ft ")]
    return capitals(re.sub(r"\s+", " ", " ft ".join(g for g in groups if g))).strip()


def _bracket(inside: str) -> str:
    """What is left of a bracket once promotion and genre labels are gone."""
    inside = inside.strip()
    if re.fullmatch(rf"(?:{GENRE}[\s/,-]*)+", inside, re.IGNORECASE):
        return ""
    if not VERSION.search(inside):
        # Not a version: keep part of a title like (Clothes Off), drop the rest.
        promo = re.search(
            r"\b(?:records?|recordings|video|audio|lyrics?|premiere|download|visuali[sz]er|out now|"
            r"official|exclusive|supported|bpm|dj promo|bass boosted|full song|clean|toolroom|"
            r"insomniac|positiva|hellbent|m[uü]se|sick mode|dze|hard fist|anjuna\w*|"
            r"solid grooves|data transmission|"
            r"electronic elements|ai upscale|intro)\b|^@|kbps|\bmusic$",
            inside,
            re.IGNORECASE,
        )
        return "" if promo or PROMO.fullmatch(inside) else inside
    return PROMO.sub("", inside).strip(" -/|")


def clean(title: str, artist: str) -> str:
    """One line in the DJ's own style."""
    title, artist = (unicodedata.normalize("NFC", part or "") for part in (title, artist))
    text = re.sub(r"_PN$|\.(?:mp[34]|wmv)\b", "", title, flags=re.IGNORECASE)
    text = text.replace("\u200e", "").replace("´", "'").replace("`", "'")
    text = re.sub(r"^\d\d?[.-]\d*\s+", "", text)
    text = re.sub(r"\s*#[^\W\d]\w+.*$|\*[^*]+\*", "", text)
    if found := re.search(r"\s+[|★◙✘]\s*(.*)$", text):
        # "Song | Someone's Remix" names the version, unless a bracket already has.
        named = any(VERSION.search(b) for b in re.findall(r"[(\[]([^()\[\]]*)", title))
        keep = VERSION.search(found[1]) and not named
        text = text[: found.start()] + (f" ({_bracket(found[1])})" if keep else "")
    guests = []

    def bracket(match: re.Match) -> str:
        if found := re.match(rf"\s*(?:{FEAT}|with)\s+(.+)", match[1], re.IGNORECASE):
            guests.append(found[1])
            return ""
        kept = _bracket(match[1])
        return f" ({kept}) " if kept else " "

    text = re.sub(r"\s*[(\[]([^()\[\]]*)[)\]]\s*", bracket, text)
    if found := re.search(rf"\s+{FEAT}\s+([^()]+?)(?=\s*\(|$)", text, re.IGNORECASE):
        guests.append(found[1])
        text = text[: found.start()] + text[found.end() :]
    text = re.sub(
        r"\s*(?:official (?:music |lyrics? )?(?:video|audio)|free download|hd audio)\s*$",
        "",
        text,
        flags=re.IGNORECASE,
    )
    text = re.sub(r"\s+", " ", text).strip(" -|")
    if (found := re.search(r"\s*- ([^()-]+)$", text)) and VERSION.search(found[1]):
        text = f"{text[: found.start()]} ({found[1]})"
    text = capitals(text)
    text = re.sub(r"\brmx\b", "Remix", text, flags=re.IGNORECASE)
    text = re.sub(r"\bvs\b\.?", "vs", text, flags=re.IGNORECASE)
    text = re.sub(
        r"\b(?:(?:extended|original|radio|club) )?(?:remix|mix|edit|dub|version|bootleg|mashup)\)",
        lambda m: m[0].title() if m[0].islower() else m[0],
        text,
    )
    who = re.sub(r"\bvs\b\.?", "vs", people(artist), flags=re.IGNORECASE)
    known = who.lower()
    extra = [g for g in map(people, guests) if g and g.lower() not in known]
    if extra:
        who += (" & " if " ft " in who else " ft ") + " & ".join(extra)
    line = f"{text} - {who}" if who else text
    for wrong, right in SPELLED.items():
        line = line.replace(wrong, right)
    return line


def key(title: str, artist: str) -> str:
    """How a correction names the tag that it fixes."""
    return re.sub(r"\s+", " ", f"{title} - {artist}").strip()
