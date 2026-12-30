import csv
import io
import json
import os
import subprocess
import sys
import unittest
from datetime import datetime, time, timedelta, timezone
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import calendly_booking_doctor as doctor

AS_OF = datetime(2026, 12, 21)
ROOT = os.path.join(os.path.dirname(__file__), "..")

HEADER = ["Event ID", "Event Type", "Start Time", "End Time",
          "Invitee Name", "Invitee Email",
          "Invitee Time Zone", "Canceled", "Status", "Host",
          "Created", "Question 1", "Answer 1",
          "Question 2", "Answer 2"]

BASE = {
    "Event ID": "1", "Event Type": "Discovery Call",
    "Start Time": "2026-12-22 10:00",
    "End Time": "2026-12-22 10:30",
    "Invitee Name": "Maya Chen",
    "Invitee Email": "maya@acme.example",
    "Invitee Time Zone": "Europe/London",
    "Canceled": "false", "Status": "Confirmed",
    "Host": "Ana Ruiz", "Created": "2026-12-15 09:00",
    "Question 1": "Goal?", "Answer 1": "Grow",
    "Question 2": "When?", "Answer 2": "Soon",
}


def make_csv(rows, header=HEADER):
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=header,
                            extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        merged = dict(BASE)
        merged.update(row)
        writer.writerow({k: merged.get(k, "") for k in header})
    return buffer.getvalue()


def audit(rows, header=HEADER, **opts):
    bookings, parse_findings, present, _ = \
        doctor.parse_csv_text(make_csv(rows, header), AS_OF)
    merged = doctor.default_opts()
    merged.update(opts)
    findings = parse_findings + doctor.audit(
        bookings, present, AS_OF, merged)
    return bookings, findings, present


def codes(rows, header=HEADER, **opts):
    return [f.code for f in audit(rows, header, **opts)[1]]


def run_cli(*args, stdin=None):
    return subprocess.run(
        [sys.executable,
         os.path.join(ROOT, "calendly_booking_doctor.py")]
        + list(args),
        capture_output=True, text=True, input=stdin)


class ParsingTests(unittest.TestCase):
    def test_iso_date(self):
        self.assertEqual(doctor.parse_timestamp("2026-12-22"),
                         datetime(2026, 12, 22))

    def test_iso_timestamp(self):
        self.assertEqual(
            doctor.parse_timestamp("2026-12-22 10:30:15"),
            datetime(2026, 12, 22, 10, 30, 15))

    def test_iso_t_and_z(self):
        self.assertEqual(
            doctor.parse_timestamp("2026-12-22T10:30:00Z"),
            datetime(2026, 12, 22, 10, 30))

    def test_offset_converted_to_utc(self):
        self.assertEqual(
            doctor.parse_timestamp("2026-12-22 15:30+05:00"),
            datetime(2026, 12, 22, 10, 30))

    def test_negative_offset_converted(self):
        self.assertEqual(
            doctor.parse_timestamp("2026-12-22 05:30-05:00"),
            datetime(2026, 12, 22, 10, 30))

    def test_us_date_ampm(self):
        self.assertEqual(
            doctor.parse_timestamp("12/22/2026 2:30 PM"),
            datetime(2026, 12, 22, 14, 30))

    def test_day_month_name(self):
        self.assertEqual(
            doctor.parse_timestamp("22 Dec 2026 10:30"),
            datetime(2026, 12, 22, 10, 30))

    def test_month_day_name(self):
        self.assertEqual(doctor.parse_timestamp("Dec 22 2026"),
                         datetime(2026, 12, 22))

    def test_bad_date_none(self):
        self.assertIsNone(doctor.parse_timestamp("next Friday"))

    def test_empty_date_none(self):
        self.assertIsNone(doctor.parse_timestamp("  "))

    def test_canceled_true_words(self):
        for word in ("true", "True", "yes", "1", "canceled"):
            self.assertTrue(doctor.parse_canceled(word), word)

    def test_canceled_false_words(self):
        for word in ("false", "no", "0", ""):
            self.assertFalse(doctor.parse_canceled(word), word)

    def test_canceled_unreadable(self):
        self.assertIsNone(doctor.parse_canceled("maybe"))

    def test_status_aliases(self):
        self.assertEqual(doctor.normalize_status("Confirmed"),
                         "active")
        self.assertEqual(doctor.normalize_status("Cancelled"),
                         "canceled")
        self.assertEqual(doctor.normalize_status("No Show"),
                         "no-show")
        self.assertEqual(doctor.normalize_status("whatever"), "")

    def test_timezone_utc_offset(self):
        self.assertEqual(
            doctor.parse_timezone_offset("UTC+05:30"), 5.5)

    def test_timezone_gmt_negative(self):
        self.assertEqual(
            doctor.parse_timezone_offset("GMT-8"), -8.0)

    def test_timezone_bare_offset(self):
        self.assertEqual(
            doctor.parse_timezone_offset("+02:00"), 2.0)

    def test_timezone_name(self):
        self.assertEqual(
            doctor.parse_timezone_offset("America/New_York"), -5)

    def test_timezone_name_karachi(self):
        self.assertEqual(
            doctor.parse_timezone_offset("Asia/Karachi"), 5)

    def test_timezone_abbreviation(self):
        self.assertEqual(doctor.parse_timezone_offset("PST"), -8)

    def test_timezone_parenthetical(self):
        self.assertEqual(
            doctor.parse_timezone_offset(
                "America/New_York (EST)"), -5)

    def test_timezone_unknown(self):
        self.assertIsNone(
            doctor.parse_timezone_offset("Mars/Olympus"))

    def test_timezone_empty(self):
        self.assertIsNone(doctor.parse_timezone_offset(""))

    def test_valid_email(self):
        self.assertTrue(doctor.valid_email("maya@acme.example"))
        self.assertTrue(
            doctor.valid_email("maya.chen+tag@sub.acme.co.uk"))

    def test_invalid_email(self):
        for bad in ("not-an-email", "maya@", "@acme.example",
                    "maya@acme", "maya acme@example.com"):
            self.assertFalse(doctor.valid_email(bad), bad)

    def test_email_domain(self):
        self.assertEqual(
            doctor.email_domain("Maya@Mailinator.com"),
            "mailinator.com")

    def test_format_offset(self):
        self.assertEqual(doctor.format_offset(5.5), "UTC+05:30")
        self.assertEqual(doctor.format_offset(-8), "UTC-08:00")
        self.assertEqual(doctor.format_offset(0), "UTC+00:00")

    def test_parse_clock(self):
        self.assertEqual(doctor.parse_clock("09:30"),
                         time(9, 30))

    def test_parse_clock_bad(self):
        with self.assertRaises(Exception):
            doctor.parse_clock("25:00")

    def test_header_folding(self):
        self.assertEqual(
            doctor.normalize_header("Invitee_Time-Zone (x)"),
            "invitee time zone x")


class HeaderTests(unittest.TestCase):
    def test_alias_headers(self):
        header = ["ID", "Event Name", "Start", "End", "Name",
                  "Email", "Timezone", "Cancelled", "Organizer",
                  "Booked At"]
        rows = [{"ID": "9", "Event Name": "Demo",
                 "Start": "2026-12-22 10:00",
                 "End": "2026-12-22 10:30",
                 "Name": "Maya Chen",
                 "Email": "maya@acme.example",
                 "Timezone": "Europe/London",
                 "Cancelled": "false",
                 "Organizer": "Ana Ruiz",
                 "Booked At": "2026-12-15 09:00"}]
        bookings, findings, present = audit(rows, header)
        self.assertEqual(findings, [])
        self.assertEqual(bookings[0].event_type, "Demo")

    def test_snake_case_headers(self):
        header = ["event_type", "start_time", "invitee_email"]
        rows = [{"event_type": "Demo",
                 "start_time": "2026-12-22 10:00",
                 "invitee_email": "maya@acme.example"}]
        bookings, _, _ = audit(rows, header)
        self.assertEqual(bookings[0].start,
                         datetime(2026, 12, 22, 10, 0))

    def test_no_recognizable_columns_rejected(self):
        with self.assertRaises(doctor.InputError):
            doctor.parse_csv_text("Foo,Bar\n1,2\n", AS_OF)

    def test_empty_file_rejected(self):
        with self.assertRaises(doctor.InputError):
            doctor.parse_csv_text("", AS_OF)

    def test_malformed_row_reported_and_skipped(self):
        text = make_csv([{}]) + "2,only,three\n"
        bookings, findings, _, rows = \
            doctor.parse_csv_text(text, AS_OF)
        self.assertEqual(len(bookings), 1)
        self.assertEqual(rows, 2)
        self.assertEqual([f.code for f in findings],
                         ["malformed-row"])

    def test_blank_rows_ignored(self):
        text = make_csv([{}]) + "\n\n"
        bookings, findings, _, _ = \
            doctor.parse_csv_text(text, AS_OF)
        self.assertEqual(len(bookings), 1)
        self.assertEqual(findings, [])

    def test_absent_optional_columns_switch_checks_off(self):
        header = ["Event Type", "Start Time"]
        rows = [{"Event Type": "Demo",
                 "Start Time": "2026-12-22 10:00"}]
        self.assertEqual(codes(rows, header), [])

    def test_question_columns_not_counted_as_answers(self):
        # Question text is present, answers are filled:
        # no intake finding.
        self.assertNotIn("missing-intake-answers", codes([{}]))

    def test_combined_questions_answers_column(self):
        header = ["Event Type", "Start Time",
                  "Invitee Email", "Questions and Answers"]
        rows = [{"Event Type": "Demo",
                 "Start Time": "2026-12-22 10:00",
                 "Invitee Email": "maya@acme.example",
                 "Questions and Answers": ""}]
        self.assertIn("missing-intake-answers",
                      codes(rows, header))


class IdentityTests(unittest.TestCase):
    def test_clean_base_row(self):
        self.assertEqual(codes([{}]), [])

    def test_missing_event_type(self):
        self.assertIn("missing-event-type",
                      codes([{"Event Type": ""}]))

    def test_missing_invitee_name(self):
        self.assertIn("missing-invitee-name",
                      codes([{"Invitee Name": ""}]))

    def test_placeholder_name(self):
        self.assertIn("placeholder-invitee-name",
                      codes([{"Invitee Name": "Test"}]))

    def test_missing_email_is_error(self):
        _, findings, _ = audit([{"Invitee Email": ""}])
        match = [f for f in findings
                 if f.code == "missing-invitee-email"]
        self.assertEqual(match[0].severity, "error")

    def test_invalid_email(self):
        self.assertIn("invalid-invitee-email",
                      codes([{"Invitee Email": "nope"}]))

    def test_disposable_email(self):
        self.assertIn(
            "disposable-invitee-email",
            codes([{"Invitee Email": "x@yopmail.com"}]))

    def test_missing_host_active(self):
        self.assertIn("missing-host", codes([{"Host": ""}]))

    def test_missing_host_canceled_quiet(self):
        self.assertNotIn(
            "missing-host",
            codes([{"Host": "", "Canceled": "true",
                    "Status": "Canceled"},
                   {"Event ID": "2",
                    "Start Time": "2026-12-23 10:00",
                    "End Time": "2026-12-23 10:30"}]))

    def test_empty_booking_id(self):
        self.assertIn("empty-booking-id",
                      codes([{"Event ID": ""}]))

    def test_duplicate_booking_id(self):
        rows = [{}, {"Start Time": "2026-12-23 10:00",
                     "End Time": "2026-12-23 10:30",
                     "Invitee Email": "omar@beta.example"}]
        self.assertIn("duplicate-booking-id", codes(rows))


class StatusTests(unittest.TestCase):
    def test_invalid_canceled_flag(self):
        self.assertIn("invalid-canceled-flag",
                      codes([{"Canceled": "maybe"}]))

    def test_invalid_status_warning(self):
        self.assertIn("invalid-status",
                      codes([{"Status": "Pending-ish"}]))

    def test_canceled_true_status_active(self):
        rows = [{"Canceled": "true", "Status": "Confirmed"},
                {"Event ID": "2",
                 "Start Time": "2026-12-23 10:00",
                 "End Time": "2026-12-23 10:30"}]
        self.assertIn("status-contradiction", codes(rows))

    def test_canceled_false_status_canceled(self):
        self.assertIn(
            "status-contradiction",
            codes([{"Canceled": "false",
                    "Status": "Canceled"}]))

    def test_status_only_canceled(self):
        header = [h for h in HEADER if h != "Canceled"]
        rows = [{"Status": "Canceled"}]
        bookings, findings, _ = audit(rows, header)
        self.assertTrue(bookings[0].is_canceled)

    def test_past_event_still_active(self):
        rows = [{"Start Time": "2026-12-18 10:00",
                 "End Time": "2026-12-18 10:30",
                 "Created": "2026-12-11 09:00"}]
        self.assertIn("past-event-still-active", codes(rows))

    def test_past_completed_quiet(self):
        rows = [{"Start Time": "2026-12-18 10:00",
                 "End Time": "2026-12-18 10:30",
                 "Created": "2026-12-11 09:00",
                 "Status": "Completed"}]
        self.assertEqual(codes(rows), [])

    def test_past_no_status_column_quiet(self):
        header = [h for h in HEADER if h != "Status"]
        rows = [{"Start Time": "2026-12-18 10:00",
                 "End Time": "2026-12-18 10:30",
                 "Created": "2026-12-11 09:00"}]
        self.assertEqual(codes(rows, header), [])


class TimeTests(unittest.TestCase):
    def test_missing_start(self):
        self.assertIn("missing-start-time",
                      codes([{"Start Time": ""}]))

    def test_invalid_start(self):
        self.assertIn("invalid-timestamp",
                      codes([{"Start Time": "next Friday"}]))

    def test_invalid_end(self):
        self.assertIn("invalid-timestamp",
                      codes([{"End Time": "whenever"}]))

    def test_invalid_created(self):
        self.assertIn("invalid-timestamp",
                      codes([{"Created": "someday"}]))

    def test_missing_end_active(self):
        self.assertIn("missing-end-time",
                      codes([{"End Time": ""}]))

    def test_end_before_start(self):
        self.assertIn(
            "end-before-start",
            codes([{"End Time": "2026-12-22 09:30"}]))

    def test_zero_duration(self):
        self.assertIn(
            "zero-duration",
            codes([{"End Time": "2026-12-22 10:00"}]))

    def test_long_duration(self):
        found = codes([{"Start Time": "2026-12-22 09:00",
                        "End Time": "2026-12-22 14:00"}])
        self.assertIn("long-duration", found)

    def test_created_after_start(self):
        self.assertIn(
            "created-after-start",
            codes([{"Created": "2026-12-22 11:00"}]))

    def test_outside_hours_early(self):
        self.assertIn(
            "outside-working-hours",
            codes([{"Start Time": "2026-12-22 08:00",
                    "End Time": "2026-12-22 08:30"}]))

    def test_outside_hours_late_end(self):
        self.assertIn(
            "outside-working-hours",
            codes([{"Start Time": "2026-12-22 16:45",
                    "End Time": "2026-12-22 17:15"}]))

    def test_work_start_boundary_quiet(self):
        self.assertEqual(
            codes([{"Start Time": "2026-12-22 09:00",
                    "End Time": "2026-12-22 09:30"}]), [])

    def test_work_end_boundary_quiet(self):
        self.assertEqual(
            codes([{"Start Time": "2026-12-22 16:30",
                    "End Time": "2026-12-22 17:00"}]), [])

    def test_custom_work_hours(self):
        rows = [{"Start Time": "2026-12-22 08:00",
                 "End Time": "2026-12-22 08:30"}]
        self.assertEqual(
            codes(rows, work_start=time(7, 0)), [])

    def test_weekend_booking(self):
        self.assertIn(
            "weekend-booking",
            codes([{"Start Time": "2026-12-26 10:00",
                    "End Time": "2026-12-26 10:30"}]))

    def test_canceled_weekend_quiet(self):
        rows = [{"Start Time": "2026-12-26 10:00",
                 "End Time": "2026-12-26 10:30",
                 "Canceled": "true", "Status": "Canceled"},
                {"Event ID": "2",
                 "Start Time": "2026-12-28 10:00",
                 "End Time": "2026-12-28 10:30"}]
        self.assertNotIn("weekend-booking", codes(rows))


class TimezoneRiskTests(unittest.TestCase):
    def timezone_risks(self, start, zone="America/New_York", **opts):
        rows = [{"Start Time": start, "Invitee Time Zone": zone}]
        header = ["Start Time", "Invitee Time Zone"]
        _, findings, _ = audit(rows, header=header, **opts)
        return [f.message for f in findings
                if f.code == "invitee-timezone-risk"]

    def require_zone(self, zone):
        try:
            from zoneinfo import ZoneInfo
            ZoneInfo(zone)
        except (ImportError, KeyError):
            self.skipTest("no timezone data for " + zone)

    def test_new_york_summer_and_winter(self):
        self.require_zone("America/New_York")
        for date, offset in [("2026-07-10", "UTC-04:00"),
                             ("2026-12-10", "UTC-05:00")]:
            with self.subTest(date=date):
                message, = self.timezone_risks(date + " 09:00")
                self.assertIn(offset, message)
        # Exactly 07:00 in July, still 06:00 in December.
        self.assertEqual(self.timezone_risks("2026-07-10 11:00"), [])
        self.assertTrue(self.timezone_risks("2026-12-10 11:00"))

    def test_dst_transitions_use_the_booking_instant(self):
        self.require_zone("America/New_York")
        for start, clock, offset in [
                ("2026-03-08T06:59Z", "01:59", "UTC-05:00"),
                ("2026-03-08T07:00Z", "03:00", "UTC-04:00"),
                ("2026-11-01T05:30Z", "01:30", "UTC-04:00"),
                ("2026-11-01T06:30Z", "01:30", "UTC-05:00")]:
            with self.subTest(start=start):
                message, = self.timezone_risks(start)
                self.assertIn(clock, message)
                self.assertIn(offset, message)

    def test_host_clock_only_applies_to_naive_starts(self):
        self.require_zone("America/New_York")
        for start in ("2026-03-08 12:30", "2026-03-08T07:00Z",
                      "2026-03-08 07:00 UTC", "2026-03-08 07:00 GMT",
                      "2026-03-08T09:00+02:00"):
            with self.subTest(start=start):
                message, = self.timezone_risks(
                    start, "America/New_York (EST)", host_utc_offset=5.5)
                self.assertIn("03:00", message)
                self.assertIn("UTC-04:00", message)

    def test_aware_booking_start_keeps_its_instant(self):
        start = datetime(2026, 7, 10, 11, tzinfo=timezone(timedelta(hours=2)))
        booking = doctor.Booking(row=2, timezone_raw="UTC-04:00",
                                 dates={"start": start})
        opts = doctor.default_opts()
        opts["host_utc_offset"] = 5.5
        findings = doctor.audit([booking], {"timezone"}, AS_OF, opts)
        risk, = [f for f in findings if f.code == "invitee-timezone-risk"]
        self.assertIn("starts at 05:00", risk.message)

    def test_named_zone_spellings(self):
        self.require_zone("America/New_York")
        for zone in ("america/new york", "EST (America/New_York)"):
            with self.subTest(zone=zone):
                message, = self.timezone_risks("2026-07-10 09:00", zone)
                self.assertIn("UTC-04:00", message)

    def test_iana_etc_gmt_is_not_an_explicit_offset(self):
        self.require_zone("Etc/GMT+5")
        message, = self.timezone_risks("2026-07-10 10:00", "Etc/GMT+5")
        self.assertIn("UTC-05:00", message)

    def test_non_hour_daylight_offset(self):
        self.require_zone("Australia/Adelaide")
        message, = self.timezone_risks(
            "2026-01-15 13:00", "Australia/Adelaide")
        self.assertIn("23:30", message)
        self.assertIn("UTC+10:30", message)

    def test_explicit_offset_wins_over_named_zone(self):
        message, = self.timezone_risks(
            "2026-07-10 11:00", "America/New_York (UTC-05:30)")
        self.assertIn("starts at 05:30", message)
        self.assertIn("UTC-05:30", message)

    def test_explicit_offset_after_slash(self):
        for zone in ("PST/UTC-08:00", "Pacific/GMT-8"):
            with self.subTest(zone=zone):
                message, = self.timezone_risks("2026-07-01T09:30Z", zone)
                self.assertIn("starts at 01:30", message)
                self.assertIn("UTC-08:00", message)

    def test_standard_offset_without_zoneinfo(self):
        with patch.object(doctor, "ZoneInfo", None, create=True):
            message, = self.timezone_risks("2026-07-10 11:00")
        self.assertIn("06:00", message)
        self.assertIn("UTC-05:00", message)

    def test_standard_offset_without_zone_data(self):
        with patch.object(doctor, "ZoneInfo",
                          side_effect=KeyError, create=True):
            message, = self.timezone_risks("2026-07-10 11:00")
        self.assertIn("06:00", message)
        self.assertIn("UTC-05:00", message)

    def test_early_local_start(self):
        self.assertIn(
            "invitee-timezone-risk",
            codes([{"Invitee Time Zone":
                    "America/Los_Angeles"}]))

    def test_late_local_start(self):
        rows = [{"Start Time": "2026-12-22 16:00",
                 "End Time": "2026-12-22 16:30",
                 "Invitee Time Zone": "Asia/Tokyo"}]
        self.assertIn("invitee-timezone-risk", codes(rows))

    def test_far_timezone_even_at_ok_hour(self):
        # 10:00 UTC is 22:00 in Auckland and 12 hours away.
        rows = [{"Invitee Time Zone": "Pacific/Auckland"}]
        self.assertIn("invitee-timezone-risk", codes(rows))

    def test_near_timezone_quiet(self):
        self.assertEqual(
            codes([{"Invitee Time Zone": "Europe/Berlin"}]),
            [])

    def test_explicit_offset_timezone(self):
        rows = [{"Invitee Time Zone": "UTC-08:00"}]
        self.assertIn("invitee-timezone-risk", codes(rows))

    def test_host_offset_shifts_local(self):
        # Host at UTC-8, invitee in Los Angeles: same clock.
        rows = [{"Invitee Time Zone": "America/Los_Angeles"}]
        self.assertNotIn(
            "invitee-timezone-risk",
            codes(rows, host_utc_offset=-8.0))

    def test_missing_timezone(self):
        self.assertIn("missing-invitee-timezone",
                      codes([{"Invitee Time Zone": ""}]))

    def test_unknown_timezone(self):
        self.assertIn(
            "unknown-invitee-timezone",
            codes([{"Invitee Time Zone": "Mars/Olympus"}]))

    def test_canceled_timezone_risk_quiet(self):
        rows = [{"Invitee Time Zone": "America/Los_Angeles",
                 "Canceled": "true", "Status": "Canceled"},
                {"Event ID": "2",
                 "Start Time": "2026-12-23 10:00",
                 "End Time": "2026-12-23 10:30"}]
        self.assertNotIn("invitee-timezone-risk", codes(rows))


class IntakeAndLeadTests(unittest.TestCase):
    def test_missing_one_answer(self):
        self.assertIn("missing-intake-answers",
                      codes([{"Answer 2": ""}]))

    def test_missing_all_answers(self):
        _, findings, _ = audit([{"Answer 1": "",
                                 "Answer 2": ""}])
        match = [f for f in findings
                 if f.code == "missing-intake-answers"]
        self.assertIn("2 of 2", match[0].message)

    def test_canceled_intake_quiet(self):
        rows = [{"Answer 1": "", "Answer 2": "",
                 "Canceled": "true", "Status": "Canceled"},
                {"Event ID": "2",
                 "Start Time": "2026-12-23 10:00",
                 "End Time": "2026-12-23 10:30"}]
        self.assertNotIn("missing-intake-answers", codes(rows))

    def test_short_lead(self):
        self.assertIn(
            "short-lead-time",
            codes([{"Created": "2026-12-22 09:30"}]))

    def test_lead_exactly_min_quiet(self):
        self.assertEqual(
            codes([{"Created": "2026-12-22 09:00"}]), [])

    def test_long_lead(self):
        self.assertIn(
            "long-lead-time",
            codes([{"Created": "2026-08-01 09:00"}]))

    def test_lead_exactly_max_quiet(self):
        # 2026-09-23 10:00 is exactly 90 days before start.
        self.assertEqual(
            codes([{"Created": "2026-09-23 10:00"}]), [])

    def test_custom_lead_limits(self):
        rows = [{"Created": "2026-12-22 08:00"}]
        self.assertIn("short-lead-time",
                      codes(rows, min_lead_hours=4.0))


class OverlapTests(unittest.TestCase):
    def second(self, start, end, **kw):
        row = {"Event ID": "2", "Start Time": start,
               "End Time": end,
               "Invitee Email": "omar@beta.example",
               "Invitee Name": "Omar Ali"}
        row.update(kw)
        return row

    def test_double_booking(self):
        rows = [{}, self.second("2026-12-22 10:15",
                                "2026-12-22 10:45")]
        self.assertIn("double-booking", codes(rows))

    def test_double_booking_is_error(self):
        rows = [{}, self.second("2026-12-22 10:15",
                                "2026-12-22 10:45")]
        _, findings, _ = audit(rows)
        match = [f for f in findings
                 if f.code == "double-booking"]
        self.assertEqual(match[0].severity, "error")

    def test_different_hosts_no_double(self):
        rows = [{}, self.second("2026-12-22 10:15",
                                "2026-12-22 10:45",
                                Host="Tom Reed")]
        self.assertNotIn("double-booking", codes(rows))

    def test_no_host_column_one_calendar(self):
        header = [h for h in HEADER if h != "Host"]
        rows = [{}, self.second("2026-12-22 10:15",
                                "2026-12-22 10:45")]
        self.assertIn("double-booking", codes(rows, header))

    def test_canceled_overlap_ignored(self):
        rows = [{}, self.second("2026-12-22 10:15",
                                "2026-12-22 10:45",
                                Canceled="true",
                                Status="Canceled")]
        self.assertNotIn("double-booking", codes(rows))

    def test_touching_is_buffer_not_double(self):
        rows = [{}, self.second("2026-12-22 10:30",
                                "2026-12-22 11:00")]
        found = codes(rows)
        self.assertNotIn("double-booking", found)
        self.assertIn("no-buffer", found)

    def test_buffer_gap_flagged(self):
        rows = [{}, self.second("2026-12-22 10:35",
                                "2026-12-22 11:05")]
        self.assertIn("no-buffer", codes(rows))

    def test_buffer_exactly_min_quiet(self):
        rows = [{}, self.second("2026-12-22 10:40",
                                "2026-12-22 11:10")]
        self.assertEqual(codes(rows), [])

    def test_buffer_zero_switches_off(self):
        rows = [{}, self.second("2026-12-22 10:30",
                                "2026-12-22 11:00")]
        self.assertEqual(codes(rows, buffer_minutes=0), [])

    def test_custom_buffer(self):
        rows = [{}, self.second("2026-12-22 10:45",
                                "2026-12-22 11:15")]
        self.assertIn("no-buffer",
                      codes(rows, buffer_minutes=30))

    def test_missing_end_assumes_30_minutes(self):
        rows = [{"End Time": ""},
                self.second("2026-12-22 10:15",
                            "2026-12-22 10:45")]
        self.assertIn("double-booking", codes(rows))

    def test_duplicate_same_day(self):
        rows = [{}, {"Event ID": "2",
                     "Start Time": "2026-12-22 14:00",
                     "End Time": "2026-12-22 14:30"}]
        self.assertIn("duplicate-same-day", codes(rows))

    def test_same_invitee_different_type_quiet(self):
        rows = [{}, {"Event ID": "2",
                     "Event Type": "Product Demo",
                     "Start Time": "2026-12-22 14:00",
                     "End Time": "2026-12-22 14:30"}]
        self.assertNotIn("duplicate-same-day", codes(rows))

    def test_same_invitee_different_day_quiet(self):
        rows = [{}, {"Event ID": "2",
                     "Start Time": "2026-12-23 10:00",
                     "End Time": "2026-12-23 10:30"}]
        self.assertNotIn("duplicate-same-day", codes(rows))


class CancellationTests(unittest.TestCase):
    def canceled(self, id_, day, email="nora@fox.example"):
        return {"Event ID": id_,
                "Start Time": "2026-12-%02d 10:00" % day,
                "End Time": "2026-12-%02d 10:30" % day,
                "Invitee Email": email,
                "Invitee Name": "Nora Fox",
                "Canceled": "true", "Status": "Canceled"}

    def test_canceled_never_rebooked(self):
        self.assertIn("canceled-never-rebooked",
                      codes([self.canceled("1", 22)]))

    def test_rebooked_quiet(self):
        rows = [self.canceled("1", 22),
                {"Event ID": "2",
                 "Start Time": "2026-12-23 10:00",
                 "End Time": "2026-12-23 10:30",
                 "Invitee Email": "nora@fox.example",
                 "Invitee Name": "Nora Fox",
                 "Created": "2026-12-22 11:00"}]
        self.assertNotIn("canceled-never-rebooked",
                         codes(rows))

    def test_active_before_cancel_is_not_rebook(self):
        rows = [{"Event ID": "1",
                 "Start Time": "2026-12-18 10:00",
                 "End Time": "2026-12-18 10:30",
                 "Invitee Email": "nora@fox.example",
                 "Invitee Name": "Nora Fox",
                 "Status": "Completed",
                 "Created": "2026-12-11 09:00"},
                self.canceled("2", 22)]
        # Completed meeting exists, but the cancel still
        # never rebooked.
        self.assertIn("canceled-never-rebooked", codes(rows))

    def test_repeat_cancellations(self):
        rows = [self.canceled("1", 22),
                self.canceled("2", 23)]
        found = codes(rows)
        self.assertIn("repeat-cancellations", found)
        self.assertNotIn("canceled-never-rebooked", found)

    def test_repeat_with_completed_quiet(self):
        rows = [self.canceled("1", 22),
                self.canceled("2", 23),
                {"Event ID": "3",
                 "Start Time": "2026-12-18 10:00",
                 "End Time": "2026-12-18 10:30",
                 "Invitee Email": "nora@fox.example",
                 "Invitee Name": "Nora Fox",
                 "Status": "Completed",
                 "Created": "2026-12-11 09:00"}]
        self.assertNotIn("repeat-cancellations", codes(rows))

    def test_reschedule_loop_three(self):
        rows = [self.canceled("1", 22),
                self.canceled("2", 23),
                self.canceled("3", 24)]
        found = codes(rows)
        self.assertIn("reschedule-loop", found)
        self.assertNotIn("repeat-cancellations", found)
        self.assertNotIn("canceled-never-rebooked", found)

    def test_two_cancels_not_a_loop(self):
        rows = [self.canceled("1", 22),
                self.canceled("2", 23)]
        self.assertNotIn("reschedule-loop", codes(rows))

    def test_loop_even_when_rebooked(self):
        rows = [self.canceled("1", 22),
                self.canceled("2", 23),
                self.canceled("3", 24),
                {"Event ID": "4",
                 "Start Time": "2026-12-28 10:00",
                 "End Time": "2026-12-28 10:30",
                 "Invitee Email": "nora@fox.example",
                 "Invitee Name": "Nora Fox",
                 "Created": "2026-12-24 11:00"}]
        self.assertIn("reschedule-loop", codes(rows))

    def test_high_cancellation_rate(self):
        rows = [self.canceled("1", 22, "a@x.example"),
                self.canceled("2", 23, "b@x.example")]
        for index, day in enumerate((24, 28, 29)):
            rows.append({
                "Event ID": str(index + 3),
                "Start Time": "2026-12-%02d 12:00" % day,
                "End Time": "2026-12-%02d 12:30" % day,
                "Invitee Email": "c%d@x.example" % index,
                "Invitee Name": "Guest %d" % index,
                "Created": "2026-12-15 09:00"})
        self.assertIn("high-cancellation-rate", codes(rows))

    def test_high_rate_needs_five_bookings(self):
        rows = [self.canceled("1", 22, "a@x.example"),
                self.canceled("2", 23, "b@x.example")]
        self.assertNotIn("high-cancellation-rate",
                         codes(rows))

    def test_low_rate_quiet(self):
        rows = [self.canceled("1", 22, "a@x.example")]
        for index, day in enumerate((23, 24, 28, 29)):
            rows.append({
                "Event ID": str(index + 2),
                "Start Time": "2026-12-%02d 12:00" % day,
                "End Time": "2026-12-%02d 12:30" % day,
                "Invitee Email": "c%d@x.example" % index,
                "Invitee Name": "Guest %d" % index,
                "Created": "2026-12-15 09:00"})
        self.assertNotIn("high-cancellation-rate",
                         codes(rows))


class SummaryTests(unittest.TestCase):
    def summarize(self, rows, header=HEADER):
        bookings, findings, present = audit(rows, header)
        return doctor.summarize(bookings, findings, present,
                                AS_OF)

    def test_health_clean(self):
        self.assertEqual(self.summarize([{}])["health"], 100)

    def test_health_formula(self):
        summary = self.summarize(
            [{"Invitee Email": ""}, {"Event ID": "2",
             "Start Time": "2026-12-23 10:00",
             "End Time": "2026-12-23 10:30",
             "Invitee Name": ""}])
        # 1 error, 1 warning over 2 bookings.
        self.assertEqual(summary["health"],
                         100 - (100 + 20) // 2)

    def test_health_floored_at_zero(self):
        summary = self.summarize([{"Invitee Email": "bad",
                                   "Start Time": "",
                                   "Event ID": ""}])
        self.assertEqual(summary["health"], 0)

    def test_cancellation_rate_by_type(self):
        rows = [{}, {"Event ID": "2",
                     "Start Time": "2026-12-23 10:00",
                     "End Time": "2026-12-23 10:30",
                     "Invitee Email": "omar@beta.example",
                     "Canceled": "true",
                     "Status": "Canceled"}]
        summary = self.summarize(rows)
        entry = summary["by_event_type"][0]
        self.assertEqual(entry["cancellation_rate"], 50.0)

    def test_cancellations_are_counted_separately_per_host(self):
        rows = [
            {"Event ID": str(n), "Host": host,
             "Invitee Email": invitee + "@team.example",
             "Start Time": "2026-12-%02d 10:00" % (n + 10),
             "End Time": "2026-12-%02d 10:30" % (n + 10),
             "Canceled": "true" if canceled else "false",
             "Status": "Canceled" if canceled else "Confirmed"}
            for n, (host, invitee, canceled) in enumerate([
                ("Ana Ruiz", "loop", True),
                ("ana  ruiz", "loop", True),
                ("Ana Ruiz", "loop", True),
                ("Ana Ruiz", "quiet", True),
                ("Bo Patel", "loop", True),
                ("Bo Patel", "other", False),
                ("Ana Ruiz", "loop", False),
            ], start=12)
        ]
        bookings, findings, present = audit(rows)
        summary = doctor.summarize(bookings, findings, present,
                                   AS_OF)
        expected = [
            {"host": "Ana Ruiz", "bookings": 5, "canceled": 4,
             "cancellation_rate": 80.0, "never_rebooked": 1,
             "reschedule_loops": 1},
            {"host": "Bo Patel", "bookings": 2, "canceled": 1,
             "cancellation_rate": 50.0, "never_rebooked": 1,
             "reschedule_loops": 0},
        ]
        payload = json.loads(doctor.render_json(summary, findings,
                                               AS_OF))
        self.assertEqual(payload["summary"]["by_host_cancellations"],
                         expected)
        text = doctor.render_text(summary, findings,
                                  doctor.default_opts(),
                                  AS_OF, present)
        heading = text.splitlines().index("Cancellations by host:")
        self.assertEqual(text.splitlines()[heading + 2].split(),
                         ["Ana", "Ruiz", "5", "4", "80.0%", "1", "1"])
        self.assertEqual(text.splitlines()[heading + 3].split(),
                         ["Bo", "Patel", "2", "1", "50.0%", "1", "0"])

    def test_cancellation_breakdown_is_absent_without_host_column(self):
        header = [column for column in HEADER if column != "Host"]
        rows = [{"Canceled": "true", "Status": "Canceled"}]
        bookings, findings, present = audit(rows, header)
        summary = doctor.summarize(bookings, findings, present,
                                   AS_OF)
        payload = json.loads(doctor.render_json(summary, findings,
                                               AS_OF))
        self.assertNotIn("by_host_cancellations", payload["summary"])
        text = doctor.render_text(summary, findings,
                                  doctor.default_opts(),
                                  AS_OF, present)
        self.assertNotIn("Cancellations by host:", text)
        self.assertIn("Bookings per host:", text)
        self.assertIn("Note: no host column", text)

    def test_cancellation_rate_by_weekday(self):
        summary = self.summarize([{}])  # Tuesday 2026-12-22
        self.assertEqual(summary["by_weekday"][0]["name"],
                         "Tuesday")

    def test_unique_and_repeat_invitees(self):
        rows = [{}, {"Event ID": "2",
                     "Start Time": "2026-12-23 10:00",
                     "End Time": "2026-12-23 10:30"}]
        summary = self.summarize(rows)
        self.assertEqual(summary["unique_invitees"], 1)
        self.assertEqual(summary["repeat_invitees"], 1)

    def test_median_duration_and_lead(self):
        summary = self.summarize([{}])
        self.assertEqual(summary["median_duration_minutes"],
                         30)
        self.assertEqual(summary["median_lead_hours"], 169.0)

    def test_risk_levels(self):
        self.assertEqual(doctor.risk_level(20), "HIGH")
        self.assertEqual(doctor.risk_level(6), "MEDIUM")
        self.assertEqual(doctor.risk_level(3), "LOW")

    def test_render_text_sections(self):
        bookings, findings, present = audit([{}])
        summary = doctor.summarize(bookings, findings,
                                   present, AS_OF)
        text = doctor.render_text(summary, findings,
                                  doctor.default_opts(),
                                  AS_OF, present)
        self.assertIn("Health score: 100/100", text)
        self.assertIn("Cancellation rate by event type:", text)
        self.assertIn("Cancellation rate by weekday:", text)
        self.assertIn("No findings", text)

    def test_render_json_shape(self):
        bookings, findings, present = audit([{}])
        summary = doctor.summarize(bookings, findings,
                                   present, AS_OF)
        payload = json.loads(doctor.render_json(
            summary, findings, AS_OF))
        self.assertEqual(payload["tool"],
                         "calendly-booking-doctor")
        self.assertEqual(payload["summary"]["health"], 100)
        self.assertEqual(len(payload["bookings"]), 1)

    def test_render_csv_header(self):
        bookings, findings, present = audit(
            [{"Invitee Email": ""}])
        text = doctor.render_csv(findings)
        self.assertTrue(text.startswith(
            "severity,code,booking_id,invitee,row,message"))


class SampleTests(unittest.TestCase):
    def run_sample(self, name, *extra):
        return run_cli(os.path.join(ROOT, "examples", name),
                       "--as-of", "2026-12-21", *extra)

    def test_clean_sample(self):
        result = self.run_sample("clean.csv")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Bookings: 8", result.stdout)
        self.assertIn("Health score: 100/100", result.stdout)
        self.assertIn("Errors: 0  Warnings: 0", result.stdout)

    def test_warnings_only_sample(self):
        result = self.run_sample("warnings-only.csv")
        self.assertEqual(result.returncode, 0)
        self.assertIn("Bookings: 13", result.stdout)
        self.assertIn("Errors: 0  Warnings: 12",
                      result.stdout)
        self.assertIn("Health score: 82/100", result.stdout)

    def test_warnings_only_strict_fails(self):
        result = self.run_sample("warnings-only.csv",
                                 "--strict")
        self.assertEqual(result.returncode, 1)

    def test_messy_sample(self):
        result = self.run_sample("sample.csv")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Bookings: 36", result.stdout)
        self.assertIn("Errors: 12  Warnings: 24",
                      result.stdout)
        self.assertIn("Health score: 54/100", result.stdout)


class CliTests(unittest.TestCase):
    def test_json_flag(self):
        result = run_cli(os.path.join(ROOT, "examples",
                                      "clean.csv"),
                         "--as-of", "2026-12-21", "--json")
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)["summary"]
                         ["health"], 100)

    def test_format_csv(self):
        result = run_cli(os.path.join(ROOT, "examples",
                                      "sample.csv"),
                         "--as-of", "2026-12-21",
                         "--format", "csv")
        self.assertEqual(result.returncode, 1)
        self.assertIn("double-booking", result.stdout)

    def test_check_gate(self):
        result = run_cli(os.path.join(ROOT, "examples",
                                      "warnings-only.csv"),
                         "--as-of", "2026-12-21", "--check")
        self.assertEqual(result.returncode, 0)

    def test_fail_on_never(self):
        result = run_cli(os.path.join(ROOT, "examples",
                                      "sample.csv"),
                         "--as-of", "2026-12-21",
                         "--fail-on", "never")
        self.assertEqual(result.returncode, 0)

    def test_fail_on_warning(self):
        result = run_cli(os.path.join(ROOT, "examples",
                                      "warnings-only.csv"),
                         "--as-of", "2026-12-21",
                         "--fail-on", "warning")
        self.assertEqual(result.returncode, 1)

    def test_missing_file_exit_2(self):
        result = run_cli("does-not-exist.csv")
        self.assertEqual(result.returncode, 2)

    def test_stdin(self):
        result = run_cli("-", "--as-of", "2026-12-21",
                         stdin=make_csv([{}]))
        self.assertEqual(result.returncode, 0)
        self.assertIn("Bookings: 1", result.stdout)

    def test_version(self):
        result = run_cli("--version")
        self.assertEqual(result.returncode, 0)
        self.assertIn("calendly-booking-doctor 1.0.0",
                      result.stdout)

    def test_bad_work_hours_exit_2(self):
        result = run_cli(os.path.join(ROOT, "examples",
                                      "clean.csv"),
                         "--work-start", "17:00",
                         "--work-end", "09:00")
        self.assertEqual(result.returncode, 2)

    def test_negative_buffer_exit_2(self):
        result = run_cli(os.path.join(ROOT, "examples",
                                      "clean.csv"),
                         "--buffer-minutes", "-5")
        self.assertEqual(result.returncode, 2)

    def test_out_file(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "report.txt")
            result = run_cli(os.path.join(ROOT, "examples",
                                          "clean.csv"),
                             "--as-of", "2026-12-21",
                             "--out", target)
            self.assertEqual(result.returncode, 0)
            with open(target) as handle:
                self.assertIn("Health score: 100/100",
                              handle.read())

    def test_max_examples_truncates(self):
        result = run_cli(os.path.join(ROOT, "examples",
                                      "sample.csv"),
                         "--as-of", "2026-12-21",
                         "--max-examples", "1")
        self.assertIn("and 1 more", result.stdout)

    def test_buffer_flag_changes_result(self):
        result = run_cli(os.path.join(ROOT, "examples",
                                      "warnings-only.csv"),
                         "--as-of", "2026-12-21",
                         "--buffer-minutes", "0")
        self.assertIn("Warnings: 11", result.stdout)


if __name__ == "__main__":
    unittest.main()
