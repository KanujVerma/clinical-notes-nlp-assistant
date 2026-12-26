// frontend/src/components/NoteViewer.tsx
import { ExtractionResult } from "../types";
import { collectEvidenceItems } from "../utils/evidenceItems";

const CAT_BG: Record<string, string> = {
  vitals:       "bg-blue-100 text-blue-900",
  medications:  "bg-green-100 text-green-900",
  instructions: "bg-amber-100 text-amber-900",
  metadata:     "bg-violet-100 text-violet-900",
};

const CAT_BORDER_B: Record<string, string> = {
  vitals:       "border-blue-500",
  medications:  "border-green-500",
  instructions: "border-amber-400",
  metadata:     "border-violet-400",
};

const CAT_RING: Record<string, string> = {
  vitals:       "ring-blue-400",
  medications:  "ring-green-400",
  instructions: "ring-amber-300",
  metadata:     "ring-violet-400",
};

const SECTION_LABEL: Record<string, string> = {
  metadata:     "METADATA",
  vitals:       "VITALS",
  medications:  "MEDICATIONS",
  instructions: "INSTRUCTIONS",
};

function collectSpans(extracted: ExtractionResult) {
  return collectEvidenceItems(extracted)
    .map((item) => ({
      start: item.span[0],
      end: item.span[1],
      category: item.category,
      fieldKey: item.fieldKey,
      label: item.label,
    }))
    .sort((a, b) => a.start - b.start || b.end - a.end);
}

interface Props {
  rawText: string;
  extracted: ExtractionResult;
  activeKey: string | null;
  onSpanClick: (fieldKey: string) => void;
}

export default function NoteViewer({ rawText, extracted, activeKey, onSpanClick }: Props) {
  const spans = collectSpans(extracted);
  const parts: React.JSX.Element[] = [];
  const seenCategories = new Set<string>();
  let pos = 0;

  for (let i = 0; i < spans.length; i++) {
    const span = spans[i];
    if (span.end <= pos || span.end <= span.start) {
      continue;
    }

    // Insert section divider on first occurrence of each category (in document order)
    if (!seenCategories.has(span.category)) {
      seenCategories.add(span.category);
      parts.push(
        <div key={`section-${span.category}`} className="border-t border-slate-100 mt-3 pt-2 mb-1">
          <span className="text-[9px] font-bold uppercase tracking-[0.15em] text-slate-400">
            {SECTION_LABEL[span.category]}
          </span>
        </div>
      );
    }

    const renderStart = Math.max(span.start, pos);

    // Plain text before this span
    if (renderStart > pos) {
      parts.push(<span key={`text-${pos}`}>{rawText.slice(pos, renderStart)}</span>);
    }

    // Highlighted span (clamped to pos so overlapping spans never rewind or duplicate text)
    const isActive = activeKey === span.fieldKey;
    parts.push(
      <mark
        key={`mark-${i}-${span.fieldKey}-${renderStart}`}
        title={`${span.category}: ${span.label}`}
        onClick={() => onSpanClick(span.fieldKey)}
        className={[
          "rounded px-0.5 border-b-2 cursor-pointer transition-all duration-150",
          CAT_BG[span.category],
          CAT_BORDER_B[span.category],
          isActive ? `ring-2 ring-offset-0 ${CAT_RING[span.category]} font-semibold` : "",
        ].join(" ")}
      >
        {rawText.slice(renderStart, span.end)}
      </mark>
    );
    pos = span.end;
  }

  // Remaining text after last span
  if (pos < rawText.length) {
    parts.push(<span key="text-end">{rawText.slice(pos)}</span>);
  }

  return (
    <div className="h-full overflow-y-auto px-5 py-3.5 font-mono text-[11.5px] leading-[2] text-slate-900 whitespace-pre-wrap">
      {parts}
    </div>
  );
}
