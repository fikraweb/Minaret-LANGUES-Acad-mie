"""Generate registration data from IANA zone.tab and Unicode CLDR (Babel 2.19)."""

import json
from pathlib import Path
from zoneinfo import ZoneInfo

from babel import Locale
from babel.dates import get_timezone_location

# Preferred zones when the device zone does not belong to the chosen country.
preferred = {
    "AU": "Australia/Sydney",
    "BR": "America/Sao_Paulo",
    "CA": "America/Toronto",
    "RU": "Europe/Moscow",
    "UA": "Europe/Kyiv",
    "UZ": "Asia/Tashkent",
}
zones = {"XK": ["Europe/Belgrade"], "BV": ["Etc/GMT-1"], "HM": ["Indian/Kerguelen"]}
for line in Path("/usr/share/zoneinfo/zone.tab").read_text().splitlines():
    if line and not line.startswith("#"):
        country, _, zone, *_ = line.split("\t")
        zones.setdefault(country, []).append(zone)
assert len(zones) == 250
catalog = {}
for code, names in sorted(zones.items()):
    names.sort(key=lambda z: z != preferred.get(code))
    catalog[code] = {"zones": names}
    for lang in ("ar", "fr", "en"):
        locale = Locale.parse(lang)
        cities = (
            [
                get_timezone_location(ZoneInfo(z), locale=locale, return_city=True)
                for z in names
            ]
            if len(names) > 1
            else []
        )
        catalog[code][lang] = [locale.territories[code], *cities]
path = Path(__file__).resolve().parents[1] / "school" / "countries.json"
path.write_text(
    "{\n"
    + ",\n".join(
        f'  "{k}": ' + json.dumps(v, ensure_ascii=False) for k, v in catalog.items()
    )
    + "\n}\n"
)
