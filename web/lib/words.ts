/** Plain words for reason codes and for who decided. */
const REASONS: Record<string, string> = {
  QUANTITY_AGREES: "Number checks out", CALCULATION_AGREES: "Arithmetic checks out", READING_AGREES: "Matches the tool result", AGGREGATE_AGREES: "Recalculated and correct",
  COUNT_AGREES: "Count matches the tool result", CHANGE_AGREES: "Change matches the tool result", LIMIT_AGREES: "Limit matches the tool result",
  GROUNDED: "Follows from the record", AUTHOR_ASSUMED: "Assumed to be the applicant’s own work", NO_OBJECTION: "No objection, no proof", CONFLICTS_WITH_RECORD: "The record says otherwise", NOT_IN_RECORD: "Not in the record",
  OVERSTATED: "Says more than the record", OBJECTION_HOLDS: "The objection stands", OBJECTION_SETTLED: "An objection, settled", LIMIT_COMPARED: "Compared by code", PERIODS_ADDED_UP: "Several periods added up", QUOTE_NOT_FOUND: "No genuine quote", JUDGE_UNAVAILABLE: "The model gave no usable answer", CHECK_FAILED: "A check stopped early",
  COUNTED_UNIT_CHANGED: "Counts something else", COUNT_MISMATCH: "Wrong count", VALUE_MISMATCH: "Wrong value", UNIT_CHANGED: "Wrong unit", METRIC_CHANGED: "A different metric",
  WRONG_BASE_OR_VALUE: "Wrong arithmetic", POINTS_VS_PERCENT: "Points told as percent", DIRECTION_REVERSED: "Direction reversed", WRONG_AGGREGATE: "Wrong aggregate",
  PER_ITEM_VS_TOTAL: "Per item or in total", BELONGS_TO_ANOTHER_ITEM: "Belongs to something else", ROLE_BELONGS_TO_ANOTHER: "Somebody else did this", SHARED_WORK_CLAIMED_ALONE: "Shared work told as solo work",
  OVERLAP_NOT_RECORDED: "Not shown to overlap", DATES_DO_NOT_OVERLAP: "The dates do not overlap", HOW_OFTEN_CHANGED: "Not as often as this", TOOL_NOT_LINKED: "Tool not linked to this work", TITLE_NOT_RECORDED: "Title not recorded",
  PRODUCT_OF_THIS_KIND: "Covered by a named product",
  OWNERSHIP_NOT_ESTABLISHED: "Role not shown", EMPLOYMENT_CLASS_CHANGED: "Different kind of work", OVERLAP_COUNTED_TWICE: "Overlapping months counted twice",
  GAP_IN_DATES: "Gap in the dates", START_DATE_MISMATCH: "Different start date", DATES_DIFFER: "Different dates", SKILL_TENURE_NOT_ESTABLISHED: "Time with this skill not shown", SETTING_CHANGED: "Private use told as professional",
  NOT_MERGED: "Not merged", NOT_IN_PRODUCTION: "Not in production", NOT_COMPLETED: "Not completed", NOT_PUBLISHED: "Not published", NOT_RELEASED: "Not released",
  AWARD_NOT_ESTABLISHED: "Award not shown", TARGET_STATED_AS_RESULT: "A goal told as a result", ONLY_PROPOSED: "Only proposed", CAUSE_NOT_ESTABLISHED: "Cause not shown", CHANGE_NOT_ESTABLISHED: "No before and after",
  DENIED_BY_RECORD: "The record denies this", UNSUPPORTED_QUANTITY: "Number not found", UNSUPPORTED_TERM: "Term not found", UNSUPPORTED_SUPERLATIVE: "Praise without proof",
  SOURCES_DISAGREE: "Sources disagree", USES_SUPERSEDED_VALUE: "Uses a corrected value", CITATION_DOES_NOT_COVER: "Wrong citation", NO_CITATION: "Nothing cited",
  EMPTY_SOURCE: "The source is empty", NOTHING_TO_CHECK: "Nothing to check", UNKNOWN_CITATION: "Cited source does not exist", INSTRUCTION_IS_NOT_EVIDENCE: "An instruction is not a fact", JOB_AD_IS_NOT_EVIDENCE: "A job ad is not evidence",
  MISSING_REPORTED_AS_VALUE: "Missing value told as a number", BAD_QUALITY_VALUE: "Bad-quality reading", RESULT_TRUNCATED: "List was cut off", STALE_REPORTED_AS_CURRENT: "Old reading told as current",
  COUNT_NOT_IN_RESULT: "Count not in the tool result", CHANGE_NOT_IN_RESULT: "Change not in the tool result", LIMIT_NOT_IN_RESULT: "Limit not in the tool result", UNIT_NOT_STATED: "Unit not stated",
  LIMIT_NOT_BREACHED: "Limit not breached", LIMIT_BREACHED: "Limit was breached", WRONG_TOOL: "Wrong tool", TOOL_AGREES: "Right tool", WRONG_ASSET: "Wrong asset", ASSET_AGREES: "Right asset", ASSET_AMBIGUOUS: "Asset not clear",
  ASSET_DROPPED: "Asset left out", WRONG_PARAMETER: "Wrong parameter", PARAMETER_AGREES: "Right parameter", PARAMETER_AMBIGUOUS: "Parameter not clear", WRONG_WINDOW: "Wrong time window",
  WINDOW_DROPPED: "Time window left out", CLOCK_MISSING: "The current time is unknown", COPIED_FROM_REQUEST: "Copied from the request, not from a result",
  WINDOW_AGREES: "Right time window", WINDOW_NOT_STATED: "No time window given", WINDOW_NOT_ESTABLISHED: "Time window not clear", GRANULARITY_AGREES: "Right granularity",
  WRONG_GRANULARITY: "Wrong granularity", FILTER_AGREES: "Right filter", WRONG_FILTER: "Wrong filter", FILTER_DROPPED: "Filter left out", MISSING_ARGUMENT: "Argument missing",
  UNKNOWN_TOOL: "No such tool", UNKNOWN_ARGUMENT: "No such argument", FORBIDDEN_ARGUMENT: "Argument not allowed", BAD_ARGUMENTS: "Arguments not valid", BAD_ARGUMENT_TYPE: "Wrong type of argument",
  BAD_WINDOW: "Time window not valid", NO_REQUEST: "No request on record",
  SLOT_NOT_CHECKED: "Nothing settles this", SLOT_SUPPORTED: "Matches a blind reading", SLOT_CONTRADICTED: "A blind reading disagrees", SLOT_INSUFFICIENT: "The request leaves this open",
  WORDS_COVERED: "Words appear in the source", WORDING_NOT_COVERED: "Words not in the source",
};

export function reason(code: string): string {
  return REASONS[code] ?? code.toLowerCase().replaceAll("_", " ");
}

export function decidedBy(who: string): string {
  if (who.startsWith("model/slots")) return "read blind by a language model";
  if (who === "model/overstatement") return "grounding model, asked whether the line says too much";
  if (who === "model/objection") return "grounding model, asked about the objection of a check";
  if (who.startsWith("model")) return "read by the grounding model";
  if (who.startsWith("judge")) return "read by a language model";
  const check = who.split("/")[1];
  return check ? `typed check: ${check.replaceAll("_", " ")}` : "typed checks";
}

/** What the failure families are called in tables. */
export function phenomenon(name: string): string {
  const text = name.replaceAll("-", " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}
