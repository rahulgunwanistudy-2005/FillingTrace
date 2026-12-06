export type Status = "pass" | "fail" | "incomplete" | "incomparable";

export interface Locator {
  source_id: string;
  accession: string;
  document: string;
  source_url: string;
  table_title: string;
  section_heading: string;
  scope_sentence: string;
  table_char_start: number;
  row_index: number | null;
  row_label: string;
  column_index: number | null;
  column_label: string;
  cell_char_start: number | null;
  cell_char_end: number | null;
  printed_page: number | null;
  page_footer: string;
}

export interface Fact {
  key: string;
  issuer: string;
  cik: string;
  scope: string;
  table: string;
  measure: string;
  label: string;
  role: string;
  period: string;
  period_type: string;
  period_start: string | null;
  period_end: string;
  units: string;
  vintage: string;
  filing_fiscal_year: number;
  status: string;
  value: number | null;
  raw_text: string;
  locator: Locator;
}

export interface Check {
  id: string;
  control: string;
  name: string;
  vintage: string | null;
  period: string | null;
  status: Status;
  expected: number | null;
  computed: number | null;
  variance: number | null;
  formula: string;
  inputs: string[];
  message: string;
  basis?: string;
  breaks?: string[];
}

export interface FactRef {
  key: string;
  value: number | null;
  status: string;
  raw: string;
  label: string;
}

export interface Component extends FactRef {
  measure: string;
  contribution: number | null;
}

export interface Rollforward {
  vintage: string;
  period: string;
  units: string;
  opening: FactRef | null;
  additions: FactRef | null;
  components: Component[];
  reductions_reported: FactRef | null;
  net_change_reported: FactRef | null;
  closing_reported: FactRef | null;
  recomputed: { reductions: number | null; net_change: number | null; closing: number | null };
  check_ids: string[];
}

export interface CompSide {
  key: string;
  value: number | null;
  status: string;
  raw: string;
  units: string;
}

export interface CompRow {
  measure: string;
  label: string;
  original: CompSide | null;
  comparative: CompSide | null;
  difference: number | null;
  status: "match" | "break" | "incomparable" | "missing";
  reason: string;
}

export interface Comparative {
  period: string;
  original_vintage: string;
  comparative_vintage: string;
  rows: CompRow[];
  counts: Record<string, number>;
  status: Status;
}

export interface Ratio {
  id: string;
  label: string;
  numerator: number;
  denominator: number;
  exact: string;
  decimal: string;
  percent_display: string;
}

export interface Driver {
  vintage: string;
  from: string;
  to: string;
  status: string;
  closing: { from: number; to: number; change: number };
  net_change: { from: number; to: number; swing: number };
  additions: { from: number; to: number; delta: number; effect_on_net: number; keys: string[] };
  reductions: { from: number; to: number; delta: number; effect_on_net: number };
  components: { measure: string; label: string; from: number; to: number; delta: number; effect_on_net: number; keys: string[] }[];
  identity: { formula: string; holds: boolean };
  ratios: Ratio[];
}

export interface SourceMeta {
  source_id: string;
  issuer: string;
  cik: string;
  form: string;
  fiscal_year: number;
  periods: number[];
  accession: string;
  filing_date: string;
  primary_document: string;
  url: string;
  index_url: string;
  original_sha256: string;
  original_bytes: number;
  excerpt_file: string;
  excerpt_range: [number, number];
  excerpt_sha256: string;
  capture: string;
  capture_method: string;
  publisher_pdf: { url: string; sha256: string; printed_page: number; pdf_page_index: number; crosscheck: string; role: string };
  role: string;
}

export interface Composition {
  vintage: string;
  date: string;
  residential_real_estate: { key: string; value: number } | null;
  auto_and_other: { key: string; value: number } | null;
  total: { key: string; value: number } | null;
  residential_share: Ratio | null;
}

export interface Narrative {
  claim_id: string;
  topic: string;
  applies_to: string;
  statement: string;
  vintage: string;
  source_url: string;
  printed_page: number | null;
  block_char_start: number;
}

export interface SeriesRow {
  period: string;
  vintage: string;
  basis: string;
  opening: number;
  additions: number;
  reductions_reported: number;
  reductions_recomputed: number;
  net_change_reported: number;
  net_change_recomputed: number;
  closing_reported: number;
  closing_recomputed: number;
}

export interface Scenario {
  scenario_id: string;
  title: string;
  purpose: string;
  mutations: Record<string, string>[];
  expected_failing_controls: string[];
  observed_failing_controls: string[];
  observed_non_pass: string[];
}

export interface Review {
  digest: string;
  versions: Record<string, string>;
  facts: Fact[];
  rollforwards: Rollforward[];
  series: SeriesRow[];
  checks: Check[];
  check_counts: Record<Status, number>;
  controls: Record<string, string>;
  comparative: Comparative;
  composition: Composition[];
  drivers: Driver[];
  headline: Driver;
  narratives: Narrative[];
  interpretation: { reported: string[]; decomposition: string[]; analyst: string[]; open_questions: string[] };
  sources: SourceMeta[];
  data_label: string;
  test_mode: boolean;
  scenario?: Scenario;
}

export interface ScenarioSummary {
  scenario_id: string;
  title: string;
  purpose: string;
  expected_failing_controls: string[];
}
