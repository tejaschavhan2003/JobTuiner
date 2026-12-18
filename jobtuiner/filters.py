"""Hard filters: title/role family, location (onsite cities vs remote), salary floor, age."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .textutil import days_since

FAMILY_ORDER = ("devops", "linux", "swe")

FAMILY_PATTERNS = {
    "devops": r"(?<![a-z0-9])(?:devops|dev ops|sre|site reliability|platform engineer|platform engineering|cloud engineer|cloud infrastructure|infrastructure engineer|infrastructure|build and release|release engineer|production engineer|systems engineer|system engineer|kubernetes|k8s|observability|devsecops|automation engineer)(?![a-z0-9])",
    "linux": r"(?<![a-z0-9])(?:linux|system administrator|systems administrator|sysadmin|sys admin|system admin|systems admin|unix|server administrator|network administrator|it administrator)(?![a-z0-9])",
    "swe": r"(?<![a-z0-9])(?:software engineer|software developer|software development|sde|swe|full stack|fullstack|full-stack|backend|back end|back-end|frontend|front end|front-end|web developer|web engineer|application developer|application engineer|programmer|member of technical staff|graduate software|associate software)(?![a-z0-9])",
}

FAMILY_LABELS = {
    "devops": "DevOps Engineer",
    "linux": "Linux & Infrastructure Engineer",
    "swe": "Software Engineer - Full Stack",
}

_REMOTE_WORDS = re.compile(
    r"(?<![a-z])(remote|anywhere|worldwide|work from home|wfh|distributed|telecommute)(?![a-z])",
    re.IGNORECASE,
)

# A remote job restricted to one of these Indian cities still needs the user to be there.
_INDIA_REMOTE_CITIES = (
    "bangalore", "bengaluru", "hyderabad", "delhi", "new delhi", "noida", "gurgaon",
    "gurugram", "chennai", "kolkata", "ahmedabad", "jaipur", "indore", "coimbatore",
    "kochi", "chandigarh", "mohali",
)


def _phrase_regex(term: str) -> str:
    body = r"\s+".join(re.escape(p) for p in term.lower().split())
    return r"(?<![a-z0-9])" + body + r"(?![a-z0-9])"


@dataclass
class FilterRules:
    families: tuple[str, ...]
    onsite_cities: tuple[str, ...]
    exclude_res: list[re.Pattern]
    family_res: dict[str, re.Pattern]
    remote_restrict_res: list[re.Pattern]
    remote_allow_res: list[re.Pattern]
    salary_floor_inr: float
    max_age_days: int

    @classmethod
    def from_config(cls, cfg: dict) -> "FilterRules":
        f = cfg.get("filters", {})
        families = tuple(f.get("role_families", ["swe", "devops", "linux"]))
        cities = tuple(c.lower() for c in f.get("onsite_cities", []))
        exclude = [re.compile(_phrase_regex(t), re.IGNORECASE) for t in f.get("title_exclude", [])]
        family_res = {
            fam: re.compile(FAMILY_PATTERNS[fam], re.IGNORECASE) for fam in FAMILY_ORDER
        }
        restrict = [
            re.compile(_phrase_regex(t), re.IGNORECASE) for t in f.get("remote_restrict_geo", [])
        ]
        allow = [re.compile(_phrase_regex(t), re.IGNORECASE) for t in f.get("remote_allow_geo", [])]
        return cls(
            families=families,
            onsite_cities=cities,
            exclude_res=exclude,
            family_res=family_res,
            remote_restrict_res=restrict,
            remote_allow_res=allow,
            salary_floor_inr=float(f.get("salary_floor_inr", 0)),
            max_age_days=int(cfg.get("general", {}).get("max_age_days", 45)),
        )


def is_remote_location(location: str | None, remote_flag: bool = False, workplace: str | None = None) -> bool:
    if remote_flag:
        return True
    if workplace and str(workplace).lower().strip() == "remote":
        return True
    return bool(_REMOTE_WORDS.search(location or ""))


def classify_title(title: str, rules: FilterRules) -> tuple[str | None, str]:
    """Return (family, reject_reason). Empty reject_reason means accepted."""
    t = (title or "").lower()
    for pat in rules.exclude_res:
        if pat.search(t):
            return None, "title_excluded"
    for fam in FAMILY_ORDER:
        if rules.family_res[fam].search(t):
            if fam in rules.families:
                return fam, ""
            return None, "family_not_enabled"
    return None, "title_no_family"


def evaluate_location(location: str | None, remote: bool, rules: FilterRules) -> tuple[bool, str]:
    text = (location or "").lower()
    if any(city in text for city in rules.onsite_cities):
        return True, ""
    if not remote:
        return False, "location_onsite_not_allowed"
    # remote but tied to a specific Indian city we cannot work from
    for city in _INDIA_REMOTE_CITIES:
        if city in text and not any(c in text for c in rules.onsite_cities):
            return False, "location_remote_city_restricted"
    if any(p.search(text) for p in rules.remote_allow_res):
        return True, ""
    if any(p.search(text) for p in rules.remote_restrict_res):
        return False, "location_remote_restricted"
    return True, ""


def evaluate_job(
    *,
    title: str,
    location: str | None,
    remote: bool,
    posted_at: str | None,
    salary_annual_inr: float | None,
    rules: FilterRules,
) -> tuple[bool, str, str | None]:
    """Apply all hard filters.

    Returns (eligible, reject_reason, role_family).
    """
    family, reason = classify_title(title, rules)
    if reason:
        return False, reason, None
    loc_ok, loc_reason = evaluate_location(location, remote, rules)
    if not loc_ok:
        return False, loc_reason, family
    if salary_annual_inr is not None and salary_annual_inr < rules.salary_floor_inr:
        return False, "salary_below_floor", family
    age = days_since(posted_at)
    if age is not None and age > rules.max_age_days:
        return False, "too_old", family
    return True, "", family


def derive_family_from_text(text: str, fallback: str = "swe") -> str:
    """Pick a role family from JD text when the title was ambiguous."""
    t = (text or "").lower()
    devops = len(re.findall(FAMILY_PATTERNS["devops"], t))
    linux = len(re.findall(FAMILY_PATTERNS["linux"], t))
    swe = len(re.findall(FAMILY_PATTERNS["swe"], t))
    best = max((("devops", devops), ("linux", linux), ("swe", swe)), key=lambda x: x[1])
    return best[0] if best[1] > 0 else fallback
