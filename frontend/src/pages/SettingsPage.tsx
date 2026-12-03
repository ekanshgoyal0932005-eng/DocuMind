
import { ShieldCheck, Sparkles } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { useTheme } from "@/components/layout/ThemeProvider";
import { isClerkConfigured, useClerkSafeAuth } from "@/lib/auth";

export function SettingsPage() {
  const { theme, setTheme } = useTheme();
  const { userName, userEmail } = useClerkSafeAuth();

  const themes = ["light", "dark", "system"] as const;

  return (
    <div className="mx-auto max-w-4xl space-y-6 p-4 md:p-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">
          Settings
        </h1>
        <p className="mt-1 text-sm text-muted-foreground">
          Configure appearance, review workspace security, and inspect
          active AI integrations.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>
            Choose light, dark, or system-matched theme.
          </CardDescription>
        </CardHeader>

        <CardContent>
          <div
            className="flex flex-wrap gap-2"
            role="group"
            aria-label="Choose application theme"
          >
            {themes.map((t) => (
              <Button
                key={t}
                type="button"
                variant={theme === t ? "default" : "outline"}
                size="sm"
                onClick={() => setTheme(t)}
                className="capitalize"
                aria-pressed={theme === t}
              >
                {t}
              </Button>
            ))}
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-primary" />
            Authentication & Data Isolation
          </CardTitle>

          <CardDescription>
            DocuMind scopes document access and database/vector queries
            using authenticated user and workspace identifiers.
          </CardDescription>
        </CardHeader>

        <CardContent className="space-y-3 text-sm">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-border px-3.5 py-2.5">
            <div className="min-w-0">
              <p className="truncate font-medium">
                {userName?.trim() || "User"}
              </p>

              <p className="truncate text-xs text-muted-foreground">
                {userEmail?.trim() || "Email unavailable"}
              </p>
            </div>

            <Badge
              variant={isClerkConfigured ? "success" : "warning"}
            >
              {isClerkConfigured
                ? "Clerk Authentication Configured"
                : "Local Preview Mode"}
            </Badge>
          </div>

          <p className="text-xs text-muted-foreground">
            Authentication configuration does not by itself guarantee
            deployment security. Production access also depends on
            backend authentication and authorization settings.
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="h-4 w-4 text-primary" />
            AI Engine Architecture
          </CardTitle>

          <CardDescription>
            Powered by LiteLLM with Gemini as the primary provider,
            extensible to OpenAI and Claude.
          </CardDescription>
        </CardHeader>

        <CardContent className="grid gap-3 text-xs sm:grid-cols-3">
          <div className="rounded-lg border border-border p-3">
            <p className="font-medium">Primary LLM</p>
            <p className="mt-1 text-muted-foreground">
              Google Gemini (via LiteLLM)
            </p>
          </div>

          <div className="rounded-lg border border-border p-3">
            <p className="font-medium">Vector Store</p>
            <p className="mt-1 text-muted-foreground">
              Qdrant (Cosine + Payload Filter)
            </p>
          </div>

          <div className="rounded-lg border border-border p-3">
            <p className="font-medium">Parsers & OCR</p>
            <p className="mt-1 text-muted-foreground">
              PyMuPDF, python-docx, RapidOCR
            </p>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
