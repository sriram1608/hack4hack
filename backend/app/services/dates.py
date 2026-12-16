import calendar
import re
from datetime import date, datetime, timedelta
import dateparser

WEEKDAYS = {
    "monday": 0, "somwar": 0, "somvaar": 0, "सोमवार": 0,
    "tuesday": 1, "mangalwar": 1, "mangalvaar": 1, "मंगलवार": 1,
    "wednesday": 2, "budhwar": 2, "budhvaar": 2, "बुधवार": 2,
    "thursday": 3, "guruwar": 3, "guruvaar": 3, "वीरवार": 3, "गुरुवार": 3,
    "friday": 4, "shukrawar": 4, "shukravaar": 4, "शुक्रवार": 4,
    "saturday": 5, "shanivar": 5, "shaniwar": 5, "शनिवार": 5,
    "sunday": 6, "raviwar": 6, "ravivaar": 6, "रविवार": 6,
}


def resolve_relative_date(raw_phrase: str, meeting_date_str: str) -> str:
    """
    Deterministically resolve English and Hinglish relative date phrases
    against meeting_date_str (YYYY-MM-DD). Returns YYYY-MM-DD or '' if unresolvable.
    """
    phrase = (raw_phrase or "").strip()
    if not phrase:
        return ""

    try:
        anchor = datetime.strptime(meeting_date_str, "%Y-%m-%d").date()
    except ValueError:
        anchor = date.today()

    low = phrase.lower()

    # Exact ISO date already present
    iso_match = re.search(r"\b(\d{4}-\d{2}-\d{2})\b", low)
    if iso_match:
        return iso_match.group(1)

    # Day after tomorrow / parso (check before kal/tomorrow)
    if re.search(r"\b(day after tomorrow|parso|parson)\b", low) or "परसों" in phrase:
        return (anchor + timedelta(days=2)).isoformat()

    # Tomorrow / kal
    if re.search(r"\b(tomorrow|kal)\b", low) or "कल" in phrase:
        return (anchor + timedelta(days=1)).isoformat()

    # Today / aaj / same-day evening or morning ("shaam tak", "शाम तक", "EOD")
    if (
        re.search(r"\b(today|aaj|eod|end of day|tonight|this evening|shaam tak|subah)\b", low)
        or "आज" in phrase
        or "शाम" in phrase
    ):
        return anchor.isoformat()

    # End of month / mahine ke end
    if any(k in low for k in ("end of month", "end of the month", "month end", "eom", "mahine ke end", "mahine ke ant")) or "महीने के अंत" in phrase:
        last_day = calendar.monthrange(anchor.year, anchor.month)[1]
        return date(anchor.year, anchor.month, last_day).isoformat()

    # End of week / is hafte ke end
    if any(k in low for k in ("end of week", "this weekend", "is hafte ke end", "hafte ke end")):
        days_to_fri = (4 - anchor.weekday()) % 7
        return (anchor + timedelta(days=days_to_fri)).isoformat()

    # Next week / agle hafte (Monday of next week)
    if any(k in low for k in ("next week", "agle hafte", "agle week")) or "अगले हफ्ते" in phrase:
        days_to_next_mon = 7 - anchor.weekday()
        target = anchor + timedelta(days=days_to_next_mon)
        for wd_name, wd_idx in WEEKDAYS.items():
            if wd_name in low or wd_name in phrase:
                return (target + timedelta(days=wd_idx)).isoformat()
        return target.isoformat()

    # "in N days" / "N din mein"
    in_days = re.search(r"(?:in\s+)?(\d+)\s*(?:days?|din)", low)
    if in_days:
        return (anchor + timedelta(days=int(in_days.group(1)))).isoformat()

    # Weekday names ("Friday", "next Friday", "agle Friday", "शुक्रवार")
    for wd_name, wd_idx in WEEKDAYS.items():
        if re.search(rf"\b{re.escape(wd_name)}\b", low) or wd_name in phrase:
            diff = (wd_idx - anchor.weekday()) % 7
            if diff == 0:
                diff = 7
            if ("next " in low or "agle " in low or "अगले" in phrase) and diff < 7 and wd_idx > anchor.weekday():
                diff += 7
            return (anchor + timedelta(days=diff)).isoformat()

    # General fallback with dateparser anchored to meeting_date
    parsed = dateparser.parse(
        phrase,
        settings={
            "RELATIVE_BASE": datetime.combine(anchor, datetime.min.time()),
            "PREFER_DATES_FROM": "future",
        },
    )
    if parsed:
        return parsed.date().isoformat()

    return ""
