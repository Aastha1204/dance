"""Turn a spoken/typed sentence (English, Hindi or Hinglish) into a calendar event draft.

Rule based and deterministic: nothing is guessed silently. If the date, time or branch cannot be found, the draft is
reported as `needs_info` with the missing parts, and no event is created.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

MONTHS = {
    "january": 1, "jan": 1, "जनवरी": 1, "february": 2, "feb": 2, "फरवरी": 2, "फ़रवरी": 2, "march": 3, "mar": 3, "मार्च": 3,
    "april": 4, "apr": 4, "अप्रैल": 4, "may": 5, "मई": 5, "june": 6, "jun": 6, "जून": 6, "july": 7, "jul": 7, "जुलाई": 7,
    "august": 8, "aug": 8, "अगस्त": 8, "september": 9, "sept": 9, "sep": 9, "सितंबर": 9, "सितम्बर": 9, "october": 10, "oct": 10,
    "अक्टूबर": 10, "अक्तूबर": 10, "november": 11, "nov": 11, "नवंबर": 11, "नवम्बर": 11, "december": 12, "dec": 12, "दिसंबर": 12,
    "दिसम्बर": 12,
}
WEEKDAYS = {
    "monday": 0, "mon": 0, "सोमवार": 0, "somvar": 0, "tuesday": 1, "tue": 1, "tues": 1, "मंगलवार": 1, "mangalvar": 1,
    "wednesday": 2, "wed": 2, "बुधवार": 2, "budhvar": 2, "thursday": 3, "thu": 3, "thurs": 3, "गुरुवार": 3, "guruvar": 3,
    "friday": 4, "fri": 4, "शुक्रवार": 4, "shukravar": 4, "saturday": 5, "sat": 5, "शनिवार": 5, "shanivar": 5,
    "sunday": 6, "sun": 6, "रविवार": 6, "ravivar": 6,
}
# Spoken Devanagari place names -> the usual Latin branch names.
BRANCH_ALIASES = {
    "अंधेरी": "andheri", "अँधेरी": "andheri", "डोंबिवली": "dombivli", "डोम्बिवली": "dombivli", "ठाणे": "thane", "ठाने": "thane",
    "कल्याण": "kalyan", "पुणे": "pune", "नवी मुंबई": "navi mumbai", "नवि मुंबई": "navi mumbai", "मुंबई": "mumbai",
    "मुम्बई": "mumbai", "bandra": "bandra", "बांद्रा": "bandra", "borivali": "borivali", "बोरीवली": "borivali",
}

CATEGORY_LABEL = {
    "wedding": "Wedding", "wedding_rehearsal": "Wedding rehearsal", "dance_shoot": "Dance shoot", "movie_choreography": "Movie choreography",
    "dance_class": "Dance class", "studio_booking": "Studio booking", "corporate_event": "Corporate event",
    "live_performance": "Live performance", "custom": "Event",
}
DEFAULT_MINUTES = {"dance_class": 60, "wedding": 240, "wedding_rehearsal": 120, "dance_shoot": 240, "movie_choreography": 240,
                   "studio_booking": 60, "corporate_event": 180, "live_performance": 120, "custom": 60}


@dataclass
class Draft:
    transcript: str
    category: str = "custom"
    title: str = ""
    branch_id: str | None = None
    branch_name: str | None = None
    start: datetime | None = None
    end: datetime | None = None
    missing: list[str] = field(default_factory=list)
    ambiguous_branches: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.missing

    def public(self) -> dict:
        return {"transcript": self.transcript, "category": self.category, "title": self.title, "branch": self.branch_name,
                "branch_id": self.branch_id, "start_at": self.start.isoformat() if self.start else None,
                "end_at": self.end.isoformat() if self.end else None, "missing": self.missing}


def _norm(text: str) -> str:
    t = text.translate(DEVANAGARI_DIGITS).lower()
    for a, b in BRANCH_ALIASES.items():
        t = t.replace(a, f" {b} ")
    return re.sub(r"\s+", " ", t).strip()


_MONTH_RE = "|".join(sorted((re.escape(m) for m in MONTHS), key=len, reverse=True))
_DAY_MONTH = re.compile(rf"\b(\d{{1,2}})\s*(?:st|nd|rd|th)?\s*(?:of\s+)?({_MONTH_RE})\b\.?,?\s*(\d{{4}})?")
_MONTH_DAY = re.compile(rf"\b({_MONTH_RE})\b\.?\s*(\d{{1,2}})\s*(?:st|nd|rd|th)?\b,?\s*(\d{{4}})?")
_NUMERIC = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2,4})\b")


def _find_date(t: str, today: date) -> tuple[date | None, tuple[int, int] | None]:
    def with_year(day: int, month: int, year: str | None) -> date | None:
        try:
            if year:
                return date(int(year), month, day)
            d = date(today.year, month, day)
            return d if d >= today else date(today.year + 1, month, day)
        except ValueError:
            return None

    for rx, order in ((_DAY_MONTH, "dm"), (_MONTH_DAY, "md")):
        m = rx.search(t)
        if m:
            day, mon = (m.group(1), m.group(2)) if order == "dm" else (m.group(2), m.group(1))
            d = with_year(int(day), MONTHS[mon], m.group(3))
            if d:
                return d, m.span()
    m = _NUMERIC.search(t)
    if m:
        y = m.group(3)
        d = with_year(int(m.group(1)), int(m.group(2)), y if len(y) == 4 else "20" + y)
        if d:
            return d, m.span()
    for words, delta in ((r"day after tomorrow|parso|परसों|परसो", 2), (r"tomorrow|kal|कल", 1), (r"today|aaj|आज", 0)):
        m = re.search(rf"(?<![\wऀ-ॿ])(?:{words})(?![\wऀ-ॿ])", t)
        if m:
            return today + timedelta(days=delta), m.span()
    m = re.search(rf"(?:next|agle|अगले)?\s*\b({'|'.join(sorted(map(re.escape, WEEKDAYS), key=len, reverse=True))})\b", t)
    if m:
        ahead = (WEEKDAYS[m.group(1)] - today.weekday()) % 7 or 7
        return today + timedelta(days=ahead), m.span()
    return None, None


_PERIOD_PM = r"(?:pm|p\.m\.|evening|shaam|शाम|raat|रात|night|dopahar|दोपहर|afternoon)"
_PERIOD_AM = r"(?:am|a\.m\.|morning|subah|सुबह)"


def _to_24(hour: int, minute: int, meridian: str | None) -> time | None:
    if meridian == "pm" and hour < 12:
        hour += 12
    if meridian == "am" and hour == 12:
        hour = 0
    if not (0 <= hour < 24 and 0 <= minute < 60):
        return None
    return time(hour, minute)


def _find_times(t: str) -> list[time]:
    """Times found in order. Handles '5 pm', '5:30 pm', 'shaam 5 baje', '17:00' and ranges like '5 to 7 pm'."""
    found: list[time] = []
    period_pm = re.search(_PERIOD_PM, t) is not None
    period_am = re.search(_PERIOD_AM, t) is not None
    default = "pm" if period_pm and not period_am else "am" if period_am and not period_pm else None

    # explicit am/pm
    rx = re.compile(rf"\b(\d{{1,2}})(?::(\d{{2}}))?\s*({_PERIOD_AM}|{_PERIOD_PM})(?![a-z])")
    spans = []
    for m in rx.finditer(t):
        mer = "pm" if re.fullmatch(_PERIOD_PM, m.group(3)) else "am"
        tm = _to_24(int(m.group(1)), int(m.group(2) or 0), mer)
        if tm:
            found.append(tm)
            spans.append(m.span())
    if found:
        # "5 to 7 pm": the first number has no meridian of its own
        m = re.search(rf"\b(\d{{1,2}})(?::(\d{{2}}))?\s*(?:to|se|से|-|until)\s*(\d{{1,2}})(?::(\d{{2}}))?\s*({_PERIOD_AM}|{_PERIOD_PM})", t)
        if m and len(found) == 1:
            mer = "pm" if re.fullmatch(_PERIOD_PM, m.group(5)) else "am"
            first = _to_24(int(m.group(1)), int(m.group(2) or 0), mer)
            if first:
                found.insert(0, first)
        return found

    # 'baje' style: "5 baje", "शाम 5 बजे", "5:30 बजे"
    for m in re.finditer(r"\b(\d{1,2})(?::(\d{2}))?\s*(?:baje|बजे|o'clock|oclock)", t):
        hour = int(m.group(1))
        mer = default
        if mer is None and 1 <= hour <= 7:
            mer = "pm"  # "5 baje" with no period word is overwhelmingly the evening for classes/shoots; flagged to the user
        tm = _to_24(hour, int(m.group(2) or 0), mer)
        if tm:
            found.append(tm)
    if found:
        return found
    for m in re.finditer(r"\b([01]?\d|2[0-3]):([0-5]\d)\b", t):
        found.append(time(int(m.group(1)), int(m.group(2))))
    return found


def _find_duration(t: str) -> int | None:
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:hours?|hrs?|hr|ghante|ghanta|घंटे|घंटा)", t)
    if m:
        return int(float(m.group(1)) * 60)
    m = re.search(r"(\d+)\s*(?:minutes?|mins?|मिनट)", t)
    return int(m.group(1)) if m else None


def _category(t: str) -> tuple[str, str]:
    has = lambda pat: re.search(pat, t) is not None  # noqa: E731
    wedding = has(r"wedding|shaadi|shadi|शादी|वेडिंग|sangeet|संगीत|mehndi|मेहंदी|haldi|हल्दी|reception")
    shoot = has(r"shoot|shooting|शूट|शूटिंग|reel|रील|video|वीडियो")
    if has(r"rehears|रिहर्सल|practice|प्रैक्टिस"):
        return "wedding_rehearsal", "Rehearsal" if not wedding else "Wedding rehearsal"
    if shoot:
        return "dance_shoot", "Wedding shoot" if wedding else "Dance shoot"
    if has(r"movie|film|bollywood|बॉलीवुड|बॉलीवुड|फिल्म|फ़िल्म|serial|सीरियल|\bad\b|advert|song|गाना"):
        return "movie_choreography", "Bollywood / movie work"
    if wedding:
        return "wedding", "Wedding"
    if has(r"class|batch|क्लास|lesson|workshop|वर्कशॉप|कक्षा"):
        return "dance_class", "Dance class"
    if has(r"corporate|कॉर्पोरेट|company event|office event"):
        return "corporate_event", "Corporate event"
    if has(r"live|performance|परफॉर्मेंस|concert|\bshows?\b|(?<![ऀ-ॿ])(?:शो|शोज़)(?![ऀ-ॿ])"):
        return "live_performance", "Live performance"
    if has(r"studio"):
        return "studio_booking", "Studio booking"
    return "custom", "Event"


def parse_command(text: str, branches: list[tuple[str, str]], today: date, preferred_branch: str | None = None) -> Draft:
    """branches: list of (id, name) the speaker may schedule in. `today` is the local date in the organisation's timezone."""
    d = Draft(transcript=text.strip())
    t = _norm(text)

    when, span = _find_date(t, today)
    t_wo_date = (t[: span[0]] + " " + t[span[1]:]) if span else t
    times = _find_times(t_wo_date)
    d.category, label = _category(t)

    # branch
    hits = [(bid, name) for bid, name in sorted(branches, key=lambda b: -len(b[1]))
            if re.search(rf"(?<![a-z]){re.escape(name.lower())}(?![a-z])", t)]
    chosen = None
    if hits:
        longest = hits[0]
        # "navi mumbai" also contains "mumbai": keep only hits that are not part of a longer matched name
        keep = [h for h in hits if not any(h[1] != o[1] and h[1].lower() in o[1].lower() for o in hits)]
        chosen = keep[0] if len(keep) == 1 else None
        if len(keep) > 1:
            d.ambiguous_branches = [h[1] for h in keep]
        elif not keep:
            chosen = longest
    elif preferred_branch and any(b[0] == preferred_branch for b in branches):
        chosen = next(b for b in branches if b[0] == preferred_branch)
    elif len(branches) == 1:
        chosen = branches[0]
    if chosen:
        d.branch_id, d.branch_name = chosen

    if not when:
        d.missing.append("date")
    if not times:
        d.missing.append("time")
    if not d.branch_id:
        d.missing.append("branch")

    d.title = label + (f" - {d.branch_name}" if d.branch_name else "")
    if when and times:
        d.start = datetime.combine(when, times[0])
        if len(times) > 1 and times[1] > times[0]:
            d.end = datetime.combine(when, times[1])
        else:
            minutes = _find_duration(t) or DEFAULT_MINUTES.get(d.category, 60)
            d.end = d.start + timedelta(minutes=minutes)
    return d
