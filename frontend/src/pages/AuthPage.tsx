import { SignIn, SignUp } from "@clerk/clerk-react";
import { Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { isClerkConfigured } from "@/lib/auth";

export function AuthPage({ mode }: { mode: "sign-in" | "sign-up" }) {
  return (
    <div className="flex min-h-screen flex-col items-center justify-center bg-muted/20 px-4 py-12">
      <div className="mb-6 flex items-center gap-2.5">
        <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary text-primary-foreground shadow-subtle">
          <Sparkles className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-lg font-semibold tracking-tight">DocuMind</h1>
          <p className="text-xs text-muted-foreground">AI-Powered Document Intelligence</p>
        </div>
      </div>

      {isClerkConfigured ? (
        mode === "sign-in" ? (
          <SignIn routing="path" path="/sign-in" signUpUrl="/sign-up" />
        ) : (
          <SignUp routing="path" path="/sign-up" signInUrl="/sign-in" />
        )
      ) : (
        <Card className="w-full max-w-md">
          <CardHeader>
            <CardTitle>Configure Clerk Authentication</CardTitle>
            <CardDescription>
              Set <code className="font-mono text-xs">VITE_CLERK_PUBLISHABLE_KEY</code> in{" "}
              <code className="font-mono text-xs">frontend/.env.local</code> to enable Clerk + Google OAuth.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs text-muted-foreground">
            <p>
              In local development with <code className="font-mono">ALLOW_DEV_AUTH_FALLBACK=true</code>, you can{" "}
              <Link to="/" className="font-medium text-primary underline">
                continue to the workspace preview
              </Link>
              .
            </p>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
