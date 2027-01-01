"""Turn an Apple Health export.xml into a daily table (one row per day).

Usage:
    python src/build_daily.py data/raw/apple_health_export/export.xml data/processed/daily.csv

- Sum-type metrics (steps, distance, flights, active energy) are summed per
  day for each phone, and the phone with the highest total is kept. This
  avoids counting the same steps twice on days when two phones overlapped.
- Average-type metrics (walking speed, step length, headphone dB) are averaged.
- Sleep proxy: for each night, the longest stretch with no step records
  between 18:00 and 16:00 the next day. Step records under MIN_STEPS are
  ignored so that picking up the phone at night doesn't break the stretch.
"""
import sys
import csv
import collections
from datetime import datetime, timedelta
import xml.etree.ElementTree as ET

UNIVERSITY_START = "2022-09-26"   # first week of classes at Sabancı
MIN_STEPS = 20

SUM = {
    "HKQuantityTypeIdentifierStepCount": "steps",
    "HKQuantityTypeIdentifierDistanceWalkingRunning": "distance_km",
    "HKQuantityTypeIdentifierFlightsClimbed": "flights",
    "HKQuantityTypeIdentifierActiveEnergyBurned": "active_kcal",
}
AVG = {
    "HKQuantityTypeIdentifierWalkingSpeed": "walking_speed_kmh",
    "HKQuantityTypeIdentifierWalkingStepLength": "step_length_cm",
    "HKQuantityTypeIdentifierHeadphoneAudioExposure": "headphone_db",
}


def parse(ts):
    """'2023-01-05 10:00:00 +0300' -> local datetime (time zone part dropped)."""
    return datetime.strptime(ts[:19], "%Y-%m-%d %H:%M:%S")


def hours(dt, day):
    """Hours after midnight of `day`, so 01:30 on the next day -> 25.5."""
    return round((dt - datetime.fromisoformat(day)).total_seconds() / 3600, 2)


def read_export(path):
    sums = collections.defaultdict(lambda: collections.defaultdict(float))
    avgs = collections.defaultdict(list)
    moves = []  # (start, end) of step records with at least MIN_STEPS steps

    for _, el in ET.iterparse(path):
        if el.tag != "Record":
            continue
        t = el.get("type")
        if t in SUM or t in AVG:
            start = parse(el.get("startDate"))
            day = start.date().isoformat()
            value = float(el.get("value"))
            unit = el.get("unit")
            if t in SUM:
                if unit == "mi":
                    value *= 1.609344
                if unit == "m":
                    value /= 1000
                sums[(day, SUM[t])][el.get("sourceName")] += value
                if t == "HKQuantityTypeIdentifierStepCount" and value >= MIN_STEPS:
                    moves.append((start, parse(el.get("endDate"))))
            else:
                if unit == "m/s":
                    value *= 3.6
                if unit == "m":
                    value *= 100
                if unit == "mi/hr":
                    value *= 1.609344
                if unit == "in":
                    value *= 2.54
                avgs[(day, AVG[t])].append(value)
        el.clear()
    return sums, avgs, moves


def sleep_windows(days, moves):
    """Longest no-movement gap each night: bedtime -> day d, wake -> day d+1."""
    moves.sort()
    bed, wake, rest = {}, {}, {}
    i = 0
    for d in days:
        base = datetime.fromisoformat(d)
        lo, hi = base + timedelta(hours=18), base + timedelta(hours=40)
        while i < len(moves) and moves[i][1] < lo:
            i += 1
        j, points = i, [lo]
        while j < len(moves) and moves[j][0] <= hi:
            points += [moves[j][0], moves[j][1]]
            j += 1
        points.append(hi)
        gaps = [(points[k + 1] - points[k], points[k], points[k + 1])
                for k in range(0, len(points) - 1, 2)]
        if not gaps:
            continue
        length, start, end = max(gaps)
        # skip nights where the gap touches the window edges or is too short
        if start != lo and end != hi and length >= timedelta(hours=3):
            bed[d] = hours(start, d)
            next_day = (base + timedelta(days=1)).date().isoformat()
            wake[next_day] = hours(end, next_day)
            rest[next_day] = round(length.total_seconds() / 3600, 2)
    return bed, wake, rest


def main(src, out):
    sums, avgs, moves = read_export(src)
    days = sorted({d for d, _ in sums} | {d for d, _ in avgs})
    bed, wake, rest = sleep_windows(days, moves)

    columns = ["date", "weekday", *SUM.values(), *AVG.values(),
               "bedtime", "wake_time", "rest_hours", "university"]
    with open(out, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(columns)
        for d in days:
            row = [d, datetime.fromisoformat(d).strftime("%a")]
            for m in SUM.values():
                per_phone = sums.get((d, m))
                row.append(round(max(per_phone.values()), 2) if per_phone else "")
            for m in AVG.values():
                vals = avgs.get((d, m))
                row.append(round(sum(vals) / len(vals), 2) if vals else "")
            row += [bed.get(d, ""), wake.get(d, ""), rest.get(d, "")]
            row.append(int(d >= UNIVERSITY_START))
            w.writerow(row)
    print(f"wrote {len(days)} days -> {out}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
