import { expect, test } from "@playwright/test";

test.describe("DocuMind Essential Flows", () => {
  test("loads overview, navigates to documents, search, and compare views", async ({ page }) => {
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
        },
      });
    });

    await page.route("**/api/v1/documents**", async (route) => {
      await route.fulfill({ json: { items: [], total: 0 } });
    });

    await page.goto("/");
    await expect(page.getByText(/Welcome back/i)).toBeVisible();
    await expect(page.getByText("12", { exact: true })).toBeVisible();
    await expect(page.getByText("512 KB")).toBeVisible();

    await page.getByRole("link", { name: "Documents", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Documents" })).toBeVisible();

    await page.getByRole("link", { name: "Compare", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Compare Documents" })).toBeVisible();

    await page.getByRole("link", { name: "Search", exact: true }).click();
    await expect(page.getByRole("heading", { name: "Semantic Search" })).toBeVisible();
  });
});
