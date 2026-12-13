# Changelog

## 1.0.0 - 2026-12-13

Initial release.

* Freshdesk tickets audit over a tickets CSV export:
  open tickets with no agent, open tickets with no
  first response past the first response target,
  tickets past their first response due by or due by
  time and still open, urgent tickets open past N
  days, high priority tickets open past N days,
  stale open tickets, tickets resolved with no agent
  or no first response, status and date
  contradictions (first response, resolved, or
  closed time before the created time, closed before
  resolved), resolved tickets never closed, missing
  resolved and closed times, reopened tickets,
  duplicate tickets (same requester and normalized
  subject within N days), tickets whose subject is
  empty or a bare placeholder, tickets with no
  requester email, open tickets with no group, a
  stated resolution time that disagrees with created
  to resolved, and bad data such as malformed rows,
  invalid dates, durations and counts, invalid
  statuses and priorities, future timestamps, and
  duplicate ticket ids.
* Per-agent and per-group open ticket tables, a
  status and priority summary including unknown, a
  per-ticket health table ranked riskiest first
  (risk score 10 per error, 3 per warning; HIGH 20+,
  MEDIUM 6+), findings by code, findings grouped by
  code with capped examples, and a health score
  (100 minus 100 per error and 20 per warning,
  divided by the ticket count, floored at 0).
* Header aliases matched case-insensitively, with
  underscores and hyphens counting as spaces, so
  Ticket ID, ticket_id, and TICKET-ID all match, and
  Assigned To, Team, Title, and Email style exports
  work as-is. Freshdesk API numeric status codes
  (2 to 5) and priority codes (1 to 4) are accepted
  alongside the labels.
* First response time and Resolution time are
  accepted as timestamps or as durations (plain
  hours, clock form, or unit form such as 2h 30m),
  because the ticket export carries timestamps and
  some analytics exports carry durations. A first
  response duration is read as time from creation. A
  resolution duration is cross-checked against
  created to resolved, warning only on a large
  disagreement.
* Subject normalization lowercases and drops every
  character that is not a letter or digit, so
  "Refund request for order 4821", "REFUND REQUEST
  FOR ORDER 4821!", and "refund-request-for-order-4821"
  all count as the same subject. One finding per
  later ticket, naming the ticket it duplicates.
  Requester emails are compared case-insensitively.
* Judgment calls, all documented in the README edge
  cases: the no-first-response check only runs on
  open or pending tickets, so a resolved ticket with
  no first response is reported once, by the
  resolved-no-first-response error. A late first
  response is a warning and fires on resolved
  tickets too. The first-response-overdue error uses
  the export's own First response due by field, so
  it is independent of the --first-response-hours
  target. A reopened ticket is open or pending again
  with a reopened count above zero or a resolved
  time, reported once with both signals named. An
  invalid status skips the status-dependent checks
  for that ticket while the other checks still run.
  A first response value that is present but
  unreadable never also produces a no-first-response
  error. A row with no ticket id is still audited,
  reported by its row number. Due by times in the
  future are never flagged as future timestamps. A
  placeholder subject is one of a small fixed list
  (empty, No subject, (No Subject), N/A, -, none,
  untitled, no title, test, testing), compared after
  the same normalization as duplicates.
* Boundary rules are strict-greater: a first
  response exactly --first-response-hours after
  creation passes, one minute more warns; a ticket
  created exactly that long ago with no response
  passes; an urgent ticket open exactly
  --urgent-days passes; two tickets from the same
  requester with the same subject exactly --dup-days
  apart are duplicates, one day more apart are not.
* Defensive timestamp parsing (ISO 8601 with or
  without a timezone, plus common day/month/year
  forms); a bad row is reported as a finding and
  never crashes the run. UTF-8 BOM headers and extra
  columns handled. A CSV can be read from a file or
  from stdin with "-".
* Findings carry a ticket id, a check code, a
  severity (error or warning), and a message; errors
  and warnings are counted in the summary.
* Text and --json output, --out file output,
  --first-response-hours, --stale-days, --dup-days,
  --urgent-days, --high-days, and --as-of
  thresholds, --max-examples and --verbose finding
  caps, and a --check, --strict, and --fail-on CI
  gate that exits 1 on errors by default and on
  warnings with --strict or --fail-on warning.
* Zero dependencies, Python 3.9 or newer.
