from __future__ import annotations

import re
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import astropy.units as u
from astropy.coordinates import AltAz, CartesianRepresentation, EarthLocation, GCRS
from astropy.time import Time

OEM_FILE = Path("Artemis_II_OEM_2026_04_09_Post-ICPS-Sep_to_EI.asc")

# Milton, Ontario
LAT_DEG: float = 43.5183
LON_DEG: float = -79.8774
HEIGHT_M: float = 221.0

LOCAL_TZ = ZoneInfo("America/Toronto")


def az_to_compass(az_deg: float) -> str:
    dirs = [
        "N", "NNE", "NE", "ENE",
        "E", "ESE", "SE", "SSE",
        "S", "SSW", "SW", "WSW",
        "W", "WNW", "NW", "NNW",
    ]
    idx = round(az_deg / 22.5) % 16
    return dirs[idx]


def looks_like_epoch(token: str) -> bool:
    return bool(re.match(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", token))


def parse_oem(path: Path) -> tuple[dict[str, str], list[tuple[str, float, float, float, float, float, float]]]:
    metadata: dict[str, str] = {}
    rows: list[tuple[str, float, float, float, float, float, float]] = []

    with path.open("r", encoding="utf-8", errors="replace") as f:
        for raw in f:
            line = raw.strip()

            if not line or line.startswith("COMMENT"):
                continue

            if "=" in line:
                key, value = [x.strip() for x in line.split("=", 1)]
                metadata[key] = value
                continue

            parts = line.split()
            if len(parts) >= 7 and looks_like_epoch(parts[0]):
                try:
                    epoch = parts[0]
                    x = float(parts[1])
                    y = float(parts[2])
                    z = float(parts[3])
                    vx = float(parts[4])
                    vy = float(parts[5])
                    vz = float(parts[6])
                    rows.append((epoch, x, y, z, vx, vy, vz))
                except ValueError:
                    continue

    return metadata, rows


def main() -> None:
    if not OEM_FILE.exists():
        raise FileNotFoundError(f"OEM file not found: {OEM_FILE}")

    metadata, rows = parse_oem(OEM_FILE)

    if not rows:
        raise RuntimeError("No ephemeris rows found in the OEM file.")

    print("Metadata:")
    for key in ["OBJECT_NAME", "OBJECT_ID", "CENTER_NAME", "REF_FRAME", "TIME_SYSTEM"]:
        if key in metadata:
            print(f"  {key}: {metadata[key]}")
    print()

    location = EarthLocation(
        lat=LAT_DEG * u.Unit("deg"),
        lon=LON_DEG * u.Unit("deg"),
        height=HEIGHT_M * u.Unit("m"),
    )

    print(f"{'Local Time':<22} {'Dir':<5} {'Alt(deg)':<10} {'Above horizon?'}")
    print("-" * 60)

    for epoch_str, x, y, z, vx, vy, vz in rows:
        t = Time(epoch_str, format="isot", scale="utc")

        rep = CartesianRepresentation(
            x=x * u.Unit("km"),
            y=y * u.Unit("km"),
            z=z * u.Unit("km"),
        )

        sc = GCRS(rep, obstime=t)
        altaz = sc.transform_to(AltAz(obstime=t, location=location))

        az = float(altaz.az.to_value(u.Unit("deg")))
        alt = float(altaz.alt.to_value(u.Unit("deg")))

        direction = az_to_compass(az)
        above = "YES" if alt > 0 else "NO"

        local_dt = t.to_datetime(timezone=LOCAL_TZ)

        # Help static type checkers by normalizing to a real datetime
        if not isinstance(local_dt, datetime):
            local_dt = datetime.fromisoformat(str(local_dt))

        local_str = local_dt.strftime("%Y-%m-%d %I:%M %p")

        print(f"{local_str:<22} {direction:<5} {alt:>8.2f}   {above}")


if __name__ == "__main__":
    main()