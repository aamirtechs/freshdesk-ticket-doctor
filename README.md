# freshdesk-ticket-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/freshdesk-ticket-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/freshdesk-ticket-doctor/issues)

A zero-dependency Python CLI that audits a Freshdesk
tickets CSV export for the tickets that quietly rot
in the queue: open tickets with no agent, open
tickets with no first response past the first
response target, urgent and high priority tickets
left open too long, tickets past their due by time
and still open, tickets resolved with no agent or
no first response, status and date contradictions
such as a resolved time before the created time or
a closed ticket with no resolved time, reopened
tickets, duplicate tickets (same requester and
normalized subject within N days), tickets whose
subject is empty or a bare placeholder, tickets
with no requester email or a personal mailbox
requester email, and bad data such as
malformed rows, invalid dates and counts, invalid
statuses and priorities, future timestamps, and
duplicate ticket ids, plus per-agent and per-group
open ticket tables, a status summary, findings by
code, and a health score.

Freshdesk reports ticket metrics inside its paid
analytics, and the sibling tools audit Zendesk
tickets, queues, and SLA reports, but no free
offline CLI audits a Freshdesk tickets export for
unassigned, unreplied, overdue, reopened, and
stuck tickets, so finding them takes a per-ticket
audit of the export. This tool does that audit
locally, with no account and no network.

## Install

Requires Python 3.9 or newer. No dependencies beyond
the standard library.

```bash
pip install freshdesk-ticket-doctor
```

Or run it straight from the source checkout:

```bash
python3 freshdesk_ticket_doctor.py samples/sample.csv --as-of 2026-12-13
```

## Input format

A CSV export with a header row, one row per ticket.
Columns used: `Ticket ID`, `Subject`, `Status`,
`Priority`, `Type`, `Requester Email`, `Agent`,
`Group`, `Created time`, `First response time`,
`Resolution time`, `Due by time`,
`First response due by`, `Tags`, `Source`,
`Resolved time`, `Closed time`, and
`Reopened count` when present. Extra columns are
ignored, so a full tickets export works as-is. A
UTF-8 BOM header is handled. Only `Ticket ID` is
required; the other columns are optional, and the
checks that need a missing column are skipped.

Headers are matched case-insensitively, and
underscores and hyphens count as spaces, so
`Ticket ID`, `ticket_id`, and `TICKET-ID` all match.
Aliases: `Ticket ID` also accepts `id`, `ticket`, or
`ticket number`; `Subject` also accepts `title`;
`Requester Email` also accepts `requester`, `email`,
or `contact email`; `Agent` also accepts
`assigned to`, `assignee`, `agent name`, or
`responder`; `Group` also accepts `team`;
`Created time` also accepts `created at`, `created`,
or `created date`; `First response time` also
accepts `first response` or `first reply time`;
`Due by time` also accepts `due by` or `due date`;
`First response due by` also accepts
`first response due`; `Resolved time` and
`Closed time` also accept the `at` and `date` forms;
`Reopened count` also accepts `reopen count`,
`reopens`, or `times reopened`.

`Status` must be one of `Open`, `Pending`,
`Resolved`, or `Closed`; the Freshdesk API numeric
codes 2, 3, 4, and 5 are also accepted. `Priority`
must be one of `Low`, `Medium`, `High`, or `Urgent`;
the API codes 1 to 4 are also accepted. `Type` and
`Source` are read but not validated, because both
are commonly customized.

`First response time` and `Resolution time` are
timestamps in the ticket export and durations in
some analytics exports, so both forms are accepted:
a plain number of hours (`2`, `2.5`), clock form
(`02:30`), or unit form (`2h 30m`, `45m`). A first
response duration is read as time from creation. The
`Tags` column splits on commas or semicolons.

Dates accept ISO 8601 with or without a timezone
(`2026-12-12`, `2026-12-12T09:30:00Z`), plus
day/month/year and month/day/year forms. A date with
no timezone is read as UTC. A date-only `--as-of`
means midnight at the start of that day.

## What it checks

Errors, the ones that mean an unassigned, unreplied,
overdue, duplicated, or badly recorded ticket:

| Code | Severity | Meaning |
| --- | --- | --- |
| `unassigned-open` | error | Open or pending ticket with no agent. |
| `no-first-response` | error | Open or pending, no first response, created more than `--first-response-hours` (default 4) ago. |
| `first-response-overdue` | error | First response due by time has passed and there is still no first response. |
| `overdue-open` | error | Due by time has passed and the ticket is still open or pending. |
| `urgent-open-too-long` | error | Urgent ticket open more than `--urgent-days` (default 1). |
| `resolved-no-agent` | error | Resolved or closed ticket with no agent. |
| `resolved-no-first-response` | error | Resolved or closed ticket with no first response. |
| `date-contradiction` | error | First response, resolved, or closed time before the created time, or closed before resolved. |
| `duplicate-ticket` | error | Same requester and normalized subject within `--dup-days` (default 7). |
| `empty-subject` | error | Subject is empty or a bare placeholder such as No subject, N/A, or test. |
| `no-requester-email` | error | No requester email on the ticket. |
| `invalid-requester-email` | error | Requester email has no usable domain. |
| `invalid-status` | error | Status is not Open, Pending, Resolved, or Closed. |
| `invalid-priority` | error | Priority is not Low, Medium, High, or Urgent. |
| `invalid-timestamp` | error | A date field is not a readable date. |
| `future-timestamp` | error | Created, first response, resolved, or closed time is after the as-of date. |
| `invalid-count` | error | Reopened count is not a non-negative whole number. |
| `duplicate-ticket-id` | error | The same ticket id appears more than once. |
| `empty-ticket-id` | error | A row has no ticket id; it is reported by row number. |
| `malformed-row` | error | A row has the wrong number of fields and was skipped. |

Warnings, patterns worth investigating:

| Code | Severity | Meaning |
| --- | --- | --- |
| `late-first-response` | warning | First response came more than `--first-response-hours` after creation. |
| `high-priority-stale` | warning | High priority ticket open more than `--high-days` (default 3). |
| `stale-open` | warning | Open or pending ticket older than `--stale-days` (default 14). |
| `resolved-not-closed` | warning | Resolved more than `--stale-days` ago and never closed. |
| `missing-resolved-time` | warning | Resolved or closed ticket with no resolved time. |
| `missing-closed-time` | warning | Closed ticket with no closed time. |
| `reopened-ticket` | warning | Reopened count above zero, or a resolved time on a ticket that is open again. |
| `resolution-time-mismatch` | warning | Stated resolution time disagrees with created to resolved. |
| `invalid-duration` | warning | Resolution time is not a readable duration. |
| `no-group` | warning | Open or pending ticket with no group. |
| `personal-requester-domain` | warning | Requester email is at a personal mailbox provider (gmail.com, yahoo.com, hotmail.com, outlook.com, icloud.com, aol.com, protonmail.com, proton.me). |

The report also carries a health score (100 minus
100 per error and 20 per warning, divided by the
ticket count, floored at 0), a status and priority
summary, per-agent and per-group open ticket tables,
a per-ticket health table ranked riskiest first
(risk score 10 per error and 3 per warning; HIGH at
20 or more, MEDIUM at 6 or more), findings by code,
and the findings grouped by code with up to
`--max-examples` examples each.

## Usage

Audit the messy sample export (30 rows, one of them
malformed, so 29 tickets). This output is real,
captured from the sample in this repo, and the run
exits 1 because errors were found:

```bash
python3 freshdesk_ticket_doctor.py samples/sample.csv --as-of 2026-12-13
echo $?
```

```
freshdesk-ticket-doctor 1.0.0
Tickets: 29  Open or pending: 21
Audit date: 2026-12-13 00:00  First response target: 4 hours  Stale limit: 14 days  Duplicate window: 7 days
Health score: 23/100
Errors: 21  Warnings: 8
Busiest group: Support with 15 open tickets

Status summary:
  open       19
  pending    2
  resolved   4
  closed     3
  unknown    1
Priority summary:
  low        1
  medium     23
  high       3
  urgent     1
  unknown    1
Total reopens across tickets: 2

Open tickets per agent:
agent             open errors warnings
Sara Kim             7      4        2
Tom Reed             7      7        1
Ana Ruiz             6      2        2
(unassigned)         1      2        0

Open tickets per group:
group             open errors warnings
Support             15     13        2
Billing              3      2        0
Technical            2      0        2
(no group)           1      0        1
Most loaded agent: Sara Kim with 7 open tickets
Busiest group: Support with 15 open tickets

Per-ticket health table (riskiest first):
ticket   subject                  status    priority agent          errors warnings score risk  
102      Cannot log in after pass open      medium   (unassigned)        2        0    20 HIGH  
103      Checkout is down for all open      urgent   Tom Reed            2        0    20 HIGH  
104      Password reset link expi resolved  medium   (unassigned)        2        0    20 HIGH  
101      Different subject same i open      medium   Tom Reed            1        0    10 MEDIUM
106      Address change on accoun resolved  medium   Ana Ruiz            1        0    10 MEDIUM
108      REFUND REQUEST FOR ORDER open      high     Sara Kim            1        0    10 MEDIUM
109      No subject               open      medium   Ana Ruiz            1        0    10 MEDIUM
110      Where is my invoice      open      medium   Tom Reed            1        0    10 MEDIUM
111      Feature request dark mod unknown   medium   Sara Kim            1        0    10 MEDIUM
112      Export button broken     open      critical Sara Kim            1        0    10 MEDIUM
113      Scheduled maintenance qu open      medium   Tom Reed            1        0    10 MEDIUM
117      First response SLA misse open      medium   Tom Reed            1        0    10 MEDIUM
119      Reply address looks wron open      medium   Sara Kim            1        0    10 MEDIUM
123      Created date is unreadab open      medium   Sara Kim            1        0    10 MEDIUM
124      Reopened count is a word open      medium   Tom Reed            1        0    10 MEDIUM
125      Closed before it was res closed    medium   Ana Ruiz            1        0    10 MEDIUM
row 23   Ticket with no id        open      medium   Ana Ruiz            1        0    10 MEDIUM
105      Invoice copy request     closed    medium   Ana Ruiz            0        1     3 LOW   
107      Sync keeps failing on im open      medium   Tom Reed            0        1     3 LOW   
114      Waiting on the vendor fo pending   medium   Ana Ruiz            0        1     3 LOW   
115      Old resolved ticket neve resolved  low      Tom Reed            0        1     3 LOW   
116      Slow first reply example open      medium   Sara Kim            0        1     3 LOW   
118      High priority waiting th open      high     Ana Ruiz            0        1     3 LOW   
126      Ticket with no group     open      medium   Sara Kim            0        1     3 LOW   
127      Resolution time does not resolved  medium   Tom Reed            0        1     3 LOW   
101      Refund request for order open      high     Sara Kim            0        0     0 LOW   
128      Closed cleanly           closed    medium   Sara Kim            0        0     0 LOW   
129      Pending on customer repl pending   medium   Ana Ruiz            0        0     0 LOW   
130      First response recorded  open      medium   Ana Ruiz            0        0     0 LOW   

Findings by code:
  date-contradiction x2
  invalid-status x1
  invalid-priority x1
  future-timestamp x1
  duplicate-ticket-id x1
  malformed-row x1
  empty-ticket-id x1
  invalid-timestamp x1
  invalid-count x1
  unassigned-open x1
  no-first-response x1
  overdue-open x1
  urgent-open-too-long x1
  resolved-no-agent x1
  resolved-no-first-response x1
  missing-resolved-time x1
  reopened-ticket x1
  empty-subject x1
  no-requester-email x1
  stale-open x1
  resolved-not-closed x1
  late-first-response x1
  first-response-overdue x1
  high-priority-stale x1
  invalid-requester-email x1
  no-group x1
  resolution-time-mismatch x1
  duplicate-ticket x1

Findings:
[ERROR] date-contradiction x2
  106: resolved time 2026-12-07 09:00 is before the created time 2026-12-08 09:00
  125: closed time 2026-12-04 09:00 is before the resolved time 2026-12-05 09:00
[ERROR] duplicate-ticket x1
  108: ticket duplicates ticket 101: same requester (maya@acme.com) and same subject 'REFUND REQUEST FOR ORDER 4821!' within 7 days, so the requester filed the same request twice
[ERROR] duplicate-ticket-id x1
  101: ticket id appears more than once in the export, so the ticket was exported twice
[ERROR] empty-subject x1
  109: ticket subject 'No subject' is a bare placeholder, so the ticket cannot be searched or triaged by subject
[ERROR] empty-ticket-id x1
  row 23: row has no ticket id, so the ticket is reported by its row number
[ERROR] first-response-overdue x1
  117: first response was due by 2026-12-12 23:00 and the ticket still has no first response
[ERROR] future-timestamp x1
  113: Created time 2026-12-20 09:00 is after the as-of date 2026-12-13 00:00
[ERROR] invalid-count x1
  124: reopened count 'two' is not a valid non-negative whole number
[ERROR] invalid-priority x1
  112: priority 'Critical' is not one of Low, Medium, High, or Urgent
[ERROR] invalid-requester-email x1
  119: requester email 'not-an-email' has no usable domain, so it cannot receive a reply
[ERROR] invalid-status x1
  111: status 'Banana' is not one of Open, Pending, Resolved, or Closed, so the status-dependent checks were skipped for this ticket
[ERROR] invalid-timestamp x1
  123: Created time 'not-a-date' is not a readable date
[ERROR] malformed-row x1
  row 22: row has 3 fields but the header has 18, so the row was skipped
[ERROR] no-first-response x1
  102: ticket has no first response, so it is past the 4-hour first response target
[ERROR] no-requester-email x1
  110: ticket has no requester email, so no one can be contacted about it
[ERROR] overdue-open x1
  103: ticket was due by 2026-12-11 09:00 and is still open
[ERROR] resolved-no-agent x1
  104: ticket is resolved with no agent, so no one owned the fix
[ERROR] resolved-no-first-response x1
  104: ticket is resolved with no first response, so it was closed without anyone replying to the requester
[ERROR] unassigned-open x1
  102: ticket is open with no agent, so no one owns it
[ERROR] urgent-open-too-long x1
  103: urgent ticket has been open for 2.6 days, more than the 1 day urgent limit
[WARNING] high-priority-stale x1
  118: high priority ticket has been open for 4.6 days, more than the 3 day high priority limit
[WARNING] late-first-response x1
  116: first response came 8 hours after creation, past the 4-hour first response target
[WARNING] missing-resolved-time x1
  105: ticket is closed but has no resolved time, so its resolution time cannot be measured
[WARNING] no-group x1
  126: ticket is open with no group, so it sits outside every team queue
[WARNING] reopened-ticket x1
  107: ticket was reopened after being resolved (reopened count is 2; it carries a resolved time of 2026-12-10 but is open again), so the first fix did not hold
[WARNING] resolution-time-mismatch x1
  127: resolution time says 2 hours but created to resolved spans 24 hours
[WARNING] resolved-not-closed x1
  115: ticket was resolved 2026-11-01, more than 14 days before the audit date, and was never closed
[WARNING] stale-open x1
  114: ticket has been pending since 2026-11-20, more than 14 days before the audit date
1
```

The clean sample passes with a health score of 100
and exits 0, even under `--check --strict`:

```bash
python3 freshdesk_ticket_doctor.py samples/clean.csv --as-of 2026-12-13 --check --strict
echo $?
```

```
freshdesk-ticket-doctor 1.0.0
Tickets: 5  Open or pending: 3
Audit date: 2026-12-13 00:00  First response target: 4 hours  Stale limit: 14 days  Duplicate window: 7 days
Health score: 100/100
Errors: 0  Warnings: 0
Busiest group: Billing with 2 open tickets

Status summary:
  open       2
  pending    1
  resolved   1
  closed     1
  unknown    0
Priority summary:
  low        0
  medium     4
  high       1
  urgent     0
  unknown    0
Total reopens across tickets: 0

Open tickets per agent:
agent             open errors warnings
Ana Ruiz             1      0        0
Sara Kim             1      0        0
Tom Reed             1      0        0

Open tickets per group:
group             open errors warnings
Billing              2      0        0
Support              1      0        0
Most loaded agent: Ana Ruiz with 1 open ticket
Busiest group: Billing with 2 open tickets

Per-ticket health table (riskiest first):
ticket   subject                  status    priority agent          errors warnings score risk  
201      Refund request for order open      high     Sara Kim            0        0     0 LOW   
202      Cannot log in after pass open      medium   Tom Reed            0        0     0 LOW   
203      Waiting on customer docu pending   medium   Ana Ruiz            0        0     0 LOW   
204      Invoice shows the wrong  resolved  medium   Sara Kim            0        0     0 LOW   
205      Closed cleanly           closed    medium   Sara Kim            0        0     0 LOW   

No findings. This export is clean.
0
```

The warnings-only sample has 3 warnings and no
errors, so it exits 0 by default and 1 under
`--strict` or `--fail-on warning`:

```bash
python3 freshdesk_ticket_doctor.py samples/warnings-only.csv --as-of 2026-12-13
echo $?
python3 freshdesk_ticket_doctor.py samples/warnings-only.csv --as-of 2026-12-13 --strict > /dev/null
echo $?
```

```
freshdesk-ticket-doctor 1.0.0
Tickets: 3  Open or pending: 2
Audit date: 2026-12-13 00:00  First response target: 4 hours  Stale limit: 14 days  Duplicate window: 7 days
Health score: 80/100
Errors: 0  Warnings: 3
Busiest group: Support with 1 open ticket

Status summary:
  open       1
  pending    1
  resolved   1
  closed     0
  unknown    0
Priority summary:
  low        1
  medium     2
  high       0
  urgent     0
  unknown    0
Total reopens across tickets: 0

Open tickets per agent:
agent             open errors warnings
Ana Ruiz             1      0        1
Sara Kim             1      0        1

Open tickets per group:
group             open errors warnings
Support              1      0        1
Technical            1      0        1
Most loaded agent: Ana Ruiz with 1 open ticket
Busiest group: Support with 1 open ticket

Per-ticket health table (riskiest first):
ticket   subject                  status    priority agent          errors warnings score risk  
301      Waiting on the vendor fo pending   medium   Ana Ruiz            0        1     3 LOW   
302      Old resolved ticket neve resolved  low      Tom Reed            0        1     3 LOW   
303      Slow first reply example open      medium   Sara Kim            0        1     3 LOW   

Findings by code:
  stale-open x1
  resolved-not-closed x1
  late-first-response x1

Findings:
[WARNING] late-first-response x1
  303: first response came 8 hours after creation, past the 4-hour first response target
[WARNING] resolved-not-closed x1
  302: ticket was resolved 2026-11-01, more than 14 days before the audit date, and was never closed
[WARNING] stale-open x1
  301: ticket has been pending since 2026-11-20, more than 14 days before the audit date
0
1
```

JSON output carries the same summary plus every
finding. The start of the real JSON for the sample
file (the run exits 1, as above):

```bash
python3 freshdesk_ticket_doctor.py samples/sample.csv --as-of 2026-12-13 --json
```

```
{
  "tool": "freshdesk-ticket-doctor",
  "version": "1.0.0",
  "as_of": "2026-12-13T00:00:00",
  "summary": {
    "tickets": 29,
    "findings": 29,
    "errors": 21,
    "warnings": 8,
    "health_score": 23,
    "open_tickets": 21,
    "status_counts": {
      "open": 19,
      "pending": 2,
      "resolved": 4,
      "closed": 3,
      "unknown": 1
    },
    "priority_counts": {
      "low": 1,
      "medium": 23,
      "high": 3,
      "urgent": 1,
      "unknown": 1
    },
    "total_reopens": 2,
    "findings_by_code": {
      "date-contradiction": 2,
  ...
```

More ways to run it:

```bash
# Report only, never fail the build
python3 freshdesk_ticket_doctor.py tickets.csv --fail-on never

# CI gate that also fails on warnings
python3 freshdesk_ticket_doctor.py tickets.csv --check --strict

# Tighter first response target, longer stale window
python3 freshdesk_ticket_doctor.py tickets.csv --first-response-hours 1 --stale-days 30

# Every finding, not just examples, written to a file
python3 freshdesk_ticket_doctor.py tickets.csv --verbose --out report.txt

# Per-ticket health table as CSV for a spreadsheet triage review
python3 freshdesk_ticket_doctor.py tickets.csv --table-out table.csv

# Read from stdin
cat tickets.csv | python3 freshdesk_ticket_doctor.py -
```

## Options

| Option | Default | Meaning |
| --- | --- | --- |
| `--first-response-hours` | 4 | First response target in hours. |
| `--stale-days` | 14 | Open age and resolved-not-closed limit in days. |
| `--dup-days` | 7 | Duplicate window in days. |
| `--urgent-days` | 1 | Urgent open limit in days. |
| `--high-days` | 3 | High priority open limit in days. |
| `--as-of` | now | Date to compare against, for example 2026-12-13. |
| `--json` | off | Emit JSON instead of text. |
| `--check` | off | Exit 1 if any error is found. |
| `--strict` | off | Also exit 1 on warnings. |
| `--fail-on` | error | Severity that exits 1: error, warning, or never. |
| `--verbose` | off | Show every finding, not just examples. |
| `--max-examples` | 5 | Findings shown per code in the text report. |
| `--out` | none | Write the report to a file. |
| `--table-out` | none | Write the per-ticket health table (ticket, subject, status, priority, agent, errors, warnings, score, risk) to a CSV file, riskiest first. The text report is unchanged. |
| `--worst-out` | none | Write the ids of tickets with a risk score of 10 or more, one per line, to a file. |
| `--version` | none | Print the version and exit. |

Exit codes: 0 when nothing at or above the
`--fail-on` severity was found, 1 when it was, and
2 for a usage error such as an unreadable file, a
bad `--as-of` date, or a negative threshold. Because
`--fail-on` defaults to `error`, a plain run on a
file with errors exits 1; use `--fail-on never` for
a report-only run. `--check` forces the error gate
and `--strict` forces the warning gate.

## Edge cases and judgment calls

* The no-first-response check only runs on open or
  pending tickets. A resolved or closed ticket with
  no first response is reported once, by
  `resolved-no-first-response`, not twice.
* A late first response is a warning, not an error,
  and it fires on resolved tickets too, because the
  breach already happened. A missing first response
  on an open ticket is the error.
* `first-response-overdue` uses the export's own
  First response due by field, so it can fire even
  inside the `--first-response-hours` window when
  the account SLA is tighter, and it can stay silent
  past the window when the SLA is looser. The two
  checks answer different questions.
* Boundary rules are strict-greater: a first
  response exactly `--first-response-hours` after
  creation passes, one minute more warns; a ticket
  created exactly that long ago with no response
  passes, because it is not late yet; an urgent
  ticket open exactly `--urgent-days` passes; two
  tickets exactly `--dup-days` apart are duplicates,
  one day more apart are not.
* A reopened ticket is one that is open or pending
  again and either has a reopened count above zero
  or carries a resolved time. One warning per
  ticket, naming both signals when both are present.
  A ticket that was reopened and resolved again
  passes, because the fix held the second time.
* Subject normalization lowercases and drops every
  character that is not a letter or digit, so
  "Refund request for order 4821", "REFUND REQUEST
  FOR ORDER 4821!", and "refund-request-for-order-4821"
  all count as the same subject. Duplicates are
  compared against the previous ticket in the same
  requester-and-subject group in created order, and
  requester emails compare case-insensitively.
* A placeholder subject is one of a small fixed list
  (empty, No subject, (No Subject), N/A, -, none,
  untitled, no title, test, testing), compared after
  the same normalization as duplicates.
* An invalid status skips the status-dependent
  checks for that ticket while the other checks
  still run, and the ticket counts as unknown in the
  status summary. Freshdesk custom statuses will
  land here; rename them to the four standard labels
  in the export if that noise bothers you.
* A first response value that is present but
  unreadable never also produces a no-first-response
  error, because the invalid-timestamp error already
  flags it and lateness cannot be proved.
* `Resolution time` as a timestamp is read as the
  resolved moment when no Resolved time supplied
  one. As a duration it is cross-checked against
  created to resolved, and only a large disagreement
  (more than an hour and more than half the span)
  warns, because business-hours resolution times
  legitimately differ from wall-clock spans.
* Due by and first response due by times in the
  future are normal and never flagged as future
  timestamps; only created, first response, resolved,
  and closed times are.
* A row with no ticket id is still audited and
  reported by its row number. Findings are
  attributed to tickets by source line, so two rows
  sharing one ticket id are scored separately in the
  per-ticket table.
* `personal-requester-domain` compares the
  normalized (lowercased) requester domain against
  gmail.com, yahoo.com, hotmail.com, outlook.com,
  icloud.com, aol.com, protonmail.com, and
  proton.me, so `MAYA@GMAIL.COM` fires too. A ticket
  filed from a personal address is usually a test
  row or a mistyped work email, and replies to it
  may never reach the requester at work. Tickets
  with no requester email do not fire, because they
  already carry the `no-requester-email` error.
* The health score divides by the ticket count, so
  one error in a 5-ticket export costs 20 points and
  one error in a 500-ticket export costs almost
  nothing. It is a triage signal, not a grade.

## Tests

130 unit tests, standard library only:

```bash
python3 -m unittest discover -s tests
```

## License

MIT. Copyright 2026 Amir Hussain. See LICENSE.
