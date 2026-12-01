"use strict";
const crypto = require("node:crypto");
const config = require("../config");
const STAGES = ["signature", ...(config.contentAnalyzerPath ? ["file_type"] : []), "static_analysis",
  ...(config.contentAnalyzerPath ? ["content_analysis"] : []), "static_ml", "sandbox", "unified_ml", "llm"];
const TERMINAL = new Set(["complete", "failed", "unavailable", "skipped", "partial"]);
function analysisRunId(jobId) {
  const bytes = crypto.createHash("sha256").update(`${config.queueNamespace}:${jobId}`).digest().subarray(0, 16);
  bytes[6] = (bytes[6] & 15) | 80; bytes[8] = (bytes[8] & 63) | 128;
  const h = bytes.toString("hex");
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`;
}

const OUTCOME_VERSION = 3;
const active = new Set(["queued", "running"]);
const probability = value => Number.isFinite(value) && value >= 0 && value <= 1;

function modelOutcome(stage, required) {
  if (!required) return { scoring: "not_applicable", validation: "not_applicable" };
  const report = stage?.report;
  if (report?.mode === "experimental") {
    const complete = ["partial", "complete"].includes(stage.status) && report.inference_status === "complete" &&
      report.input_completeness?.complete === true && probability(report.experimental_result?.score);
    return { scoring: complete ? "complete" : "unavailable", validation: "pending" };
  }
  // These fields are emitted together only after the validated predictor has checked its artifact.
  const approved = stage?.status === "complete" && report?.status === "complete" &&
    report.input_completeness?.complete === true && probability(report.score) && report.provenance && report.evaluation;
  return { scoring: approved ? "complete" : "unavailable", validation: approved ? "validated" : "unavailable" };
}

function requiredStages(type, rows) {
  if (type === "link") return ["signature"];
  const detected = rows.file_type?.report;
  if (rows.static_analysis?.status === "skipped" && detected?.format &&
      !["pe", "dos", "dos_com"].includes(detected.format) && detected.category !== "unknown") {
    return ["signature", "file_type", "content_analysis"];
  }
  return ["signature", "static_analysis", "sandbox", "unified_ml"];
}

// The persisted projection contains measured stage states and coverage, without telemetry or model scores.
function scanOutcome(type, jobStatus, stages) {
  const rows = Object.fromEntries(stages.map(row => [row.stage, row]));
  const signature = rows.signature;
  const sig = signature?.report;
  const catalogChecked = typeof sig?.matched === "boolean" &&
    (sig.catalog_check_complete === true || (sig.catalog_check_complete == null && signature.status === "complete"));
  const required = requiredStages(type, rows);
  const model = modelOutcome(rows.unified_ml, required.includes("unified_ml"));
  const windows = rows.sandbox?.report;
  const completed = key => {
    if (key === "signature") return catalogChecked;
    if (key === "unified_ml") return model.scoring === "complete";
    if (key === "sandbox") return rows.sandbox?.status === "complete" &&
      windows?.collection?.status === "complete" && windows?.cleanup?.status === "complete";
    return rows[key]?.status === "complete";
  };
  const failed = [], missing = [];
  for (const key of required) {
    if (completed(key)) continue;
    if (rows[key]?.status === "failed" || (key === "sandbox" && windows?.cleanup?.status === "failed")) failed.push(key);
    else missing.push(key);
  }
  let state = "complete";
  if (failed.length || (missing.length && jobStatus === "failed")) state = "failed";
  else if (missing.length) state = active.has(jobStatus) ? jobStatus : "incomplete";
  const offline = rows.static_analysis?.report?.hash_reputation;
  return {
    version: OUTCOME_VERSION, state, failed, missing, ...model,
    coverage: {
      catalog: catalogChecked ? (sig.matched ? "match" : "no_match") : "unavailable",
      offline: type === "link" ? "not_applicable" : offline?.status || "unavailable",
      external: sig?.reputation?.status || "unavailable",
      external_reason: sig?.reputation?.code || null,
    },
  };
}
module.exports = { STAGES, TERMINAL, analysisRunId, scanOutcome, OUTCOME_VERSION };
