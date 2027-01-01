"""Add academic calendar labels to the daily table.

Usage:
    python src/label_days.py

Reads  data/processed/daily.csv, data/calendar/semesters.csv, data/calendar/holidays.csv
Writes data/processed/daily_labeled.csv (university period only)

New columns:
    semester   e.g. 2023-Fall (empty during breaks)
    week       week of the semester, week 1 = the week classes start
    period     midterm1 (weeks 7-8), midterm2 (weeks 10-11), finals,
               regular (other teaching weeks), break (between semesters)
    holiday    1 on official holidays (Republic Day, Bayram, spring break...)
"""
import pandas as pd

UNIVERSITY_START = "2022-09-26"

days = pd.read_csv("data/processed/daily.csv", parse_dates=["date"])
days = days[days["date"] >= UNIVERSITY_START].copy()

semesters = pd.read_csv("data/calendar/semesters.csv",
                        parse_dates=["classes_start", "finals_start", "finals_end"])
holidays = pd.read_csv("data/calendar/holidays.csv", parse_dates=["start", "end"])

days["semester"] = ""
days["week"] = pd.NA
days["period"] = "break"

for _, s in semesters.iterrows():
    in_semester = (days["date"] >= s.classes_start) & (days["date"] <= s.finals_end)
    # week 1 starts on the Monday of the week classes begin
    first_monday = s.classes_start - pd.Timedelta(days=s.classes_start.weekday())
    week = (days["date"] - first_monday).dt.days // 7 + 1

    days.loc[in_semester, "semester"] = s.semester
    days.loc[in_semester, "week"] = week[in_semester]

    teaching = in_semester & (days["date"] < s.finals_start)
    days.loc[teaching, "period"] = "regular"
    days.loc[teaching & week.between(7, 8), "period"] = "midterm1"
    days.loc[teaching & week.between(10, 11), "period"] = "midterm2"
    days.loc[in_semester & (days["date"] >= s.finals_start), "period"] = "finals"

days["holiday"] = 0
for _, h in holidays.iterrows():
    days.loc[days["date"].between(h.start, h.end), "holiday"] = 1

keep = ["date", "weekday", "steps", "distance_km", "flights", "headphone_db",
        "bedtime", "wake_time", "rest_hours", "semester", "week", "period", "holiday"]
days[keep].to_csv("data/processed/daily_labeled.csv", index=False)
print(days["period"].value_counts().to_string())
