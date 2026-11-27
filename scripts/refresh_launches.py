#!/usr/bin/env python3
"""Fetch live SpaceX launch data and write a compact data/launches.json.

Primary source: The Space Devs Launch Library 2 (ll.thespacedevs.com/2.2.0),
which is CORS-enabled and currently returns fresh 2026 schedules.

Official SpaceX mission page URLs are copied from Launch Library infoURLs
when present. This script never invents times, backup windows, or results.
Month/quarter/year NET placeholders are stored with their precision so the
app can avoid showing a fake clock time.
"""
from __future__ import annotations

import json
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "launches.json"
API = "https://ll.thespacedevs.com/2.2.0"
SPACEX_ID = 121
UA = "VAFB-Live/1.0 (https://github.com/cofcgrad95/vandenberg-live; personal dashboard)"
CTX = ssl.create_default_context()


def http_get(url: str, timeout: int = 45) -> tuple[int, dict, bytes]:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": UA,
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=CTX) as resp:
            return resp.status, dict(resp.headers), resp.read()
    except urllib.error.HTTPError as exc:
        body = exc.read() if exc.fp else b""
        return exc.code, dict(exc.headers or {}), body


def fetch_json(path: str, params: dict) -> dict:
    url = f"{API}{path}?{urllib.parse.urlencode(params)}"
    status, headers, body = http_get(url)
    if status == 429:
        retry = headers.get("Retry-After") or headers.get("retry-after") or "60"
        raise SystemExit(f"Launch Library 2 rate-limited (HTTP 429). Retry-After={retry}")
    if status != 200:
        snippet = body[:300].decode("utf-8", "replace")
        raise SystemExit(f"Launch Library 2 HTTP {status} for {url}: {snippet}")
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise SystemExit(f"Launch Library 2 returned non-JSON for {url}: {exc}") from exc


def abbreviate_pad(name: str | None) -> str | None:
    if not name:
        return None
    n = name.strip()
    replacements = {
        "Space Launch Complex 4E": "SLC-4E",
        "Space Launch Complex 4W": "SLC-4W",
        "Space Launch Complex 40": "SLC-40",
        "Space Launch Complex 41": "SLC-41",
        "Launch Complex 39A": "LC-39A",
        "Launch Complex 39B": "LC-39B",
        "Landing Zone 1": "LZ-1",
        "Landing Zone 2": "LZ-2",
        "Landing Zone 4": "LZ-4",
        "Landing Zone 40": "LZ-40",
        "SpaceX Space Launch Complex 4E": "SLC-4E",
    }
    if n in replacements:
        return replacements[n]
    import re
    m = re.search(r"(?:Space )?Launch Complex\s+([0-9]+[A-Z]?)", n, re.I)
    if m:
        num = m.group(1).upper()
        prefix = "LC" if num.startswith("39") else "SLC"
        return f"{prefix}-{num}"
    m = re.search(r"Landing Zone\s+([0-9A-Z]+)", n, re.I)
    if m:
        return f"LZ-{m.group(1).upper()}"
    return n


def classify_site(location_name: str | None, pad_name: str | None) -> tuple[str, str]:
    text = f"{location_name or ''} {pad_name or ''}".lower()
    if "vandenberg" in text or "vafb" in text:
        return "vandenberg", "Vandenberg SFB"
    if "starbase" in text or "boca chica" in text or "brownsville" in text:
        return "starbase", "Starbase"
    if any(s in text for s in (
        "cape canaveral", "kennedy space", "ccsfs", "ksc", "merritt",
        "florida", "cape kennedy",
    )):
        return "florida", "Florida"
    return "other", (location_name or "Unknown site")


def landing_summary(rocket: dict | None) -> dict:
    empty = {
        "label": None,
        "type": None,
        "location": None,
        "abbrev": None,
        "detail": None,
        "attempt": None,
        "success": None,
        "booster": None,
        "booster_flights": None,
        "stages": [],
    }
    if not rocket:
        return empty
    stages = rocket.get("launcher_stage") or []
    if not isinstance(stages, list):
        stages = []
    compact = []
    for stage in stages:
        landing = stage.get("landing") or {}
        loc = landing.get("location") or {}
        typ = landing.get("type") or {}
        launcher = stage.get("launcher") or {}
        compact.append({
            "type": typ.get("abbrev") or typ.get("name"),
            "type_name": typ.get("name"),
            "location": loc.get("name"),
            "abbrev": loc.get("abbrev"),
            "detail": landing.get("description"),
            "attempt": landing.get("attempt"),
            "success": landing.get("success"),
            "booster": launcher.get("serial_number"),
            "booster_flights": launcher.get("flights"),
            "flight_number": stage.get("launcher_flight_number"),
        })
    empty["stages"] = compact
    if not compact:
        return empty
    primary = compact[0]
    loc_name = primary.get("location") or ""
    abbrev = primary.get("abbrev")
    typ = (primary.get("type") or "") or ""
    typ_name = (primary.get("type_name") or "") or ""
    label = None
    if abbrev in {"OCISLY", "ASOG", "JRTI", "NCS", "PHX"} or "drone" in typ_name.lower() or typ == "ASDS":
        label = f"{abbrev or loc_name} droneship"
    elif loc_name.lower().startswith("landing zone") or (abbrev or "").startswith("LZ"):
        label = abbreviate_pad(loc_name) or abbrev or loc_name
    elif "expend" in typ_name.lower() or typ == "Ocean":
        label = "Expended"
    elif loc_name:
        label = abbrev or abbreviate_pad(loc_name) or loc_name
    empty.update({
        "label": label,
        "type": typ_name or typ,
        "location": loc_name or None,
        "abbrev": abbrev,
        "detail": primary.get("detail"),
        "attempt": primary.get("attempt"),
        "success": primary.get("success"),
        "booster": primary.get("booster"),
        "booster_flights": primary.get("booster_flights"),
    })
    return empty


def official_spacex_url(info_urls) -> str | None:
    if not isinstance(info_urls, list):
        return None
    scored = []
    for item in info_urls:
        if not isinstance(item, dict):
            continue
        url = item.get("url") or ""
        if "spacex.com" not in url:
            continue
        typ = ((item.get("type") or {}).get("name") or "").lower()
        priority = item.get("priority") or 0
        score = 0
        if typ == "official page" or "/launches/" in url:
            score += 100
        score += int(priority or 0)
        scored.append((score, url))
    if not scored:
        return None
    scored.sort(reverse=True)
    return scored[0][1]


def official_webcast(vid_urls) -> str | None:
    if not isinstance(vid_urls, list):
        return None
    for item in vid_urls:
        if not isinstance(item, dict):
            continue
        typ = ((item.get("type") or {}).get("name") or "").lower()
        url = item.get("url") or ""
        source = (item.get("source") or "").lower()
        if typ in {"official webcast", "official video"} and url:
            return url
        if "spacex" in source and url:
            return url
        if "spacex.com" in url:
            return url
    return None


def mission_name(full_name: str | None, mission: dict | None) -> str:
    raw = full_name or ""
    if " | " in raw:
        raw = raw.split(" | ", 1)[1].strip()
    if raw:
        return raw
    if mission and mission.get("name"):
        return mission["name"]
    return "Untitled mission"


PRECISE = {"second", "minute", "hour", "seconds", "minutes", "hours"}


def is_precise(precision_name: str | None, precision_abbrev: str | None) -> bool:
    names = f"{precision_name or ''} {precision_abbrev or ''}".strip().lower()
    if not names:
        return False
    tokens = {t.strip() for t in names.replace("/", " ").split() if t.strip()}
    return bool(tokens & PRECISE) or names in PRECISE


def confirmation(status_abbrev: str | None, precise: bool, spacex_url: str | None) -> tuple[bool, str]:
    st = (status_abbrev or "").upper()
    tentative_status = st in {"TBD", "TBC", "NET", "TBA"}
    if spacex_url and precise and not tentative_status:
        return True, "SpaceX-listed"
    return False, "Tentative"


def normalize(item: dict, kind: str) -> dict:
    pad = item.get("pad") or {}
    location = pad.get("location") or {}
    mission = item.get("mission") or {}
    rocket = item.get("rocket") or {}
    config = rocket.get("configuration") or {}
    status = item.get("status") or {}
    precision = item.get("net_precision") or {}
    orbit = mission.get("orbit") if isinstance(mission.get("orbit"), dict) else None
    site_id, site_name = classify_site(location.get("name"), pad.get("name"))
    landing = landing_summary(rocket)
    spacex_url = official_spacex_url(item.get("infoURLs"))
    precision_name = precision.get("name")
    precision_abbrev = precision.get("abbrev")
    precise = is_precise(precision_name, precision_abbrev)
    confirmed, confirmation_label = confirmation(status.get("abbrev"), precise, spacex_url)
    image = item.get("image")
    if isinstance(image, dict):
        image = image.get("image_url") or image.get("url")
    return {
        "id": item.get("id"),
        "slug": item.get("slug"),
        "name": mission_name(item.get("name"), mission),
        "full_name": item.get("name"),
        "vehicle": config.get("full_name") or config.get("name") or "Falcon 9",
        "net": item.get("net"),
        "window_start": item.get("window_start"),
        "window_end": item.get("window_end"),
        "precision": precision_name,
        "precision_abbrev": precision_abbrev,
        "precise": precise,
        "status": status.get("name"),
        "status_abbrev": status.get("abbrev"),
        "confirmed": confirmed,
        "confirmation_label": confirmation_label,
        "pad": pad.get("name"),
        "pad_abbrev": abbreviate_pad(pad.get("name")),
        "pad_latitude": pad.get("latitude"),
        "pad_longitude": pad.get("longitude"),
        "site": site_id,
        "site_name": site_name,
        "location_name": location.get("name"),
        "landing": landing.get("label"),
        "landing_type": landing.get("type"),
        "landing_location": landing.get("location"),
        "landing_abbrev": landing.get("abbrev"),
        "landing_detail": landing.get("detail"),
        "landing_success": landing.get("success"),
        "booster": landing.get("booster"),
        "booster_flights": landing.get("booster_flights"),
        "landing_stages": landing.get("stages") or [],
        "orbit": (orbit or {}).get("name") if orbit else (mission.get("orbit") if isinstance(mission.get("orbit"), str) else None),
        "mission_type": mission.get("type"),
        "description": mission.get("description"),
        "spacex_url": spacex_url,
        "webcast_url": official_webcast(item.get("vidURLs")),
        "webcast_live": item.get("webcast_live"),
        "image": image,
        "last_updated": item.get("last_updated"),
        "kind": kind,
    }


def load_existing() -> dict | None:
    if not OUT.exists():
        return None
    try:
        return json.loads(OUT.read_text())
    except (OSError, json.JSONDecodeError):
        return None


def main() -> int:
    upcoming_raw = fetch_json("/launch/upcoming/", {
        "lsp__id": SPACEX_ID,
        "limit": 50,
        "mode": "detailed",
    })
    # Brief pause to be kind to the free API.
    time.sleep(1)
    recent_raw = fetch_json("/launch/previous/", {
        "lsp__id": SPACEX_ID,
        "limit": 20,
        "mode": "detailed",
    })

    upcoming = [normalize(x, "upcoming") for x in upcoming_raw.get("results") or []]
    recent = [normalize(x, "recent") for x in recent_raw.get("results") or []]

    if not upcoming:
        existing = load_existing()
        if existing and existing.get("upcoming"):
            print("Launch Library 2 returned zero upcoming launches; leaving existing file in place.", file=sys.stderr)
            return 2
        raise SystemExit("Launch Library 2 returned zero upcoming SpaceX launches.")

    # Sanity: at least one 2026 (or later) timestamp should be present.
    years = set()
    for row in upcoming + recent:
        net = row.get("net") or ""
        if len(net) >= 4 and net[:4].isdigit():
            years.add(int(net[:4]))
    if years and max(years) < 2026:
        print(f"Warning: newest year in payload is {max(years)}; expected 2026+ data.", file=sys.stderr)

    payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "timezone": "America/Los_Angeles",
        "sources": [
            {
                "name": "The Space Devs Launch Library 2",
                "url": "https://ll.thespacedevs.com/2.2.0/",
                "role": "live schedule and landing data",
            },
            {
                "name": "SpaceX official launches",
                "url": "https://www.spacex.com/launches/",
                "role": "official mission pages and webcasts when a URL is listed",
            },
        ],
        "notes": [
            "Times are stored in UTC and displayed in America/Los_Angeles with a PST or PDT label.",
            "SpaceX-listed means Launch Library cites an official SpaceX mission page and a precise window; launches can still slip or scrub.",
            "Tentative / NET dates with day, month, quarter, or year precision are not shown as exact clock times.",
            "Visibility from Rosamond or Moorpark, CA is never promised.",
        ],
        "upcoming": upcoming,
        "recent": recent,
        "counts": {
            "upcoming": len(upcoming),
            "recent": len(recent),
            "upcoming_vandenberg": sum(1 for x in upcoming if x["site"] == "vandenberg"),
            "recent_vandenberg": sum(1 for x in recent if x["site"] == "vandenberg"),
        },
    }

    OUT.parent.mkdir(parents=True, exist_ok=True)
    tmp = OUT.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")
    tmp.replace(OUT)

    vafb = [x["name"] for x in upcoming if x["site"] == "vandenberg" and x["precise"]]
    print(f"Wrote {OUT} ({len(upcoming)} upcoming, {len(recent)} recent).")
    print("Precise upcoming Vandenberg:", ", ".join(vafb) or "(none)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
