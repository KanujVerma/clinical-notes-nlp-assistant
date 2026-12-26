import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import OperationalIssuesDrawer from "./OperationalIssuesDrawer";

vi.mock("../api/client", () => ({
  api: {
    getCapabilities: vi.fn(async () => ({ mode: "local" })),
    getIssues: vi.fn(async () => []),
    requestAiCandidates: vi.fn(async () => ({
      job_id: "synthetic-job-001",
      status: "queued",
      adapter: "text",
      source_revision_id: "revision-001",
    })),
    getJob: vi.fn(async () => ({
      id: "synthetic-job-001",
      kind: "ai_inference",
      status: "succeeded",
      progress: 1,
      result: { inference_run_id: "synthetic-inference-001" },
    })),
    getAiCandidates: vi.fn(async () => [{
      id: "synthetic-inference-001",
      source_revision_id: "revision-001",
      is_current: true,
      status: "completed",
      model_name: "qwen3-vl:4b",
      task_type: "semantic_candidates",
      candidates: { medications: [{ name: "Synthetic Drug" }] },
      discrepancies: [{
        type: "dose_discrepancy",
        medication: "Synthetic Drug",
        detail: "Model disagreed with rules on dose",
      }],
    }]),
  },
}));

describe("OperationalIssuesDrawer durable AI jobs", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.mocked(api.getCapabilities).mockResolvedValue({ mode: "local" });
  });

  it("queues a source-bound job and polls its completed immutable result", async () => {
    render(
      <OperationalIssuesDrawer
        noteId={7}
        revisionId="revision-001"
        extractionId="extraction-001"
        isOpen={true}
        onToggle={() => {}}
      />,
    );

    const button = await screen.findByRole("button", { name: /Request Proposals/i });
    fireEvent.click(button);

    await waitFor(() => {
      expect(api.requestAiCandidates).toHaveBeenCalledTimes(1);
    });
    const call = vi.mocked(api.requestAiCandidates).mock.calls[0];
    expect(call[0]).toBe(7);
    expect(call[1]).toMatchObject({
      adapter: "text",
      source_revision_id: "revision-001",
      extraction_id: "extraction-001",
      page_number: 1,
    });
    expect(call[1].idempotency_key).toBeTruthy();

    expect(await screen.findByText(/Model disagreed with rules on dose/i)).toBeInTheDocument();
    expect(api.getJob).toHaveBeenCalledWith("synthetic-job-001");
    expect(api.getAiCandidates).toHaveBeenCalledWith(7);
    expect(await screen.findByText(/Unverified AI candidate output/i)).toBeInTheDocument();
  });

  it("shows and focuses a resolved current-bound issue without increasing open count", async () => {
    vi.mocked(api.getIssues).mockResolvedValueOnce([{
      id: "11111111-1111-1111-1111-111111111111",
      note_id: 7,
      source_revision_id: "revision-001",
      extraction_id: "extraction-001",
      issue_code: "SYNTHETIC_CANARY",
      status: "resolved",
      severity: "warning",
      safe_explanation: "Synthetic source discrepancy resolved after review.",
    }] );

    render(
      <OperationalIssuesDrawer
        noteId={7}
        revisionId="revision-001"
        extractionId="extraction-001"
        focusedIssueId="11111111-1111-1111-1111-111111111111"
        isOpen={true}
        onToggle={() => {}}
      />,
    );
    const selected = await screen.findByLabelText("Selected issue SYNTHETIC_CANARY");
    expect(selected).toBeVisible();
    expect(selected).toHaveFocus();
    expect(screen.getByText("Disposition: resolved")).toBeInTheDocument();
    expect(screen.queryByText("No open issues detected for this revision.")).not.toBeInTheDocument();
    expect(screen.queryByText("1 open")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Dismiss" })).not.toBeInTheDocument();
  });

  it("blocks local inference controls in hosted mode", async () => {
    vi.mocked(api.getCapabilities).mockResolvedValueOnce({ mode: "hosted_demo" });
    render(
      <OperationalIssuesDrawer
        noteId={7}
        revisionId="revision-001"
        extractionId="extraction-001"
        isOpen={true}
        onToggle={() => {}}
      />,
    );
    expect(await screen.findByText(/Live AI disabled in hosted sandbox/i)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Request Proposals/i })).not.toBeInTheDocument();
  });

  it("ignores stale loadIssues responses from a previous revision binding", async () => {
    type IssuesResp = Awaited<ReturnType<typeof api.getIssues>>;
    let resolveFirst!: (v: IssuesResp) => void;
    let resolveSecond!: (v: IssuesResp) => void;
    vi.mocked(api.getIssues)
      .mockImplementationOnce(() => new Promise((r) => { resolveFirst = r; }))
      .mockImplementationOnce(() => new Promise((r) => { resolveSecond = r; }));
    const onIssuesUpdated = vi.fn();

    const { rerender } = render(
      <OperationalIssuesDrawer
        noteId={7}
        revisionId="rev-1"
        extractionId="ext-1"
        isOpen={true}
        onToggle={() => {}}
        onIssuesUpdated={onIssuesUpdated}
      />,
    );

    rerender(
      <OperationalIssuesDrawer
        noteId={7}
        revisionId="rev-2"
        extractionId="ext-2"
        isOpen={true}
        onToggle={() => {}}
        onIssuesUpdated={onIssuesUpdated}
      />,
    );

    resolveSecond([{
      id: "new-issue",
      note_id: 7,
      source_revision_id: "rev-2",
      extraction_id: "ext-2",
      issue_code: "FRESH_CODE",
      status: "open",
      severity: "warning",
      safe_explanation: "Fresh issue.",
    }]);
    expect(await screen.findByText("FRESH_CODE")).toBeInTheDocument();
    expect(onIssuesUpdated).toHaveBeenCalledWith(0);

    resolveFirst([{
      id: "stale-issue",
      note_id: 7,
      source_revision_id: "rev-1",
      extraction_id: "ext-1",
      issue_code: "STALE_BLOCKER",
      status: "open",
      severity: "critical_blocker",
      safe_explanation: "Stale blocker.",
    }]);
    await Promise.resolve();
    expect(screen.queryByText("STALE_BLOCKER")).not.toBeInTheDocument();
    expect(screen.getByText("FRESH_CODE")).toBeInTheDocument();
    expect(onIssuesUpdated).toHaveBeenLastCalledWith(0);
  });
});
