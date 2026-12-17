import json
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from django.utils import timezone
from django.utils.translation import get_language

COUNTRIES = json.loads(Path(__file__).with_name("countries.json").read_text())


# Keep the full directory for existing families, including their time zones.
RESIDENCE_CODES = """
MA DZ TN LY EG MR
PS JO LB SY IQ SA AE QA KW BH OM YE
FR ES IT BE NL DE PT GB IE CH AT LU SE NO DK FI PL GR
US CA BR AU NZ TR IN CN JP KR MY ID
""".split()
for lang, label in {"ar": "فلسطين", "fr": "Palestine", "en": "Palestine"}.items():
    COUNTRIES["PS"][lang][0] = label


def country_name(code):
    country = COUNTRIES.get(code.strip().upper())
    if not country:
        return code
    return country.get(get_language(), country["fr"])[0]


def residence_options(lang):
    """Use the same time-zone rules as the server when rendering the form."""
    now = timezone.now().replace(second=0, microsecond=0)
    return _options(lang, now)


@lru_cache(maxsize=6)
def _options(lang, now):
    result = {}
    for code in RESIDENCE_CODES:
        country = COUNTRIES[code]
        label, *cities = country[lang]
        zones = []
        for i, name in enumerate(country["zones"]):
            offset = now.astimezone(ZoneInfo(name)).utcoffset()
            zones.append(
                dict(
                    id=name,
                    city=cities[i] if cities else "",
                    minutes=int(offset.total_seconds() / 60),
                )
            )
        result[code] = dict(label=label, zones=zones)
    return result
