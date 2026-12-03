import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { StatusBadge } from "@/components/documents/StatusBadge";
import { ThemeProvider } from "@/components/layout/ThemeProvider";
import { formatBytes } from "@/lib/utils";
import { DashboardPage } from "@/pages/DashboardPage";
import { api } from "@/lib/api";
import { useUIStore } from "@/stores/uiStore";

describe("DocuMind UI & Utils", () => {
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

  it("renders DashboardPage with stats and onboarding checklist", async () => {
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
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <ThemeProvider defaultTheme="light">
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <DashboardPage />
          </MemoryRouter>
        </QueryClientProvider>
      </ThemeProvider>
    );

    expect(screen.getByText(/Welcome back/i)).toBeInTheDocument();
    expect(await screen.findByText("42")).toBeInTheDocument();
    expect(screen.getByText("3 ready for AI")).toBeInTheDocument();
  });
});
