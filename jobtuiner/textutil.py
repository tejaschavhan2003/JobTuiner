"""Text utilities: HTML cleaning, dates, salary parsing."""
from __future__ import annotations

import html as html_lib
import re
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime

from bs4 import BeautifulSoup

# --------------------------------------------------------------------------
# HTML
# --------------------------------------------------------------------------


def strip_html(text: str, max_len: int = 30000) -> str:
    if not text:
        return ""
    soup = BeautifulSoup(text, "html.parser")
    for tag in soup(["script", "style", "noscript"]):
        tag.decompose()
    txt = soup.get_text("\n")
    lines: list[str] = []
    for line in txt.splitlines():
        line = re.sub(r"[ \t\r\f\v]+", " ", line).strip()
        if line:
            lines.append(line)
    return "\n".join(lines)[:max_len]


def clean_html(text: str, max_len: int = 30000) -> str:
    """Strip HTML, unescaping vendor double-encoded HTML first (Greenhouse)."""
    if not text:
        return ""
    if "&lt;" in text or "&amp;" in text or "&#" in text:
        text = html_lib.unescape(text)
    return strip_html(text, max_len)


# --------------------------------------------------------------------------
# Dates
# --------------------------------------------------------------------------


def now_iso() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


def today_local() -> date:
    return datetime.now().date()


def today_iso() -> str:
    return today_local().isoformat()


def _safe_date(y: int, m: int, d: int) -> str | None:
    try:
        return date(y, m, d).isoformat()
    except ValueError:
        return None


def parse_date_loose(value) -> str | None:
    """Best-effort conversion of ISO strings, epoch seconds/ms, RFC822 to YYYY-MM-DD."""
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)):
        ts = float(value)
        if ts > 1e12:  # milliseconds
            ts /= 1000.0
        try:
            return datetime.fromtimestamp(ts, tz=timezone.utc).date().isoformat()
        except (OverflowError, OSError, ValueError):
            return None
    s = str(value).strip()
    if not s:
        return None
    if re.fullmatch(r"\d{10,13}", s):
        return parse_date_loose(int(s))
    # ISO / "YYYY-MM-DDTHH:MM:SS"
    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return _safe_date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    # RFC 822 (RSS pubDate)
    try:
        dt = parsedate_to_datetime(s)
        if dt is not None:
            return dt.date().isoformat()
    except (TypeError, ValueError, IndexError):
        pass
    for fmt in ("%d %b %Y", "%b %d, %Y", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s[:20], fmt).date().isoformat()
        except ValueError:
            continue
    return None


def days_since(iso_date: str | None) -> int | None:
    if not iso_date:
        return None
    try:
        return (today_local() - date.fromisoformat(iso_date[:10])).days
    except ValueError:
        return None


# --------------------------------------------------------------------------
# Salary
# --------------------------------------------------------------------------

_CURRENCY_RULES: list[tuple[str, list[str]]] = [
    ("INR", [r"\binr\b", r"₹", r"\brs\.?\b", r"\brupees?\b"]),
    ("EUR", [r"\beur\b", r"€", r"\beuros?\b"]),
    ("GBP", [r"\bgbp\b", r"£", r"\bpounds?\b"]),
    ("AUD", [r"\baud\b"]),
    ("CAD", [r"\bcad\b"]),
    ("SGD", [r"\bsgd\b"]),
    ("USD", [r"\busd\b", r"\$", r"\bdollars?\b"]),
]


def detect_currency(text: str, default: str | None = None) -> str | None:
    t = text.lower()
    for cur, pats in _CURRENCY_RULES:
        if any(re.search(p, t) for p in pats):
            return cur
    if re.search(r"\blpa\b|\blakhs?\b|\blacs?\b", t):
        return "INR"
    return default


def detect_interval(text: str) -> str | None:
    t = text.lower()
    if re.search(r"per hour|/hour|/hr\b|hourly|an hour|/h\b|per hr", t):
        return "hour"
    if re.search(r"per day|/day\b|daily|per day", t):
        return "day"
    if re.search(r"per month|/month|/mo\b|monthly|\bpm\b|a month", t):
        return "month"
    if re.search(r"per year|/year|/yr\b|annual|annually|per annum|p\.a\.", t):
        return "year"
    return None


def _to_float(s: str) -> float:
    return float(s.replace(",", "").strip())


def _pair_or_single(vals: list[float]) -> tuple[float | None, float | None]:
    vals = [v for v in vals if v > 0]
    if not vals:
        return None, None
    if len(vals) == 1:
        return vals[0], vals[0]
    return min(vals[0], vals[1]), max(vals[0], vals[1])


def parse_salary_text(
    text: str | None, default_currency: str | None = None
) -> tuple[float | None, float | None, str | None, str | None]:
    """Parse a free-text salary into (min, max, currency, interval).

    interval is one of year / month / hour / day (or None if unknown).
    Returns (None, None, None, None) when nothing parseable is found.
    """
    if text is None:
        return None, None, None, None
    raw = str(text).strip()
    if not raw:
        return None, None, None, None
    t = raw.lower().replace("–", "-").replace("—", "-").replace("−", "-")
    explicit_interval = detect_interval(t)
    cur = detect_currency(t, default_currency)

    # 1) LPA / lakhs (always INR per year)
    range_lpa = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|lacs?)", t
    )
    if range_lpa:
        a, b = _to_float(range_lpa.group(1)) * 100000, _to_float(range_lpa.group(2)) * 100000
        return min(a, b), max(a, b), "INR", "year"
    lpa_matches = list(re.finditer(r"(\d+(?:\.\d+)?)\s*(?:lpa|lakhs?|lacs?)", t))
    if lpa_matches:
        vals = [_to_float(m.group(1)) * 100000 for m in lpa_matches[:2]]
        lo, hi = _pair_or_single(vals)
        return lo, hi, "INR", "year"

    # 2) "k" suffix, e.g. "$120k - $160k", "50k - 80k" or "80-120k"
    range_k = re.search(r"(\d+(?:\.\d+)?)\s*(?:-|to)\s*(\d+(?:\.\d+)?)\s*k\b", t)
    if range_k:
        a, b = _to_float(range_k.group(1)) * 1000, _to_float(range_k.group(2)) * 1000
        lo, hi = min(a, b), max(a, b)
        interval = explicit_interval
        if interval is None:
            if cur == "INR" or cur is None:
                interval = "month" if hi < 1_000_000 else "year"
            else:
                interval = "year"
        return lo, hi, cur, interval
    k_matches = list(re.finditer(r"(\d+(?:\.\d+)?)\s*k\b", t))
    if k_matches:
        vals = [_to_float(m.group(1)) * 1000 for m in k_matches[:2]]
        lo, hi = _pair_or_single(vals)
        interval = explicit_interval
        if interval is None:
            if cur == "INR" or cur is None:
                interval = "month" if (hi or 0) < 1_000_000 else "year"
            else:
                interval = "year"
        return lo, hi, cur, interval

    # 3) plain numbers with optional commas, e.g. "₹8,00,000 - ₹12,00,000" or "$25 - $40 per hour"
    num_matches = []
    for m in re.finditer(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)(?![\w])", t):
        after = t[m.end(): m.end() + 3]
        if "%" in after[:2]:
            continue
        try:
            num_matches.append((m.start(), _to_float(m.group(1))))
        except ValueError:
            continue
    if not num_matches:
        return None, None, cur, explicit_interval

    if cur is None and explicit_interval is None:
        # No currency and no period hint: treat as unparseable rather than guess.
        return None, None, None, None

    vals = [v for _, v in num_matches[:2]]
    lo, hi = _pair_or_single(vals)
    if hi is None:
        return None, None, cur, explicit_interval
    interval = explicit_interval
    if interval is None:
        if cur == "INR":
            interval = "year" if hi >= 300000 else "month"
        else:
            if hi <= 250:
                interval = "hour"
            elif hi <= 25000:
                interval = "month"
            else:
                interval = "year"
    return lo, hi, cur, interval


_INTERVAL_MULT = {"hour": 2080.0, "day": 220.0, "month": 12.0, "year": 1.0, None: 1.0}


def annual_inr(
    min_v: float | None,
    max_v: float | None,
    currency: str | None,
    interval: str | None,
    fx: dict[str, float],
) -> float | None:
    """Convert a salary range to the best (top-of-range) annual INR figure."""
    if currency is None:
        return None
    if currency == "INR":
        rate = 1.0
    else:
        rate = fx.get(f"{currency}_INR")
        if rate is None:
            rate = fx.get(currency)
    if rate is None:
        return None
    best = max([v for v in (min_v, max_v) if v is not None], default=None)
    if best is None:
        return None
    return best * _INTERVAL_MULT.get(interval or "year", 1.0) * rate


def norm_key(s: str | None) -> str:
    if not s:
        return ""
    return re.sub(r"[^a-z0-9]+", " ", s.lower()).strip()


def format_lpa(annual: float | None) -> str:
    if annual is None:
        return "-"
    return f"{annual / 100000:.1f} LPA"


def truncate(s: str, n: int) -> str:
    s = " ".join(str(s).split())
    return s if len(s) <= n else s[: max(0, n - 1)] + "~"
