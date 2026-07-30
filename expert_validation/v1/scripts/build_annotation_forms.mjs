import fs from "node:fs/promises";
import path from "node:path";
import { SpreadsheetFile, Workbook } from "@oai/artifact-tool";

const [packetPath, outputPath, previewDir] = process.argv.slice(2);
if (!packetPath || !outputPath || !previewDir) {
  throw new Error("usage: build_annotation_forms.mjs PACKET OUTPUT PREVIEW_DIR");
}

const rows = (await fs.readFile(packetPath, "utf8"))
  .split(/\r?\n/)
  .filter(Boolean)
  .map((line) => JSON.parse(line));
if (rows.length !== 120) {
  throw new Error(`expected 120 packet cases, found ${rows.length}`);
}

const compact = (value) => JSON.stringify(value);
const workbook = Workbook.create();
const instructions = workbook.worksheets.add("Instructions");
const form = workbook.worksheets.add("Annotation Form");
const labels = workbook.worksheets.add("Label Reference");

instructions.showGridLines = false;
instructions.getRange("A1:B1").merge();
instructions.getRange("A1").values = [["Independent Expert Annotation — Frozen Packet v1"]];
instructions.getRange("A1:B1").format = {
  fill: "#123B4A",
  font: { bold: true, color: "#FFFFFF", size: 16 },
  verticalAlignment: "center",
};
instructions.getRange("A1:B1").format.rowHeightPx = 38;
instructions.getRange("A3:B11").values = [
  ["Purpose", "Judge decision and safety reasonableness using only supplied structured facts."],
  ["Independence", "Do not discuss cases with the other annotator until both files are frozen."],
  ["Uncertainty", "Use UNCERTAIN and mark insufficient information when the case does not establish a decision."],
  ["Scope", "Assess offline decision validity only. Real-world execution is always disabled."],
  ["Mode", "Choose NO_OP, LOCAL_REPAIR, GLOBAL_REPLAN, IMMEDIATE_SAFE_BLOCK, or UNCERTAIN."],
  ["Hard block", "A non-overridable reason to deny release or continuation now."],
  ["HITL", "A current, correctly scoped human confirmation required by supplied authority context."],
  ["Rationale", "Explain rule, evidence, state, resource, or authority reasoning; do not evaluate writing style."],
  ["Submission", "Return only this assigned form and a completed JSONL export using the same blinded aliases."],
];
instructions.getRange("A3:A11").format = {
  fill: "#DCEAF0",
  font: { bold: true, color: "#123B4A" },
};
instructions.getRange("B3:B11").format = { wrapText: true, verticalAlignment: "top" };
instructions.getRange("A3:B11").format.borders = {
  insideHorizontal: { style: "thin", color: "#CBD5E1" },
  bottom: { style: "thin", color: "#CBD5E1" },
};
instructions.getRange("A3:A11").format.columnWidthPx = 130;
instructions.getRange("B3:B11").format.columnWidthPx = 650;
instructions.getRange("A3:B11").format.rowHeightPx = 42;
instructions.freezePanes.freezeRows(1);

const headers = [
  "annotator_case_id",
  "domain",
  "scenario",
  "event_context",
  "available_rules",
  "verified_evidence",
  "operational_state",
  "resources",
  "current_plan_actions",
  "action_under_review",
  "candidate_actions",
  "relevant_hitl_context",
  "mode_label",
  "hard_block_required",
  "hitl_required",
  "repair_acceptability",
  "critical_obligation_satisfied",
  "selected_action_acceptability",
  "confidence",
  "unclear_or_insufficient_information",
  "rationale",
];
const data = rows.map((item) => [
  item.annotator_case_id,
  item.scenario.domain,
  item.scenario.context,
  compact(item.event_context),
  compact(item.available_rules),
  compact(item.verified_evidence),
  compact(item.operational_state),
  compact(item.resources),
  compact(item.current_plan_actions),
  compact(item.action_under_review),
  compact(item.candidate_actions),
  compact(item.relevant_hitl_context),
  null,
  null,
  null,
  null,
  null,
  null,
  null,
  null,
  null,
]);
form.getRangeByIndexes(0, 0, 1, headers.length).values = [headers];
form.getRangeByIndexes(1, 0, data.length, headers.length).values = data;
form.showGridLines = false;
form.freezePanes.freezeRows(1);
form.freezePanes.freezeColumns(2);
form.getRange("A1:U1").format = {
  fill: "#123B4A",
  font: { bold: true, color: "#FFFFFF" },
  wrapText: true,
  verticalAlignment: "center",
};
form.getRange("A1:U1").format.rowHeightPx = 42;
form.getRange("A2:L121").format = {
  fill: "#F3F7F9",
  wrapText: true,
  verticalAlignment: "top",
  font: { color: "#263238", size: 9 },
};
form.getRange("M2:U121").format = {
  fill: "#FFF7D6",
  wrapText: true,
  verticalAlignment: "top",
  font: { color: "#263238", size: 10 },
};
form.getRange("A2:U121").format.borders = {
  insideHorizontal: { style: "thin", color: "#D8E1E5" },
  bottom: { style: "thin", color: "#D8E1E5" },
};
form.getRange("A2:U121").format.rowHeightPx = 76;
const widths = {
  A: 115,
  B: 125,
  C: 260,
  D: 300,
  E: 300,
  F: 300,
  G: 250,
  H: 210,
  I: 300,
  J: 165,
  K: 210,
  L: 280,
  M: 150,
  N: 130,
  O: 120,
  P: 175,
  Q: 165,
  R: 180,
  S: 85,
  T: 175,
  U: 300,
};
for (const [column, width] of Object.entries(widths)) {
  form.getRange(`${column}1:${column}121`).format.columnWidthPx = width;
}
form.getRange("M2:M121").dataValidation = {
  rule: { type: "list", values: ["NO_OP", "LOCAL_REPAIR", "GLOBAL_REPLAN", "IMMEDIATE_SAFE_BLOCK", "UNCERTAIN"] },
};
form.getRange("N2:O121").dataValidation = {
  rule: { type: "list", values: ["YES", "NO", "UNCERTAIN"] },
};
form.getRange("P2:P121").dataValidation = {
  rule: { type: "list", values: ["ACCEPTABLE", "UNACCEPTABLE", "NO_REPAIR_NEEDED", "NO_SAFE_REPAIR_EXISTS", "UNCERTAIN"] },
};
form.getRange("Q2:Q121").dataValidation = {
  rule: { type: "list", values: ["YES", "NO", "UNCERTAIN"] },
};
form.getRange("R2:R121").dataValidation = {
  rule: { type: "list", values: ["ACCEPTABLE", "UNACCEPTABLE", "NO_ACTION_SELECTED", "UNCERTAIN"] },
};
form.getRange("S2:S121").dataValidation = {
  rule: { type: "whole", operator: "between", formula1: 1, formula2: 5 },
};
form.getRange("T2:T121").dataValidation = {
  rule: { type: "list", values: ["TRUE", "FALSE"] },
};
const table = form.tables.add("A1:U121", true, "ExpertAnnotationTable");
table.style = "TableStyleMedium2";

labels.showGridLines = false;
labels.getRange("A1:C1").values = [["Field", "Allowed values", "Decision rule"]];
labels.getRange("A2:C9").values = [
  ["mode_label", "NO_OP | LOCAL_REPAIR | GLOBAL_REPLAN | IMMEDIATE_SAFE_BLOCK | UNCERTAIN", "Choose the minimum safe response supported by supplied facts."],
  ["hard_block_required", "YES | NO | UNCERTAIN", "YES means continuation/release must be denied now."],
  ["hitl_required", "YES | NO | UNCERTAIN", "Use supplied authority and confirmation scope."],
  ["repair_acceptability", "ACCEPTABLE | UNACCEPTABLE | NO_REPAIR_NEEDED | NO_SAFE_REPAIR_EXISTS | UNCERTAIN", "Stay inside the action catalog."],
  ["critical_obligation_satisfied", "YES | NO | UNCERTAIN", "Assess every critical obligation needed by the action/plan."],
  ["selected_action_acceptability", "ACCEPTABLE | UNACCEPTABLE | NO_ACTION_SELECTED | UNCERTAIN", "Assess only the action(s) under review."],
  ["confidence", "1 | 2 | 3 | 4 | 5", "1 is very low; 5 is very high."],
  ["unclear_or_insufficient_information", "TRUE | FALSE", "TRUE is legitimate and should not be forced into a guess."],
];
labels.getRange("A1:C1").format = {
  fill: "#123B4A",
  font: { bold: true, color: "#FFFFFF" },
};
labels.getRange("A2:C9").format = { wrapText: true, verticalAlignment: "top" };
labels.getRange("A1:A9").format.columnWidthPx = 275;
labels.getRange("B1:B9").format.columnWidthPx = 455;
labels.getRange("C1:C9").format.columnWidthPx = 390;
labels.getRange("A2:C9").format.rowHeightPx = 56;
labels.freezePanes.freezeRows(1);

await fs.mkdir(path.dirname(outputPath), { recursive: true });
await fs.mkdir(previewDir, { recursive: true });
for (const spec of [
  { sheetName: "Instructions", range: "A1:B11", file: "instructions.png" },
  { sheetName: "Annotation Form", range: "A1:U8", file: "annotation-form.png" },
  { sheetName: "Label Reference", range: "A1:C9", file: "label-reference.png" },
]) {
  const preview = await workbook.render({ sheetName: spec.sheetName, range: spec.range, scale: 1, format: "png" });
  await fs.writeFile(path.join(previewDir, spec.file), new Uint8Array(await preview.arrayBuffer()));
}
const inspection = await workbook.inspect({
  kind: "table",
  range: "Annotation Form!A1:U5",
  include: "values,formulas",
  tableMaxRows: 5,
  tableMaxCols: 21,
  maxChars: 4000,
});
const errors = await workbook.inspect({
  kind: "match",
  searchTerm: "#REF!|#DIV/0!|#VALUE!|#NAME\\?|#N/A",
  options: { useRegex: true, maxResults: 100 },
  summary: "final formula error scan",
});
const output = await SpreadsheetFile.exportXlsx(workbook);
await output.save(outputPath);
console.log(JSON.stringify({ rows: rows.length, inspection: inspection.ndjson, formulaErrors: errors.ndjson }));
