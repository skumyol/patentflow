/** `pnpm test` — Node's built-in runner (`node --test`), no framework, no new
 * dependency. Node 24 strips the types, so this runs the real source.
 *
 * Only the deadline maths is covered: it is the one piece of frontend logic
 * with branches and date arithmetic, and getting it wrong tells an attorney a
 * lapsed deadline is still open. The label lookups are flat maps and need no
 * test. */

import assert from "node:assert/strict";
import { test } from "node:test";
import {
  compareDeadlines,
  daysUntil,
  deadlineGroup,
  deadlineTagFor,
  formatDate,
  groupDeadlines,
} from "./status.ts";

// Built from local components on purpose. A fixed instant ("...T21:30+03:00")
// lands on a different calendar day depending on the machine's timezone, which
// makes the expected values below depend on where the test runs. "Local noon on
// 6 Aug 2026" means the same thing everywhere.
const NOW = new Date(2026, 7, 6, 12, 0);

test("daysUntil counts calendar days, not elapsed 24h periods", () => {
  assert.equal(daysUntil("2026-08-06", NOW), 0);
  assert.equal(daysUntil("2026-08-07", NOW), 1);
  assert.equal(daysUntil("2026-08-20", NOW), 14);
  assert.equal(daysUntil("2026-08-01", NOW), -5);
});

test("daysUntil ignores the clock, only the local calendar date", () => {
  // The whole point of the UTC pinning: a deadline is a calendar date, so the
  // count must not shift as the user's wall clock crosses noon or midnight.
  // Drop the pinning and the late-evening case comes back a day short.
  const earlyMorning = new Date(2026, 7, 6, 0, 1);
  const lateEvening = new Date(2026, 7, 6, 23, 59);
  assert.equal(daysUntil("2026-08-20", earlyMorning), 14);
  assert.equal(daysUntil("2026-08-20", lateEvening), 14);
});

test("overdue deadlines read as overdue, not as time remaining", () => {
  const tag = deadlineTagFor("pending", "2026-08-01", NOW);
  assert.equal(tag.variant, "red");
  assert.equal(tag.label, "5 gün gecikti");
});

test("the last day is red, not bronze", () => {
  assert.equal(deadlineTagFor("pending", "2026-08-06", NOW).variant, "red");
});

test("urgency tiers straddle the 14-day boundary", () => {
  assert.equal(deadlineTagFor("pending", "2026-08-20", NOW).variant, "bronze");
  assert.equal(deadlineTagFor("pending", "2026-08-21", NOW).variant, "neutral");
});

test("a completed deadline never shows as overdue", () => {
  const tag = deadlineTagFor("completed", "2020-01-01", NOW);
  assert.equal(tag.variant, "green");
  assert.equal(tag.label, "Tamamlandı");
});

test("settled deadlines sort below live ones, however old", () => {
  // Observed for real: sorting on due_date alone floated a deadline completed
  // in January above one that was 17 days overdue.
  const sorted = [
    { status: "completed", due_date: "2026-01-10" },
    { status: "pending", due_date: "2026-11-15" },
    { status: "pending", due_date: "2026-07-20" },
  ].sort(compareDeadlines);

  assert.deepEqual(
    sorted.map((d) => d.due_date),
    ["2026-07-20", "2026-11-15", "2026-01-10"],
  );
});

test("a deadline due today is this week, not overdue", () => {
  // The off-by-one that matters: due today has not been missed yet.
  assert.equal(deadlineGroup("pending", "2026-08-06", NOW), "buHafta");
  assert.equal(deadlineGroup("pending", "2026-08-05", NOW), "geciken");
});

test("the this-week boundary is 7 calendar days", () => {
  assert.equal(deadlineGroup("pending", "2026-08-13", NOW), "buHafta");
  assert.equal(deadlineGroup("pending", "2026-08-14", NOW), "yaklasan");
});

test("a settled deadline never lands in an urgency group", () => {
  assert.equal(deadlineGroup("completed", "2020-01-01", NOW), "tamamlanan");
  assert.equal(deadlineGroup("cancelled", "2020-01-01", NOW), "tamamlanan");
});

test("groupDeadlines buckets and sorts within each bucket", () => {
  const grouped = groupDeadlines(
    [
      { status: "pending", due_date: "2026-09-30" },
      { status: "pending", due_date: "2026-07-01" },
      { status: "completed", due_date: "2026-01-01" },
      { status: "pending", due_date: "2026-08-08" },
      { status: "pending", due_date: "2026-07-20" },
    ],
    NOW,
  );

  // Overdue sorted oldest-first — the most overdue is the most urgent.
  assert.deepEqual(
    grouped.geciken.map((d) => d.due_date),
    ["2026-07-01", "2026-07-20"],
  );
  assert.deepEqual(
    grouped.buHafta.map((d) => d.due_date),
    ["2026-08-08"],
  );
  assert.deepEqual(
    grouped.yaklasan.map((d) => d.due_date),
    ["2026-09-30"],
  );
  assert.equal(grouped.tamamlanan.length, 1);
});

test("formatDate renders Turkish order and survives junk", () => {
  assert.equal(formatDate("2026-08-06"), "06.08.2026");
  assert.equal(formatDate(null), "—");
  assert.equal(formatDate("not-a-date"), "not-a-date");
});
