# calendly-booking-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/calendly-booking-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/calendly-booking-doctor/issues)

A zero-dependency Python CLI that audits a Calendly
invitee and event export CSV offline. Calendly will
happily export a double-booked host, two meetings with no
buffer between them, a canceled invitee who never
rebooked, a guest booked for 1am their time, an empty
intake form, a disposable email address, a reschedule
loop, and a Saturday booking nobody meant to offer, and
none of it shows up until the no-show. Calendly's own
reporting charts the bookings as recorded. This tool
audits the export itself for the contradictions:
overlapping times, cancellations that never came back,
timezone risk, missing answers, and bookings outside
working hours.

It runs on your own machine, in CI, or inside a cleanup
script, with no account, no API token and no network. No
invitee data leaves the machine, which matters when the
file carries guest names and email addresses.

## Try it in your browser

No install needed:
[aamirtechs.github.io/calendly-booking-doctor](https://aamirtechs.github.io/calendly-booking-doctor/)
runs the audit in your browser with the bundled sample
loaded. The browser demo uses fixed time zone offsets.
For daylight saving adjustments, use the Python CLI with
local time zone data. Nothing is uploaded.

## Install

Requires Python 3.9 or newer. No dependencies beyond the
standard library.

```bash
pip install calendly-booking-doctor
```

Or run it straight from the source checkout:

```bash
python3 calendly_booking_doctor.py examples/sample.csv --as-of 2026-12-21
```

## Input

One booking per row, as Calendly exports it. The only
required column is one of `Start Time`, `Invitee Email`,
or `Event Type`; a file with none of them is rejected
with exit 2. Optional columns the checks use when
present: `Event ID`, `End Time`, `Invitee Name`,
`Invitee Time Zone`, `Canceled`, `Status`, `Host`,
`Created`, `Location`, and intake columns. Intake answers
are read from `Answer 1`, `Answer 2`, and similar answer
or response columns, or from one combined `Questions and
Answers` column; question columns alone also count as
intake cells when no answer columns exist, and question
text is never counted as an answer when they do. Extra
columns are ignored, so a full export works as-is. An
optional column that is absent entirely switches its
checks off instead of flagging every row.

Header matching is case-insensitive, and underscores,
hyphens, and parentheses fold to spaces, so `Start Time`,
`start_time`, and `START-TIME` all match, and common
aliases work too: `Event Name` for event type, `Email`
for invitee email, `Timezone` for invitee time zone,
`Organizer` for host, `Booked At` for created, and so on.

Dates accept ISO 8601 and common export forms. A value
with an explicit UTC offset or Z is converted to UTC so
every booking is compared on one clock. A value with no
offset is taken as written, on the host clock. The host
clock defaults to UTC; `--host-utc-offset` moves it, for
example `-8` for a host on Pacific standard time.

Invitee time zones accept an explicit offset (`UTC+05:30`,
`GMT-8`, `+02:00`), a zone name (`America/New_York`,
`Asia/Karachi`), or an abbreviation (`PST`, `CET`). An
explicit offset in the export always wins. For named
zones the CLI uses Python's `zoneinfo` to look up the
offset at the start of each booking. For example,
`America/New_York` uses UTC-04:00 in July 2026 and
UTC-05:00 in December 2026.

Past, upcoming, and completed are judged as of now by
default. `--as-of YYYY-MM-DD` pins the audit date, which
is how the bundled samples are run below so their numbers
never drift.

## Usage

```bash
# Audit an invitee export (exit 1 if any error is found)
python3 calendly_booking_doctor.py invitees-export.csv

# CI gate: fail on warnings too
python3 calendly_booking_doctor.py export.csv --strict

# A 15 minute buffer and a 08:00 to 18:00 working day
python3 calendly_booking_doctor.py export.csv --buffer-minutes 15 --work-start 08:00 --work-end 18:00

# Host on Pacific time, so invitee local times shift right
python3 calendly_booking_doctor.py export.csv --host-utc-offset -8

# Machine-readable findings for a fixing spreadsheet
python3 calendly_booking_doctor.py export.csv --format csv --out findings.csv
python3 calendly_booking_doctor.py export.csv --json

# Read from stdin
cat invitees.csv | python3 calendly_booking_doctor.py -
```

| Flag | Default | Meaning |
| --- | --- | --- |
| `csv_file` | required | Calendly invitee CSV path, or `-` for stdin |
| `--format text\|json\|csv` | `text` | Report format; csv is one finding per row |
| `--json` | off | Shortcut for `--format json` |
| `--check` | off | CI gate: exit 1 when any error is found |
| `--strict` | off | Exit 1 on warnings as well as errors |
| `--fail-on error\|warning\|never` | `error` | Fail level; `--strict` and `--check` override it |
| `--buffer-minutes MINUTES` | `10` | Minimum gap between meetings on one host calendar; 0 switches the check off |
| `--work-start HH:MM` | `09:00` | Working day start for the outside-hours check |
| `--work-end HH:MM` | `17:00` | Working day end for the outside-hours check |
| `--host-utc-offset HOURS` | `0` | Host clock UTC offset, for invitee local time |
| `--min-lead-hours HOURS` | `1` | Bookings made closer than this to the start are flagged |
| `--max-lead-days DAYS` | `90` | Bookings made further out than this are flagged |
| `--as-of YYYY-MM-DD` | now | Judge past, upcoming, and completed as of this date |
| `--verbose` | off | Show every finding, not just examples |
| `--max-examples N` | `5` | Example findings per check code in text mode |
| `--out FILE` | stdout | Write the report to a file |

Exit codes: 0 clean at the fail level, 1 findings at or
above the fail level, 2 file or usage error (missing
file, bad flag values, or no Start Time, Invitee Email,
or Event Type column, so the file is not a Calendly
invitee export).

## Example

Real output from the bundled messy sample
(`examples/sample.csv`, 37 data rows, one of them
malformed, so 36 bookings), first 45 lines:

```text
calendly-booking-doctor 1.0.0
Bookings: 36  Active: 29  Canceled: 7  Completed: 0  Upcoming: 26
Audit date: 2026-12-21 00:00  Buffer: 10 minutes  Working hours: 09:00 to 17:00  Host clock: UTC+00:00
Health score: 54/100
Errors: 12  Warnings: 24
Cancellation rate: 19.4% (7 of 36)
Unique invitees: 29  Repeat invitees: 4  Double bookings: 1  No buffer: 1
Median duration: 30 minutes
Median booking lead time: 244 hours

Cancellation rate by event type:
event type                    bookings  canceled     rate
Discovery Call                      20         4    20.0%
Product Demo                        10         0     0.0%
Intro Call                           5         3    60.0%
(no event type)                      1         0     0.0%

Cancellation rate by weekday:
weekday                       bookings  canceled     rate
Monday                               6         1    16.7%
Tuesday                              9         2    22.2%
Wednesday                            7         1    14.3%
Thursday                             8         3    37.5%
Friday                               3         0     0.0%
Saturday                             1         0     0.0%

Bookings per host:
host                  bookings  active  canceled  errors  warnings
Ana Ruiz                    35      28         7      11        22
Tom Reed                     1       1         0       0         2

Per-booking health table (riskiest first):
booking  event type           invitee                  start             errors  warnings  score risk
102      Product Demo         omar@beta.example        2026-12-22 10:15       1         0     10 MEDIUM
104      Discovery Call       jon@delta.example        2026-12-23 11:00       1         0     10 MEDIUM
105      Discovery Call       lena@epsilon.example                            1         0     10 MEDIUM
106      Discovery Call       sam@zeta.example                                1         0     10 MEDIUM
107      Discovery Call       not-an-email             2026-12-24 10:00       1         0     10 MEDIUM
108      Discovery Call       Ken Ito                  2026-12-24 12:00       1         0     10 MEDIUM
114      Product Demo         leo@nu.example           2026-12-29 10:00       1         0     10 MEDIUM
125      Discovery Call       uma@lambda.example       2026-12-31 10:00       1         0     10 MEDIUM
126      Discovery Call       vic@tau.example          2026-12-31 12:00       1         0     10 MEDIUM
101      Discovery Call       al@omega.example         2027-01-06 10:00       1         0     10 MEDIUM
133      Discovery Call       bea@alpha.example        2027-01-06 12:00       1         0     10 MEDIUM
109      Discovery Call       test@mailinator.com      2026-12-25 10:00       0         3      9 MEDIUM
```

Every finding then prints grouped by code, with the
booking id and what is wrong. The sample exits 1. Its 12
errors and 24 warnings cover nearly every check in the
tool: a double booking, an end before its start, a
missing start, an unreadable date, an invalid and a
missing email, a booking created after it started, two
canceled flag and status contradictions, a duplicate
booking id, an unreadable canceled flag, and a malformed
row, plus warnings for no buffer, a cancellation that
never rebooked, repeat cancellations, a three-cancel
reschedule loop, an Intro Call canceling 60 percent of
the time, a 1am invitee local start, unknown and missing
time zones, blank intake answers, a disposable email, a
placeholder name, outside-hours and Saturday bookings,
short and long lead times, a same-day duplicate, a past
event still marked active, and missing end time, event
type, and duration slips.

The other bundled samples:

* `examples/clean.csv`: 8 bookings, 0 errors, 0 warnings,
  health 100/100, exit 0. It covers two hosts, three
  event types, a completed meeting, and a cancellation
  the invitee rebooked the next day, which is exactly the
  shape that should not be flagged.
* `examples/warnings-only.csv`: 13 bookings, 0 errors, 12
  warnings (no buffer, canceled and never rebooked,
  missing intake answers, a disposable email, a missing
  name, outside working hours, a Saturday booking, a 2am
  invitee local start, a missing time zone, short and
  long lead times, and a same-day duplicate), health
  82/100, exit 0 by default and exit 1 with `--strict`.

## What it checks

Errors:

* `double-booking`: two active bookings overlap on the
  same host calendar. With no host column every booking
  reads as one calendar, and the report says so. A
  missing end time assumes 30 minutes.
* `end-before-start`: the end time is before the start.
* `missing-start-time`: a booking with no start time.
* `invalid-timestamp`: a start, end, or created value
  that does not parse as a date.
* `missing-invitee-email`, `invalid-invitee-email`: no
  email, so no confirmation or reminder can reach the
  invitee, or an address that does not parse.
* `created-after-start`: the booking was created after
  the event started.
* `status-contradiction`: the canceled flag and the
  status disagree, so one report counts a meeting that
  is not happening.
* `invalid-canceled-flag`: a canceled value that is not
  true or false.
* `empty-booking-id`, `duplicate-booking-id`: a row with
  no id, reported by row number, or the same id exported
  twice.
* `malformed-row`: more or fewer cells than the header,
  the sign of an unquoted comma shifting the columns. The
  row is skipped and reported.

Warnings:

* `no-buffer`: consecutive active bookings on one host
  calendar with less than `--buffer-minutes` (default 10)
  between them. Touching meetings count; exactly the
  buffer does not.
* `canceled-never-rebooked`: an invitee canceled and has
  no later active booking. The lead went quiet.
* `repeat-cancellations`: an invitee canceled twice with
  no completed meeting and nothing rebooked.
* `reschedule-loop`: an invitee canceled three or more
  times. The stronger cancellation finding replaces the
  weaker ones, so one invitee is flagged once per story.
* `high-cancellation-rate`: an event type canceling 40
  percent or more of at least five bookings.
* `invitee-timezone-risk`: the booking starts before 7am
  or at or after 10pm invitee local time, or the invitee
  sits nine or more hours from the host clock. The CLI
  includes the invitee's UTC offset in the finding.
* `missing-invitee-timezone`, `unknown-invitee-timezone`:
  no time zone recorded, or one the audit cannot read.
* `missing-intake-answers`: blank intake answers on an
  active booking, so the host has to ask cold.
* `disposable-invitee-email`: a throwaway email domain,
  where reminders and follow-up go to die.
* `missing-invitee-name`, `placeholder-invitee-name`: no
  name, or a name like Test that smells like a test
  booking.
* `outside-working-hours`: an active booking starting
  before `--work-start`, ending after `--work-end`, or
  crossing midnight.
* `weekend-booking`: an active booking starting on a
  Saturday or Sunday.
* `short-lead-time`, `long-lead-time`: booked closer
  than `--min-lead-hours` (default 1) to the start, so
  the host may not see it, or further out than
  `--max-lead-days` (default 90), the bookings people
  forget.
* `duplicate-same-day`: the same invitee booked the same
  event type twice on one day.
* `past-event-still-active`: the event ended before the
  audit date but the status still says active; it was
  never completed, canceled, or marked no-show.
* `missing-end-time`, `zero-duration`, `long-duration`:
  no end time, a zero minute meeting, or a booking over
  four hours.
* `missing-event-type`, `missing-host`: an active
  booking that cannot be grouped or owned.
* `invalid-status`: a status the audit does not know.

The summary also prints active, canceled, completed, and
upcoming counts, the overall cancellation rate,
cancellation rate by event type and by weekday, unique
and repeat invitees, double booking and no-buffer counts,
median duration and booking lead time, bookings per host,
a per-booking health table ranked riskiest first (risk
score 10 per error and 3 per warning; HIGH at 20 or
more, MEDIUM at 6 or more), and findings by code.

## Health score

```text
health = max(0, 100 - (100 * errors + 20 * warnings) // bookings)
```

One error per booking scores 0. A clean file scores 100.
The score is a triage number for comparing exports over
time, not a grade.

## Judgment calls

* Canceled bookings skip the checks that only matter for
  a meeting that will happen: overlap, buffer, working
  hours, weekends, intake, timezone risk, and lead time.
  A canceled Saturday booking is history, not a problem.
* One cancellation finding per invitee, by strength:
  three or more cancels is a reschedule loop, two with
  nothing completed or rebooked is repeat cancellations,
  one with no later active booking is never rebooked.
  Flagging all three would triple-count one story.
* Rebooked means an active booking starting after the
  canceled one. A completed meeting before the cancel
  does not rescue it.
* When the export has a host column, the CLI and browser
  reports include the booking count, cancellation rate,
  never-rebooked invitees, and reschedule loops for each
  host calendar. Rebooking and loop counts are evaluated
  within that calendar; a loop can also count as never
  rebooked. Empty host cells form a `(no host)` group.
  Without the column there is no new text section or
  `by_host_cancellations` JSON field.
* With no host column, overlap and buffer checks treat
  every booking as one host calendar and the report says
  so, because a single-person Calendly export has no
  host column and double bookings still matter there.
* A missing end time assumes 30 minutes for overlap and
  buffer checks, and is flagged on its own. Skipping the
  booking would hide real double bookings.
* The CLI reads local time zone data offline. If a zone
  or the database is unavailable, it falls back to the
  built-in standard-time estimates. These estimates and
  abbreviations ignore daylight saving shifts. A zone
  missing from both sources is reported as unknown.
* Start times with no offset read as the host clock,
  which defaults to UTC. If your export is already in
  host local time, pass `--host-utc-offset` once and the
  invitee local times come out right.
* Thresholds are strict: exactly the buffer, exactly at
  the working-hours boundary, and exactly at a lead-time
  limit are not flagged. All thresholds are flags.
* Optional columns that are absent entirely switch their
  checks off: no created column means no lead-time
  findings, and likewise for host, time zone, intake,
  status, and the rest.
* The audit date defaults to now, and `--as-of` pins it,
  so a scheduled export can be re-audited later with the
  same answer.

## Development

```bash
python3 -m unittest discover -s tests
```

The suite covers the samples in `examples/` and requires
no third-party packages. Tests for specific time zone
transitions skip when the relevant zone data is missing.

## License

MIT. Copyright (c) 2026 Amir Hussain.
