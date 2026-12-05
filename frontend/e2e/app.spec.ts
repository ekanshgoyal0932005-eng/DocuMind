import { expect, test } from "@playwright/test";

test.describe("DocuMind Essential Flows", () => {
  test("loads overview, navigates across documents, radar, activity, compare, and search", async ({
    page,
  }) => {
    await page.route("https://fonts.googleapis.com/**", (route) => route.abort());
    await page.route("https://fonts.gstatic.com/**", (route) => route.abort());

    await page.route("**/api/v1/workspaces", async (route) => {
      await route.fulfill({
        json: [
          {
            id: "ws-demo",
            user_id: "user_local_demo",
            name: "Personal Workspace",
            slug: "personal-demo",
            description: "",
            is_default: true,
            document_count: 1,
            created_at: new Date().toISOString(),
            updated_at: new Date().toISOString(),
          },
        ],
      });
    });

    await page.route("**/api/v1/workspaces/ws-demo/stats", async (route) => {
      await route.fulfill({
        json: {
          total_documents: 1,
          ready_documents: 1,
          processing_documents: 0,
          failed_documents: 0,
          total_pages: 12,
          total_storage_bytes: 524288,
          total_chat_messages: 4,
          total_summaries: 1,
          recent_documents: [],
          recently_accessed_documents: [],
          recent_activity: [],
          file_type_breakdown: { pdf: 1, docx: 0 },
          status_breakdown: { ready: 1, processing: 0, failed: 0 },
          daily_activity: [
            { date: "2026-12-06", label: "Sun", uploads: 1, ai_interactions: 4 },
          ],
          radar_summary: {
            scan_id: "scan-demo",
            overall_score: 86,
            signal_count: 1,
            high_impact_count: 0,
            connection_count: 0,
            scanned_documents: 1,
            headline: "1 strategic signal detected",
            created_at: new Date().toISOString(),
          },
          ai_insights: ["Q3 Brief: Revenue grew 24% YoY."],
        },
      });
    });

    await page.route("**/api/v1/documents**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } });
    });

    await page.route("**/api/v1/radar/latest**", async (route) => {
      await route.fulfill({ json: null });
    });

    await page.route("**/api/v1/workspaces/ws-demo/activity**", async (route) => {
      await route.fulfill({ json: [] });
    });

    await page.route("**/api/v1/intelligence/comparisons**", async (route) => {
      await route.fulfill({ json: [] });
    });

    await page.goto("/");
    await expect(page.getByText(/Welcome back/i)).toBeVisible();
    await expect(page.getByText("86/100").first()).toBeVisible();
    await expect(page.getByText("512 KB")).toBeVisible();

    await page.getByRole("link", { name: "Documents", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Documents" })).toBeVisible();

    await page
      .getByRole("link", { name: "Knowledge Impact Radar", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "Knowledge Impact Radar" })
    ).toBeVisible();

    await page.getByRole("link", { name: "Activity", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Activity" })).toBeVisible();

    await page
      .getByRole("link", { name: "Compare Documents", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "Compare Documents" })
    ).toBeVisible();

    await page
      .getByRole("link", { name: "Intelligent Search", exact: true })
      .click();
    await expect(
      page.getByRole("heading", { name: "Semantic Search" })
    ).toBeVisible();
  });
});
