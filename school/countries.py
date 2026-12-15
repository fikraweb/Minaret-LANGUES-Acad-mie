import json
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from django.utils import timezone

COUNTRIES = json.loads(Path(__file__).with_name("countries.json").read_text())


def residence_options(lang):
    """Use the same time-zone rules as the server when rendering the form."""
    now = timezone.now().replace(second=0, microsecond=0)
    return _options(lang, now)


@lru_cache(maxsize=6)
def _options(lang, now):
    result = {}
    for code, country in COUNTRIES.items():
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
