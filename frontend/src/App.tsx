import { useEffect } from "react";
import {
  ClerkProvider,
  Show,
  useAuth,
} from "@clerk/react";
import {
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import {
  BrowserRouter,
  Navigate,
  Route,
  Routes,
} from "react-router-dom";
import { Toaster } from "sonner";
import { AppShell } from "@/components/layout/AppShell";
import { ThemeProvider } from "@/components/layout/ThemeProvider";
import { isClerkConfigured } from "@/lib/auth";
import { ActivityPage } from "@/pages/ActivityPage";
import { AuthPage } from "@/pages/AuthPage";
import { ChatPage } from "@/pages/ChatPage";
import { ComparePage } from "@/pages/ComparePage";
import { DashboardPage } from "@/pages/DashboardPage";
import { DocumentsPage } from "@/pages/DocumentsPage";
import { DocumentWorkbenchPage } from "@/pages/DocumentWorkbenchPage";
import { RadarPage } from "@/pages/RadarPage";
import { SearchPage } from "@/pages/SearchPage";
import { SettingsPage } from "@/pages/SettingsPage";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 15_000,
      retry: 1,
    },
  },
});

function ClerkQueryCacheSync() {
  const { isLoaded, userId } = useAuth();

  useEffect(() => {
    if (isLoaded) {
      queryClient.clear();
    }
  }, [isLoaded, userId]);

  return null;
}

function ProtectedRoutes() {
  return (
    <Routes>
      <Route path="/sign-in/*" element={<AuthPage mode="sign-in" />} />
      <Route path="/sign-up/*" element={<AuthPage mode="sign-up" />} />

      <Route
        path="/"
        element={
          isClerkConfigured ? (
            <>
              <Show when="signed-in">
                <AppShell />
              </Show>

              <Show when="signed-out">
                <Navigate to="/sign-in" replace />
              </Show>
            </>
          ) : (
            <AppShell />
          )
        }
      >
        <Route index element={<DashboardPage />} />
        <Route path="documents" element={<DocumentsPage />} />
        <Route
          path="documents/:documentId"
          element={<DocumentWorkbenchPage />}
        />
        <Route path="chat" element={<ChatPage />} />
        <Route path="compare" element={<ComparePage />} />
        <Route path="search" element={<SearchPage />} />
        <Route path="radar" element={<RadarPage />} />
        <Route path="activity" element={<ActivityPage />} />
        <Route path="settings" element={<SettingsPage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export function App() {
  const publishableKey =
    import.meta.env.VITE_CLERK_PUBLISHABLE_KEY || "";

  const content = (
    <ThemeProvider defaultTheme="dark">
      <QueryClientProvider client={queryClient}>
        <BrowserRouter>
          <ProtectedRoutes />
          <Toaster richColors position="bottom-right" />
        </BrowserRouter>
      </QueryClientProvider>
    </ThemeProvider>
  );

  if (isClerkConfigured) {
    return (
      <ClerkProvider
        publishableKey={publishableKey}
        afterSignOutUrl="/sign-in"
      >
        <ClerkQueryCacheSync />
        {content}
      </ClerkProvider>
    );
  }

  return content;
}

export default App;
