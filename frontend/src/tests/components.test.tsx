import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { StatusBadge } from "@/components/documents/StatusBadge";
import { ThemeProvider } from "@/components/layout/ThemeProvider";
import { api } from "@/lib/api";
import { formatBytes } from "@/lib/utils";
import { ActivityPage } from "@/pages/ActivityPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { RadarPage } from "@/pages/RadarPage";
import { useUIStore } from "@/stores/uiStore";

describe("DocuMind UI & Components", () => {
  it("formats byte sizes cleanly", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1024)).toBe("1 KB");
    expect(formatBytes(1024 * 1024 * 2.5)).toBe("2.5 MB");
  });

  it("renders status badges accurately", () => {
    render(<StatusBadge status="ready" />);
    expect(screen.getByText("Ready")).toBeInTheDocument();

    render(<StatusBadge status="ocr" />);
    expect(screen.getByText("Running OCR")).toBeInTheDocument();

    render(<StatusBadge status="failed" />);
    expect(screen.getByText("Failed")).toBeInTheDocument();
  });

  it("renders DashboardPage with real metrics, charts, and Radar summary", async () => {
    useUIStore.setState({ activeWorkspaceId: "ws-test" });
    vi.spyOn(api, "getDashboardStats").mockResolvedValue({
      total_documents: 3,
      ready_documents: 3,
      processing_documents: 0,
      failed_documents: 0,
      total_pages: 42,
      total_storage_bytes: 204800,
      total_chat_messages: 8,
      total_summaries: 3,
      recent_documents: [],
      recently_accessed_documents: [],
      recent_activity: [],
      file_type_breakdown: { pdf: 2, docx: 1 },
      status_breakdown: { ready: 3, processing: 0, failed: 0 },
      daily_activity: [
        { date: "2026-12-01", label: "Tue", uploads: 1, ai_interactions: 2 },
        { date: "2026-12-02", label: "Wed", uploads: 2, ai_interactions: 6 },
      ],
      radar_summary: {
        scan_id: "scan-1",
        overall_score: 84,
        signal_count: 2,
        high_impact_count: 1,
        connection_count: 3,
        scanned_documents: 3,
        headline: "2 cross-document signals detected",
        created_at: new Date().toISOString(),
      },
      ai_insights: ["Q3 Report: Revenue grew 24% YoY."],
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <ThemeProvider defaultTheme="dark">
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <DashboardPage />
          </MemoryRouter>
        </QueryClientProvider>
      </ThemeProvider>
    );

    expect(screen.getByText(/Welcome back/i)).toBeInTheDocument();
    expect((await screen.findAllByText("84/100")).length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText("42 pages indexed • 3 summarized")).toBeInTheDocument();
    expect(screen.getByText("Q3 Report: Revenue grew 24% YoY.")).toBeInTheDocument();
  });

  it("renders RadarPage with 5-axis chart and Impact Signals", async () => {
    useUIStore.setState({ activeWorkspaceId: "ws-test" });
    vi.spyOn(api, "getLatestRadar").mockResolvedValue({
      id: "scan-1",
      workspace_id: "ws-test",
      focus: "Risk review",
      overall_score: 82,
      headline: "High overlap detected across Q3 filings",
      executive_brief: "Two primary documents share revenue metrics and SLA obligations.",
      ai_enriched: true,
      scanned_documents: 2,
      axes: [
        { axis: "Coverage", score: 90, detail: "2/2 summarized" },
        { axis: "Connectivity", score: 80, detail: "1 link" },
        { axis: "Actionability", score: 75, detail: "3 action items" },
        { axis: "Consistency", score: 85, detail: "Aligned" },
        { axis: "Verification", score: 80, detail: "Avg 4.0 chunks/doc" },
      ],
      signals: [
        {
          id: "sig-1",
          severity: "high",
          category: "risk",
          title: "Renewal deadline conflict",
          description: "Notice periods differ between Master Agreement and Addendum.",
          recommendation: "Align notice window to 30 days.",
          impact_score: 91,
          affected_documents: [
            { document_id: "doc-1", title: "Master Agreement", page_number: 2 },
          ],
        },
      ],
      clusters: [{ topic: "SLA", document_count: 2, document_ids: ["doc-1", "doc-2"], centrality: 1.0 }],
      connections: [],
      document_impacts: [],
      created_at: new Date().toISOString(),
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <ThemeProvider defaultTheme="dark">
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <RadarPage />
          </MemoryRouter>
        </QueryClientProvider>
      </ThemeProvider>
    );

    expect(await screen.findByText("Renewal deadline conflict")).toBeInTheDocument();
    expect(screen.getByText("82/100")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: /Knowledge Impact Radar/i })).toBeInTheDocument();
  });

  it("renders ActivityPage timeline events", async () => {
    useUIStore.setState({ activeWorkspaceId: "ws-test" });
    vi.spyOn(api, "listWorkspaceActivity").mockResolvedValue([
      {
        id: "act-1",
        workspace_id: "ws-test",
        category: "radar",
        action: "radar_scan",
        title: "Knowledge Impact Radar scan completed",
        description: "Score 82/100 across 2 documents",
        document_id: null,
        document_title: null,
        created_at: new Date().toISOString(),
      },
    ]);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <ThemeProvider defaultTheme="dark">
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <ActivityPage />
          </MemoryRouter>
        </QueryClientProvider>
      </ThemeProvider>
    );

    expect(await screen.findByText("Knowledge Impact Radar scan completed")).toBeInTheDocument();
  });
});
