"""Tests for freshdesk_ticket_doctor."""

import csv
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import freshdesk_ticket_doctor as doctor

AS_OF = datetime(2026, 12, 13, tzinfo=timezone.utc)
SAMPLES = os.path.join(os.path.dirname(__file__), "..", "samples")

HEADER = ("Ticket ID,Subject,Status,Priority,Type,"
          "Requester Email,Agent,Group,Created time,"
          "First response time,Resolution time,Due by time,"
          "First response due by,Tags,Source,Resolved time,"
          "Closed time,Reopened count")


def make_row(**overrides):
    row = {
        "id": "1", "subject": "Cannot log in",
        "status": "Open", "priority": "Medium",
        "type": "Question", "email": "maya@acme.com",
        "agent": "Sara Kim", "group": "Support",
        "created": "2026-12-12 09:00",
        "first": "2026-12-12 10:00", "resolution": "",
        "due": "", "frdue": "", "tags": "",
        "source": "Email", "resolved": "", "closed": "",
        "reopened": "0",
    }
    row.update(overrides)
    order = ["id", "subject", "status", "priority", "type",
             "email", "agent", "group", "created", "first",
             "resolution", "due", "frdue", "tags", "source",
             "resolved", "closed", "reopened"]
    cells = []
    for key in order:
        value = str(row[key])
        if "," in value:
            value = '"%s"' % value
        cells.append(value)
    return ",".join(cells)


def audit_text(text, **opt_overrides):
    opts = doctor.default_opts()
    opts.update(opt_overrides)
    tickets, findings = doctor.parse_csv_text(text, AS_OF)
    findings.extend(doctor.audit(tickets, AS_OF, opts))
    return tickets, findings


def audit_rows(rows, **opt_overrides):
    return audit_text(HEADER + "\n" + "\n".join(rows) + "\n",
                      **opt_overrides)


def codes(findings):
    return [item.code for item in findings]


class TestParsingHelpers(unittest.TestCase):
    def test_parse_timestamp_iso(self):
        parsed = doctor.parse_timestamp("2026-12-12T09:30:00Z")
        self.assertEqual(parsed.hour, 9)
        self.assertEqual(parsed.tzinfo, timezone.utc)

    def test_parse_timestamp_space_form(self):
        parsed = doctor.parse_timestamp("2026-12-12 09:30")
        self.assertEqual((parsed.day, parsed.minute), (12, 30))

    def test_parse_timestamp_date_only(self):
        parsed = doctor.parse_timestamp("2026-12-12")
        self.assertEqual(parsed.hour, 0)

    def test_parse_timestamp_day_month_year(self):
        parsed = doctor.parse_timestamp("12/12/2026 09:30")
        self.assertEqual(parsed.month, 12)

    def test_parse_timestamp_invalid(self):
        self.assertIsNone(doctor.parse_timestamp("not-a-date"))
        self.assertIsNone(doctor.parse_timestamp(""))
        self.assertIsNone(doctor.parse_timestamp(None))

    def test_parse_duration_plain_hours(self):
        self.assertEqual(doctor.parse_duration_hours("2.5"), 2.5)

    def test_parse_duration_clock(self):
        self.assertEqual(doctor.parse_duration_hours("02:30"), 2.5)

    def test_parse_duration_units(self):
        self.assertEqual(
            doctor.parse_duration_hours("1d 2h 30m"), 26.5)
        self.assertEqual(doctor.parse_duration_hours("45m"), 0.75)

    def test_parse_duration_invalid(self):
        self.assertIsNone(doctor.parse_duration_hours("soon"))
        self.assertIsNone(doctor.parse_duration_hours(""))

    def test_parse_count(self):
        self.assertEqual(doctor.parse_count("3"), (3, True))
        self.assertEqual(doctor.parse_count("1,000"), (1000, True))
        self.assertEqual(doctor.parse_count(""), (None, True))
        self.assertEqual(doctor.parse_count("yes"), (1, True))
        self.assertEqual(doctor.parse_count("no"), (0, True))
        self.assertEqual(doctor.parse_count("two"), (None, False))
        self.assertEqual(doctor.parse_count("-1"), (None, False))

    def test_parse_tags_comma_and_semicolon(self):
        self.assertEqual(doctor.parse_tags("billing,refund"),
                         ["billing", "refund"])
        self.assertEqual(doctor.parse_tags("billing; refund"),
                         ["billing", "refund"])
        self.assertEqual(doctor.parse_tags(""), [])

    def test_normalize_subject(self):
        self.assertEqual(
            doctor.normalize_subject("Refund request!"),
            doctor.normalize_subject("refund-request"))
        self.assertEqual(doctor.normalize_subject(None), "")

    def test_placeholder_subjects(self):
        for subject in ("", "No subject", "(No Subject)",
                        "N/A", "-", "test", "Untitled"):
            self.assertTrue(
                doctor.is_placeholder_subject(subject), subject)
        self.assertFalse(
            doctor.is_placeholder_subject("Refund request"))

    def test_normalize_status_and_priority_codes(self):
        self.assertEqual(doctor.normalize_status("2"), "open")
        self.assertEqual(doctor.normalize_status("5"), "closed")
        self.assertEqual(doctor.normalize_status(" Open "), "open")
        self.assertEqual(doctor.normalize_priority("4"), "urgent")
        self.assertEqual(doctor.normalize_priority("1"), "low")

    def test_email_is_valid(self):
        self.assertTrue(doctor.email_is_valid("maya@acme.com"))
        self.assertFalse(doctor.email_is_valid("not-an-email"))
        self.assertFalse(doctor.email_is_valid("maya@acme"))
        self.assertFalse(doctor.email_is_valid("@acme.com"))
        self.assertFalse(doctor.email_is_valid(""))

    def test_normalize_header(self):
        self.assertEqual(doctor.normalize_header("Ticket ID"),
                         "ticket id")
        self.assertEqual(doctor.normalize_header("ticket_id"),
                         "ticket id")
        self.assertEqual(doctor.normalize_header("TICKET-ID"),
                         "ticket id")

    def test_format_hours(self):
        self.assertEqual(doctor.format_hours(1), "1 hour")
        self.assertEqual(doctor.format_hours(8), "8 hours")
        self.assertEqual(doctor.format_hours(1.5),
                         "1 hour 30 minutes")
        self.assertEqual(doctor.format_hours(0.75), "45 minutes")

    def test_target_text(self):
        self.assertEqual(doctor.target_text(4), "4-hour")
        self.assertEqual(doctor.target_text(0.5), "30-minute")


class TestHeaderAliases(unittest.TestCase):
    def test_snake_case_headers(self):
        text = ("ticket_id,subject,status,priority,"
                "requester_email,agent,group,created_at,"
                "first_response_time\n"
                "1,Cannot log in,Open,Medium,maya@acme.com,"
                "Sara Kim,Support,2026-12-12 09:00,"
                "2026-12-12 10:00\n")
        tickets, findings = audit_text(text)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(findings, [])

    def test_uppercase_headers(self):
        text = ("TICKET ID,SUBJECT,STATUS,PRIORITY,"
                "REQUESTER EMAIL,AGENT,GROUP,CREATED TIME,"
                "FIRST RESPONSE TIME\n"
                "1,Cannot log in,Open,Medium,maya@acme.com,"
                "Sara Kim,Support,2026-12-12 09:00,"
                "2026-12-12 10:00\n")
        tickets, findings = audit_text(text)
        self.assertEqual(findings, [])

    def test_assignee_and_team_aliases(self):
        text = ("Id,Title,Status,Priority,Email,Assigned To,"
                "Team,Created,First Response\n"
                "1,Cannot log in,Open,Medium,maya@acme.com,"
                "Sara Kim,Support,2026-12-12 09:00,"
                "2026-12-12 10:00\n")
        tickets, findings = audit_text(text)
        self.assertEqual(tickets[0]["agent"], "Sara Kim")
        self.assertEqual(tickets[0]["group"], "Support")
        self.assertEqual(findings, [])

    def test_missing_id_column_raises(self):
        with self.assertRaises(ValueError):
            doctor.parse_csv_text("Subject,Status\nHi,Open\n",
                                  AS_OF)

    def test_empty_file_raises(self):
        with self.assertRaises(ValueError):
            doctor.parse_csv_text("", AS_OF)

    def test_bom_header(self):
        text = "\ufeff" + HEADER + "\n" + make_row() + "\n"
        tickets, findings = audit_text(text)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(findings, [])

    def test_extra_columns_ignored(self):
        text = (HEADER + ",Custom Field\n" + make_row()
                + ",whatever\n")
        tickets, findings = audit_text(text)
        self.assertEqual(findings, [])

    def test_blank_lines_skipped(self):
        text = HEADER + "\n\n" + make_row() + "\n\n"
        tickets, findings = audit_text(text)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(findings, [])


class TestChecks(unittest.TestCase):
    def test_clean_row_no_findings(self):
        _, findings = audit_rows([make_row()])
        self.assertEqual(findings, [])

    def test_unassigned_open(self):
        _, findings = audit_rows([make_row(agent="")])
        self.assertEqual(codes(findings), ["unassigned-open"])

    def test_unassigned_pending(self):
        _, findings = audit_rows(
            [make_row(agent="", status="Pending")])
        self.assertIn("unassigned-open", codes(findings))

    def test_resolved_no_agent_not_unassigned(self):
        _, findings = audit_rows([make_row(
            agent="", status="Resolved",
            resolved="2026-12-12 12:00")])
        self.assertEqual(codes(findings), ["resolved-no-agent"])

    def test_no_first_response(self):
        _, findings = audit_rows([make_row(first="")])
        self.assertEqual(codes(findings), ["no-first-response"])

    def test_no_first_response_within_window_passes(self):
        _, findings = audit_rows([make_row(
            first="", created="2026-12-12 21:00")])
        self.assertEqual(findings, [])

    def test_no_first_response_exactly_at_target_passes(self):
        _, findings = audit_rows([make_row(
            first="", created="2026-12-12 20:00")])
        self.assertEqual(findings, [])

    def test_no_first_response_one_minute_past_fails(self):
        _, findings = audit_rows([make_row(
            first="", created="2026-12-12 19:59")])
        self.assertEqual(codes(findings), ["no-first-response"])

    def test_first_response_hours_flag(self):
        _, findings = audit_rows(
            [make_row(first="")], first_response_hours=24)
        self.assertEqual(findings, [])

    def test_late_first_response_warning(self):
        _, findings = audit_rows(
            [make_row(first="2026-12-12 17:00")])
        self.assertEqual(codes(findings), ["late-first-response"])
        self.assertEqual(findings[0].severity, "warning")

    def test_first_response_exactly_at_target_passes(self):
        _, findings = audit_rows(
            [make_row(first="2026-12-12 13:00")])
        self.assertEqual(findings, [])

    def test_first_response_as_duration(self):
        tickets, findings = audit_rows([make_row(first="45m")])
        self.assertEqual(findings, [])
        self.assertEqual(tickets[0]["first_response_hours"], 0.75)

    def test_first_response_duration_late(self):
        _, findings = audit_rows([make_row(first="9h")])
        self.assertEqual(codes(findings), ["late-first-response"])

    def test_first_response_invalid_value(self):
        _, findings = audit_rows([make_row(first="soon")])
        self.assertEqual(codes(findings), ["invalid-timestamp"])

    def test_first_response_overdue(self):
        _, findings = audit_rows([make_row(
            first="", created="2026-12-12 20:00",
            frdue="2026-12-12 23:00")])
        self.assertEqual(codes(findings),
                         ["first-response-overdue"])

    def test_first_response_due_future_passes(self):
        _, findings = audit_rows([make_row(
            first="", created="2026-12-12 20:00",
            frdue="2026-12-13 04:00")])
        self.assertEqual(findings, [])

    def test_overdue_open(self):
        _, findings = audit_rows(
            [make_row(due="2026-12-12 12:00")])
        self.assertEqual(codes(findings), ["overdue-open"])

    def test_overdue_resolved_passes(self):
        _, findings = audit_rows([make_row(
            status="Resolved", due="2026-12-12 12:00",
            resolved="2026-12-12 11:00")])
        self.assertEqual(findings, [])

    def test_urgent_open_too_long(self):
        _, findings = audit_rows([make_row(
            priority="Urgent", created="2026-12-10 09:00",
            first="2026-12-10 09:20")])
        self.assertEqual(codes(findings),
                         ["urgent-open-too-long"])

    def test_urgent_recent_passes(self):
        _, findings = audit_rows([make_row(priority="Urgent")])
        self.assertEqual(findings, [])

    def test_urgent_days_flag(self):
        _, findings = audit_rows([make_row(
            priority="Urgent", created="2026-12-10 09:00",
            first="2026-12-10 09:20")], urgent_days=7)
        self.assertEqual(findings, [])

    def test_high_priority_stale(self):
        _, findings = audit_rows([make_row(
            priority="High", created="2026-12-08 09:00",
            first="2026-12-08 10:00")])
        self.assertEqual(codes(findings), ["high-priority-stale"])

    def test_high_days_flag(self):
        _, findings = audit_rows([make_row(
            priority="High", created="2026-12-08 09:00",
            first="2026-12-08 10:00")], high_days=7)
        self.assertEqual(findings, [])

    def test_stale_open(self):
        _, findings = audit_rows([make_row(
            status="Pending", created="2026-11-20 09:00",
            first="2026-11-20 10:00")])
        self.assertEqual(codes(findings), ["stale-open"])

    def test_stale_days_flag(self):
        _, findings = audit_rows([make_row(
            status="Pending", created="2026-11-20 09:00",
            first="2026-11-20 10:00")], stale_days=30)
        self.assertEqual(findings, [])

    def test_resolved_no_first_response(self):
        _, findings = audit_rows([make_row(
            status="Resolved", first="",
            resolved="2026-12-12 12:00")])
        self.assertEqual(codes(findings),
                         ["resolved-no-first-response"])

    def test_closed_no_first_response(self):
        _, findings = audit_rows([make_row(
            status="Closed", first="",
            resolved="2026-12-12 11:00",
            closed="2026-12-12 12:00")])
        self.assertEqual(codes(findings),
                         ["resolved-no-first-response"])

    def test_resolved_before_created(self):
        _, findings = audit_rows([make_row(
            status="Resolved", resolved="2026-12-11 09:00")])
        self.assertEqual(codes(findings), ["date-contradiction"])

    def test_closed_before_resolved(self):
        _, findings = audit_rows([make_row(
            status="Closed", created="2026-12-01 09:00",
            first="2026-12-01 10:00",
            resolved="2026-12-05 09:00",
            closed="2026-12-04 09:00")])
        self.assertEqual(codes(findings), ["date-contradiction"])

    def test_first_response_before_created(self):
        _, findings = audit_rows(
            [make_row(first="2026-12-12 08:00")])
        self.assertEqual(codes(findings), ["date-contradiction"])

    def test_missing_resolved_time_closed(self):
        _, findings = audit_rows([make_row(
            status="Closed", closed="2026-12-12 12:00")])
        self.assertEqual(codes(findings),
                         ["missing-resolved-time"])

    def test_missing_closed_time(self):
        _, findings = audit_rows([make_row(
            status="Closed", resolved="2026-12-12 11:00")])
        self.assertEqual(codes(findings),
                         ["missing-closed-time"])

    def test_resolved_not_closed(self):
        _, findings = audit_rows([make_row(
            status="Resolved", created="2026-10-30 09:00",
            first="2026-10-30 10:00",
            resolved="2026-11-01 09:00")])
        self.assertEqual(codes(findings),
                         ["resolved-not-closed"])

    def test_reopened_count(self):
        _, findings = audit_rows([make_row(reopened="2")])
        self.assertEqual(codes(findings), ["reopened-ticket"])
        self.assertEqual(findings[0].severity, "warning")

    def test_reopened_resolved_time_on_open(self):
        _, findings = audit_rows(
            [make_row(resolved="2026-12-12 12:00")])
        self.assertEqual(codes(findings), ["reopened-ticket"])

    def test_reopened_resolved_again_passes(self):
        _, findings = audit_rows([make_row(
            status="Resolved", reopened="1",
            resolved="2026-12-12 12:00")])
        self.assertEqual(findings, [])

    def test_resolution_time_mismatch(self):
        _, findings = audit_rows([make_row(
            status="Resolved", resolution="2",
            created="2026-12-10 09:00",
            first="2026-12-10 10:00",
            resolved="2026-12-11 09:00")])
        self.assertEqual(codes(findings),
                         ["resolution-time-mismatch"])

    def test_resolution_time_matching_passes(self):
        _, findings = audit_rows([make_row(
            status="Resolved", resolution="24",
            created="2026-12-10 09:00",
            first="2026-12-10 10:00",
            resolved="2026-12-11 09:00")])
        self.assertEqual(findings, [])

    def test_resolution_time_timestamp_form(self):
        tickets, findings = audit_rows([make_row(
            status="Resolved", resolution="2026-12-12 12:00")])
        self.assertEqual(findings, [])
        self.assertIsNotNone(tickets[0]["resolved"])

    def test_invalid_duration_warning(self):
        _, findings = audit_rows([make_row(resolution="ages")])
        self.assertEqual(codes(findings), ["invalid-duration"])

    def test_no_group_warning(self):
        _, findings = audit_rows([make_row(group="")])
        self.assertEqual(codes(findings), ["no-group"])

    def test_no_requester_email(self):
        _, findings = audit_rows([make_row(email="")])
        self.assertEqual(codes(findings), ["no-requester-email"])

    def test_invalid_requester_email(self):
        _, findings = audit_rows([make_row(email="not-an-email")])
        self.assertEqual(codes(findings),
                         ["invalid-requester-email"])

    def test_personal_requester_domain(self):
        _, findings = audit_rows([make_row(email="maya@gmail.com")])
        self.assertEqual(codes(findings),
                         ["personal-requester-domain"])
        self.assertEqual(findings[0].severity, "warning")

    def test_personal_requester_domain_case_insensitive(self):
        _, findings = audit_rows([make_row(email="MAYA@GMAIL.COM")])
        self.assertEqual(codes(findings),
                         ["personal-requester-domain"])

    def test_personal_requester_domain_all_providers(self):
        for domain in ("gmail.com", "yahoo.com", "hotmail.com",
                       "outlook.com", "icloud.com", "aol.com",
                       "protonmail.com", "proton.me"):
            _, findings = audit_rows(
                [make_row(email="maya@%s" % domain)])
            self.assertEqual(codes(findings),
                             ["personal-requester-domain"], domain)

    def test_work_requester_domain_passes(self):
        _, findings = audit_rows([make_row(email="maya@acme.com")])
        self.assertEqual(findings, [])

    def test_no_requester_email_no_personal_warning(self):
        _, findings = audit_rows([make_row(email="")])
        self.assertEqual(codes(findings), ["no-requester-email"])
        self.assertNotIn("personal-requester-domain",
                         codes(findings))

    def test_empty_subject(self):
        _, findings = audit_rows([make_row(subject="")])
        self.assertEqual(codes(findings), ["empty-subject"])

    def test_placeholder_subject(self):
        _, findings = audit_rows([make_row(subject="No subject")])
        self.assertEqual(codes(findings), ["empty-subject"])

    def test_invalid_status(self):
        _, findings = audit_rows([make_row(status="Banana")])
        self.assertEqual(codes(findings), ["invalid-status"])

    def test_invalid_status_skips_status_checks(self):
        _, findings = audit_rows(
            [make_row(status="Banana", agent="")])
        self.assertEqual(codes(findings), ["invalid-status"])

    def test_numeric_status_code(self):
        tickets, findings = audit_rows([make_row(status="2")])
        self.assertEqual(tickets[0]["status"], "open")
        self.assertEqual(findings, [])

    def test_invalid_priority(self):
        _, findings = audit_rows([make_row(priority="Critical")])
        self.assertEqual(codes(findings), ["invalid-priority"])

    def test_numeric_priority_code(self):
        tickets, findings = audit_rows([make_row(priority="4")])
        self.assertEqual(tickets[0]["priority"], "urgent")
        self.assertEqual(findings, [])

    def test_future_timestamp(self):
        _, findings = audit_rows([make_row(
            created="2026-12-20 09:00", first="")])
        self.assertEqual(codes(findings), ["future-timestamp"])

    def test_invalid_timestamp(self):
        _, findings = audit_rows(
            [make_row(created="not-a-date", first="")])
        self.assertEqual(codes(findings), ["invalid-timestamp"])

    def test_invalid_count(self):
        _, findings = audit_rows([make_row(reopened="two")])
        self.assertEqual(codes(findings), ["invalid-count"])

    def test_duplicate_ticket_id(self):
        _, findings = audit_rows([
            make_row(subject="First subject"),
            make_row(subject="Second subject",
                     email="omar@beta.com")])
        self.assertEqual(codes(findings),
                         ["duplicate-ticket-id"])

    def test_empty_ticket_id(self):
        _, findings = audit_rows([make_row(id="")])
        self.assertEqual(codes(findings), ["empty-ticket-id"])
        self.assertEqual(findings[0].ticket, "row 2")

    def test_malformed_row(self):
        text = HEADER + "\n1,Too few,Open\n" + make_row(id="2") \
            + "\n"
        tickets, findings = audit_text(text)
        self.assertEqual(len(tickets), 1)
        self.assertEqual(codes(findings), ["malformed-row"])

    def test_duplicate_ticket(self):
        _, findings = audit_rows([
            make_row(id="1", subject="Refund request"),
            make_row(id="2", subject="REFUND REQUEST!",
                     created="2026-12-12 15:00",
                     first="2026-12-12 16:00")])
        self.assertEqual(codes(findings), ["duplicate-ticket"])
        self.assertEqual(findings[0].ticket, "2")

    def test_duplicate_outside_window_passes(self):
        _, findings = audit_rows([
            make_row(id="1", subject="Refund request",
                     created="2026-12-01 09:00",
                     first="2026-12-01 10:00"),
            make_row(id="2", subject="Refund request")])
        self.assertEqual(findings, [])

    def test_duplicate_exactly_dup_days_fires(self):
        _, findings = audit_rows([
            make_row(id="1", subject="Refund request",
                     created="2026-12-05 09:00",
                     first="2026-12-05 10:00"),
            make_row(id="2", subject="Refund request")])
        self.assertEqual(codes(findings), ["duplicate-ticket"])

    def test_duplicate_different_requester_passes(self):
        _, findings = audit_rows([
            make_row(id="1", subject="Refund request"),
            make_row(id="2", subject="Refund request",
                     email="omar@beta.com")])
        self.assertEqual(findings, [])

    def test_dup_days_flag(self):
        _, findings = audit_rows([
            make_row(id="1", subject="Refund request",
                     created="2026-12-05 09:00",
                     first="2026-12-05 10:00"),
            make_row(id="2", subject="Refund request")],
            dup_days=3)
        self.assertEqual(findings, [])


class TestSummaryAndRender(unittest.TestCase):
    def sample(self, name):
        path = os.path.join(SAMPLES, name)
        tickets, findings = doctor.parse_csv(path, AS_OF)
        findings.extend(doctor.audit(tickets, AS_OF))
        return tickets, findings, doctor.summarize(
            tickets, findings)

    def test_sample_counts(self):
        _, _, summary = self.sample("sample.csv")
        self.assertEqual(summary["tickets"], 29)
        self.assertEqual(summary["errors"], 21)
        self.assertEqual(summary["warnings"], 8)
        self.assertEqual(summary["health_score"], 23)
        self.assertEqual(summary["open_tickets"], 21)

    def test_sample_status_counts(self):
        _, _, summary = self.sample("sample.csv")
        self.assertEqual(summary["status_counts"], {
            "open": 19, "pending": 2, "resolved": 4,
            "closed": 3, "unknown": 1})

    def test_sample_priority_counts(self):
        _, _, summary = self.sample("sample.csv")
        self.assertEqual(summary["priority_counts"], {
            "low": 1, "medium": 23, "high": 3,
            "urgent": 1, "unknown": 1})

    def test_sample_findings_by_code(self):
        _, _, summary = self.sample("sample.csv")
        self.assertEqual(
            summary["findings_by_code"]["date-contradiction"], 2)
        self.assertEqual(
            summary["findings_by_code"]["unassigned-open"], 1)
        self.assertEqual(summary["total_reopens"], 2)

    def test_sample_per_agent_and_group(self):
        _, _, summary = self.sample("sample.csv")
        self.assertEqual(summary["busiest_agent"]["agent"],
                         "Sara Kim")
        self.assertEqual(summary["busiest_agent"]["open"], 7)
        self.assertEqual(summary["busiest_group"]["group"],
                         "Support")
        self.assertEqual(summary["busiest_group"]["open"], 15)

    def test_sample_per_ticket_riskiest_first(self):
        _, _, summary = self.sample("sample.csv")
        top = summary["per_ticket"][0]
        self.assertEqual(top["score"], 20)
        self.assertEqual(top["risk"], "HIGH")
        scores = [entry["score"]
                  for entry in summary["per_ticket"]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_clean_health_100(self):
        _, findings, summary = self.sample("clean.csv")
        self.assertEqual(findings, [])
        self.assertEqual(summary["health_score"], 100)
        self.assertEqual(summary["tickets"], 5)

    def test_warnings_only(self):
        _, _, summary = self.sample("warnings-only.csv")
        self.assertEqual(summary["errors"], 0)
        self.assertEqual(summary["warnings"], 3)
        self.assertEqual(summary["health_score"], 80)

    def test_render_text_sections(self):
        _, findings, summary = self.sample("sample.csv")
        text = doctor.render_text(
            summary, findings, doctor.default_opts(), AS_OF)
        for needle in ("Health score: 23/100",
                       "Status summary:",
                       "Open tickets per agent:",
                       "Open tickets per group:",
                       "Per-ticket health table",
                       "Findings by code:",
                       "[ERROR] unassigned-open x1"):
            self.assertIn(needle, text)

    def test_busiest_group_header_follows_findings_counts(self):
        _, findings, summary = self.sample("sample.csv")
        text = doctor.render_text(
            summary, findings, doctor.default_opts(), AS_OF)
        lines = text.splitlines()
        header_end = lines.index("Errors: 21  Warnings: 8")
        marker = "Busiest group: Support with 15 open tickets"
        self.assertEqual(lines[header_end + 1], marker)
        self.assertEqual(lines.count(marker), 2)

    def test_busiest_group_header_omitted_without_open_tickets(self):
        tickets, findings = audit_rows([make_row(status="Closed")])
        summary = doctor.summarize(tickets, findings)
        self.assertEqual(summary["open_tickets"], 0)
        text = doctor.render_text(
            summary, findings, doctor.default_opts(), AS_OF)
        self.assertNotIn("Busiest group:", text)

    def test_render_text_clean(self):
        _, findings, summary = self.sample("clean.csv")
        text = doctor.render_text(
            summary, findings, doctor.default_opts(), AS_OF)
        self.assertIn("No findings. This export is clean.",
                      text)

    def test_max_examples_caps_findings(self):
        rows = [make_row(id=str(i), agent="",
                         email="u%d@acme.com" % i,
                         subject="Subject %d" % i)
                for i in range(1, 9)]
        tickets, findings = audit_rows(rows)
        summary = doctor.summarize(tickets, findings)
        opts = doctor.default_opts()
        opts["max_examples"] = 3
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertIn("and 5 more (use --verbose)", text)
        opts["verbose"] = True
        text = doctor.render_text(summary, findings, opts, AS_OF)
        self.assertNotIn("more (use --verbose)", text)

    def test_render_json(self):
        _, findings, summary = self.sample("sample.csv")
        report = json.loads(
            doctor.render_json(summary, findings, AS_OF))
        self.assertEqual(report["tool"],
                         "freshdesk-ticket-doctor")
        self.assertEqual(report["summary"]["health_score"], 23)
        self.assertEqual(len(report["findings"]), 29)
        self.assertEqual(
            set(report["findings"][0]),
            {"ticket", "code", "severity", "message"})

    def test_risk_level(self):
        self.assertEqual(doctor.risk_level(20), "HIGH")
        self.assertEqual(doctor.risk_level(6), "MEDIUM")
        self.assertEqual(doctor.risk_level(5), "LOW")

    def test_render_table_csv_sample(self):
        _, _, summary = self.sample("sample.csv")
        rows = list(csv.reader(io.StringIO(
            doctor.render_table_csv(summary))))
        self.assertEqual(rows[0], [
            "ticket", "subject", "status", "priority", "agent",
            "errors", "warnings", "score", "risk"])
        self.assertEqual(len(rows), 30)
        self.assertEqual(rows[1], [
            "102", "Cannot log in after password reset", "open",
            "medium", "(unassigned)", "2", "0", "20", "HIGH"])
        self.assertEqual(rows[-1][0], "130")
        self.assertEqual(rows[-1][7], "0")
        scores = [int(row[7]) for row in rows[1:]]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_render_table_csv_clean(self):
        _, _, summary = self.sample("clean.csv")
        rows = list(csv.reader(io.StringIO(
            doctor.render_table_csv(summary))))
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[1][0], "201")
        self.assertEqual(rows[-1][0], "205")


class TestCli(unittest.TestCase):
    def run_cli(self, argv):
        out = io.StringIO()
        err = io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = doctor.main(argv)
        return code, out.getvalue(), err.getvalue()

    def sample_path(self, name):
        return os.path.join(SAMPLES, name)

    def test_cli_sample_exits_1(self):
        code, out, _ = self.run_cli(
            [self.sample_path("sample.csv"),
             "--as-of", "2026-12-13"])
        self.assertEqual(code, 1)
        self.assertIn("Health score: 23/100", out)

    def test_cli_sample_fail_on_never_exits_0(self):
        code, _, _ = self.run_cli(
            [self.sample_path("sample.csv"),
             "--as-of", "2026-12-13", "--fail-on", "never"])
        self.assertEqual(code, 0)

    def test_cli_clean_exits_0(self):
        code, out, _ = self.run_cli(
            [self.sample_path("clean.csv"),
             "--as-of", "2026-12-13", "--check", "--strict"])
        self.assertEqual(code, 0)
        self.assertIn("Health score: 100/100", out)

    def test_cli_warnings_exit_0_by_default(self):
        code, _, _ = self.run_cli(
            [self.sample_path("warnings-only.csv"),
             "--as-of", "2026-12-13"])
        self.assertEqual(code, 0)

    def test_cli_warnings_strict_exits_1(self):
        code, _, _ = self.run_cli(
            [self.sample_path("warnings-only.csv"),
             "--as-of", "2026-12-13", "--strict"])
        self.assertEqual(code, 1)

    def test_cli_warnings_fail_on_warning_exits_1(self):
        code, _, _ = self.run_cli(
            [self.sample_path("warnings-only.csv"),
             "--as-of", "2026-12-13",
             "--fail-on", "warning"])
        self.assertEqual(code, 1)

    def test_cli_json(self):
        code, out, _ = self.run_cli(
            [self.sample_path("clean.csv"),
             "--as-of", "2026-12-13", "--json"])
        self.assertEqual(code, 0)
        report = json.loads(out)
        self.assertEqual(report["summary"]["tickets"], 5)

    def test_cli_out_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "report.txt")
            code, out, _ = self.run_cli(
                [self.sample_path("clean.csv"),
                 "--as-of", "2026-12-13", "--out", target])
            self.assertEqual(code, 0)
            self.assertEqual(out, "")
            with open(target, encoding="utf-8") as handle:
                self.assertIn("Health score: 100/100",
                              handle.read())

    def test_cli_table_out_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "table.csv")
            code, out, _ = self.run_cli(
                [self.sample_path("sample.csv"),
                 "--as-of", "2026-12-13", "--table-out", target])
            self.assertEqual(code, 1)
            self.assertIn("Health score: 23/100", out)
            with open(target, newline="", encoding="utf-8") as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(len(rows), 30)
            self.assertEqual(rows[0], [
                "ticket", "subject", "status", "priority", "agent",
                "errors", "warnings", "score", "risk"])
            self.assertEqual(rows[1], [
                "102", "Cannot log in after password reset", "open",
                "medium", "(unassigned)", "2", "0", "20", "HIGH"])
            self.assertEqual(rows[-1][0], "130")

    def test_cli_table_out_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "table.csv")
            code, out, _ = self.run_cli(
                [self.sample_path("clean.csv"),
                 "--as-of", "2026-12-13", "--table-out", target])
            self.assertEqual(code, 0)
            self.assertIn("Health score: 100/100", out)
            with open(target, newline="", encoding="utf-8") as handle:
                rows = list(csv.reader(handle))
            self.assertEqual(len(rows), 6)
            self.assertEqual(rows[1][0], "201")
            self.assertEqual(rows[-1][0], "205")

    def test_cli_table_out_unwritable_exits_2(self):
        code, _, err = self.run_cli(
            [self.sample_path("clean.csv"),
             "--as-of", "2026-12-13",
             "--table-out", "/no/such/dir/table.csv"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)
        self.assertIn("/no/such/dir/table.csv", err)
    def test_cli_worst_out_sample(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "worst.txt")
            code, out, _ = self.run_cli(
                [self.sample_path("sample.csv"),
                 "--as-of", "2026-12-13",
                 "--worst-out", target])
            self.assertEqual(code, 1)
            self.assertIn("Health score: 23/100", out)
            with open(target, encoding="utf-8") as handle:
                lines = handle.read().splitlines()
            self.assertEqual(lines, [
                "101", "102", "103", "104", "106", "108",
                "109", "110", "111", "112", "113", "117",
                "119", "123", "124", "125", "row 23"])
            self.assertEqual(lines.count("101"), 1)

    def test_cli_worst_out_clean_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "worst.txt")
            code, _, _ = self.run_cli(
                [self.sample_path("clean.csv"),
                 "--as-of", "2026-12-13",
                 "--worst-out", target])
            self.assertEqual(code, 0)
            with open(target, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "")

    def test_cli_worst_out_warnings_only_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "worst.txt")
            code, _, _ = self.run_cli(
                [self.sample_path("warnings-only.csv"),
                 "--as-of", "2026-12-13",
                 "--worst-out", target])
            self.assertEqual(code, 0)
            with open(target, encoding="utf-8") as handle:
                self.assertEqual(handle.read(), "")

    def test_cli_worst_out_unwritable_exits_2(self):
        code, _, err = self.run_cli(
            [self.sample_path("clean.csv"),
             "--as-of", "2026-12-13",
             "--worst-out", "/no/such/dir/worst.txt"])
        self.assertEqual(code, 2)
        self.assertIn("worst.txt", err)

    def test_worst_ticket_ids_order(self):
        summary = {"per_ticket": [
            {"ticket": "125", "score": 20},
            {"ticket": "104", "score": 10},
            {"ticket": "row 23", "score": 10},
            {"ticket": "row 7", "score": 30},
            {"ticket": "105", "score": 9},
            {"ticket": "104", "score": 20},
        ]}
        self.assertEqual(doctor.worst_ticket_ids(summary),
                         ["104", "125", "row 7", "row 23"])

    def test_cli_missing_file_exits_2(self):
        code, _, err = self.run_cli(["/no/such/file.csv"])
        self.assertEqual(code, 2)
        self.assertIn("error:", err)

    def test_cli_bad_as_of_exits_2(self):
        code, _, err = self.run_cli(
            [self.sample_path("clean.csv"),
             "--as-of", "not-a-date"])
        self.assertEqual(code, 2)
        self.assertIn("--as-of", err)

    def test_cli_negative_threshold_exits_2(self):
        code, _, err = self.run_cli(
            [self.sample_path("clean.csv"),
             "--stale-days", "-1"])
        self.assertEqual(code, 2)
        self.assertIn("--stale-days", err)

    def test_cli_threshold_flags(self):
        code, out, _ = self.run_cli(
            [self.sample_path("warnings-only.csv"),
             "--as-of", "2026-12-13", "--stale-days", "90",
             "--first-response-hours", "24"])
        self.assertEqual(code, 0)
        self.assertIn("Warnings: 0", out)

    def test_cli_stdin(self):
        with open(self.sample_path("clean.csv"),
                  encoding="utf-8") as handle:
            text = handle.read()
        old_stdin = sys.stdin
        sys.stdin = io.StringIO(text)
        try:
            code, out, _ = self.run_cli(
                ["-", "--as-of", "2026-12-13"])
        finally:
            sys.stdin = old_stdin
        self.assertEqual(code, 0)
        self.assertIn("Tickets: 5", out)


if __name__ == "__main__":
    unittest.main()
