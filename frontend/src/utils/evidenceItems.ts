import { ExtractionResult } from "../types";

export type EvidenceCategory = "vitals" | "medications" | "instructions" | "metadata";

export interface CollectedEvidenceItem {
  fieldKey: string;
  category: EvidenceCategory;
  label: string;
  span: [number, number];
  quote: string;
  pageNumber?: number;
  bbox?: number[];
}

interface PositionedValue {
  value?: unknown;
  span?: [number, number];
  page_number?: number;
  bbox?: number[];
}

const DICT_CATEGORIES: Array<{
  prop: "vitals" | "instructions" | "metadata";
  category: EvidenceCategory;
  keyPrefix: string;
}> = [
  { prop: "vitals", category: "vitals", keyPrefix: "vitals" },
  { prop: "instructions", category: "instructions", keyPrefix: "instr" },
  { prop: "metadata", category: "metadata", keyPrefix: "meta" },
];

export function collectEvidenceItems(
  extracted: ExtractionResult,
  resolvePageNumber?: (span: [number, number], explicitPage?: number) => number,
): CollectedEvidenceItem[] {
  const items: CollectedEvidenceItem[] = [];

  for (const { prop, category, keyPrefix } of DICT_CATEGORIES) {
    Object.entries(extracted[prop] || {}).forEach(([k, v]) => {
      const entry = v as PositionedValue | undefined;
      if (!entry?.span) return;
      items.push({
        fieldKey: `${keyPrefix}.${k}`,
        category,
        label: k,
        span: entry.span,
        quote: String(entry.value ?? ""),
        pageNumber: resolvePageNumber ? resolvePageNumber(entry.span, entry.page_number) : entry.page_number,
        bbox: entry.bbox,
      });
    });
  }

  (extracted.medications || []).forEach((m, i) => {
    if (!m?.span) return;
    const med = m as typeof m & { page_number?: number; bbox?: number[] };
    const medId = m.id || m.source_occurrence_id || `med_${i}`;
    items.push({
      fieldKey: `med.${medId}.name`,
      category: "medications",
      label: m.name,
      span: m.span,
      quote: m.name,
      pageNumber: resolvePageNumber ? resolvePageNumber(m.span, med.page_number) : med.page_number,
      bbox: med.bbox,
    });
  });

  return items;
}
