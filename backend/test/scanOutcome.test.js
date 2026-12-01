"use strict";
const { resetDb } = require("./helpers/testDb");
const test = require("node:test");
test.before(resetDb);
const assert = require("node:assert/strict");
const { scanOutcome } = require("../src/pipeline/contract");
const { buildLlmInput } = require("../src/adapters/llmInput");
const { overall } = require("../../website/dashboard/reports-data");

function measurements() {
  return [
    { stage: "signature", status: "unavailable", report: { catalog_check_complete: true, matched: false,
      reputation: { status: "unavailable", code: "REPUTATION_NOT_CONFIGURED" } } },
    { stage: "static_analysis", status: "complete", report: { hash_reputation: { status: "no_match" } } },
    { stage: "sandbox", status: "complete", report: { collection: { status: "complete" }, cleanup: { status: "complete" } } },
    { stage: "unified_ml", status: "partial", report: { mode: "experimental", inference_status: "complete",
      input_completeness: { complete: true }, experimental_result: { score: 0 }, security_verdict_eligible: false } },
  ];
}
test("finished work, a measured zero score, pending validation and an optional outage survive separately", () => {
  const stages = measurements();
  const outcome = scanOutcome("file", "completed", stages);
  assert.equal(overall({ scan_completion: outcome }), "Done");
  assert.deepEqual([outcome.scoring, outcome.validation], ["complete", "pending"]);
  assert.deepEqual(outcome.coverage, { catalog: "no_match", offline: "no_match", external: "unavailable", external_reason: "REPUTATION_NOT_CONFIGURED" });
  const reports = Object.fromEntries(stages.map(s => [s.stage, s.report]));
  const status = Object.fromEntries(stages.map(s => [s.stage, s.status]));
  const { report } = buildLlmInput({ submission_type: "file" }, reports, status);
  assert.equal(report.analysis_complete, true);
  assert.equal(report.scoring_complete, true);
  assert.equal(report.ml_analysis.verdict, null);
});
test("a failed Windows stage stays named and missing inputs cannot produce a score", () => {
  const stages = measurements();
  stages[2].status = "failed";
  stages[3].report.input_completeness.complete = false;
  const outcome = scanOutcome("file", "completed", stages);
  assert.equal(overall({ scan_completion: outcome }), "Windows Sandbox failed");
  assert.deepEqual(outcome.failed, ["sandbox"]);
  assert.equal(outcome.scoring, "unavailable");
});
test("required work follows the submission type", () => {
  const [signature] = measurements();
  assert.equal(scanOutcome("link", "completed", [signature]).state, "complete");
  const stages = [signature, { stage: "file_type", status: "complete", report: { category: "document", format: "pdf" } },
    { stage: "static_analysis", status: "skipped" }, { stage: "content_analysis", status: "complete" }];
  const outcome = scanOutcome("file", "completed", stages);
  assert.equal(outcome.state, "complete");
  assert.equal(outcome.scoring, "not_applicable");
  assert.equal(scanOutcome("file", "completed", stages.slice(0, 3)).state, "incomplete");
});

test("completion requires recorded Windows collection and cleanup even if the job exited", () => {
  const stages = measurements();
  delete stages[2].report.cleanup;
  assert.deepEqual(scanOutcome("file", "completed", stages).missing, ["sandbox"]);
  stages[2].report.cleanup = { status: "failed" };
  assert.deepEqual(scanOutcome("file", "completed", stages).failed, ["sandbox"]);
});

test("direct history pages use the owner's high-water mark and stay stable after an insert", async () => {
  const db = require("../src/db");
  const users = require("../src/store/userStore");
  const store = require("../src/store/sampleStore");
  const a = await users.createUser("history-page-a", "!no-login");
  const b = await users.createUser("history-page-b", "!no-login");
  const add = (owner, number) => db.insert("INSERT INTO samples (sha256,submission_type,user_id,original_filename) VALUES (?,'file',?,?)",
    [String(number).padStart(64, "0"), owner.id, "summary-" + number]);
  const ids = [];
  for (let i = 1; i <= 5; i++) ids.push(await add(a, i));
  await add(b, 6);
  const page = options => store.listSampleViews({ userId: a.id, limit: 2, ...options });
  const second = await page({ offset: 2 });
  assert.deepEqual(second.samples.map(s => s.sample_id), [ids[2], ids[1]]);
  assert.equal(second.through, ids[4]);
  await add(a, 7);
  const third = await page({ offset: 4, through: second.through });
  assert.deepEqual(third.samples.map(s => s.sample_id), [ids[0]]);
  assert.equal(third.total, 5);
  assert.equal((await page({ offset: 0 })).total, 6);
  assert(!("results" in third.samples[0]) && !("stages" in third.samples[0]));
});

test("an intended SHA lookup without completion evidence cannot become a catalog miss", () => {
  const signature = { stage: "signature", status: "unavailable", report: { checked: "sha256", matched: false } };
  assert.equal(scanOutcome("file", "completed", [signature]).coverage.catalog, "unavailable");
  signature.status = "complete";
  assert.equal(scanOutcome("file", "completed", [signature]).coverage.catalog, "no_match");
  signature.report.catalog_check_complete = false;
  assert.equal(scanOutcome("file", "completed", [signature]).coverage.catalog, "unavailable");
});

test("a migrated completed report reopens from the same saved outcome shown in history", async () => {
  const db = require("../src/db");
  const users = require("../src/store/userStore");
  const store = require("../src/store/sampleStore");
  const owner = await users.createUser("reopened-status-owner", "!no-login");
  const id = await db.insert("INSERT INTO samples (sha256,submission_type,user_id,original_filename) VALUES (?,'file',?,?)",
    ["a".repeat(64), owner.id, "evidence-only-report"]);
  for (const row of measurements()) {
    await db.insert("INSERT INTO results (sample_id,stage,status,report_json) VALUES (?,?,?,?)",
      [id, row.stage, row.status, JSON.stringify(row.report)]);
  }
  await store.backfillOutcomes();
  const saved = JSON.parse((await store.getSampleRow(id)).saved_outcome);
  const view = await store.getSampleView(id);
  const { verdict, ...completion } = saved;
  assert.deepEqual(view.scan_completion, completion);
  assert.deepEqual(view.verdict, verdict);
  assert.equal(completion.state, "complete");
  assert.equal(completion.coverage.external_reason, "REPUTATION_NOT_CONFIGURED");
  const history = await store.listSampleViews({ userId: owner.id, limit: 2, offset: 0 });
  assert.deepEqual(history.samples[0].scan_completion,
    { state: completion.state, failed: completion.failed, missing: completion.missing });
});
