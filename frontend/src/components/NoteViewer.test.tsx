import { render } from "@testing-library/react";
import { describe, it, expect, vi } from "vitest";
import NoteViewer from "./NoteViewer";
import { ExtractionResult } from "../types";

describe("NoteViewer overlapping spans", () => {
  it("renders rawText once without rewinding or duplicate-key warnings on overlapping and co-starting spans", () => {
    const rawText = "Patient: Alice Morgan 2024-02-14. Return for chest pain or follow up.";
    const extracted: ExtractionResult = {
      vitals: {},
      medications: [],
      metadata: {
        patient_name: { value: "Alice Morgan 2024-02-14", span: [0, 32], source: "regex", confidence: 1 },
        date_of_service: { value: "2024-02-14", span: [22, 32], source: "regex", confidence: 1 },
        alias: { value: "Patient:", span: [0, 8], source: "regex", confidence: 1 },
      },
      instructions: {
        follow_up: { value: "Return for chest pain or follow up.", span: [34, 69], source: "regex", confidence: 1 },
        return_precautions: { value: "chest pain", span: [45, 55], source: "regex", confidence: 1 },
      },
    };
    const errorSpy = vi.spyOn(console, "error").mockImplementation(() => {});
    try {
      const { container } = render(
        <NoteViewer rawText={rawText} extracted={extracted} activeKey={null} onSpanClick={vi.fn()} />
      );
      const rendered = container.textContent ?? "";
      // Strip section header labels inserted before each category block.
      const bodyOnly = rendered.replace("METADATA", "").replace("INSTRUCTIONS", "");
      expect(bodyOnly).toBe(rawText);
      const dupKeyWarnings = errorSpy.mock.calls.filter((args) =>
        args.some((a) => typeof a === "string" && a.includes("same key"))
      );
      expect(dupKeyWarnings).toHaveLength(0);
    } finally {
      errorSpy.mockRestore();
    }
  });
});
