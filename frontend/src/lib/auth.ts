
import { useAuth, useUser } from "@clerk/clerk-react";

const rawKey = import.meta.env.VITE_CLERK_PUBLISHABLE_KEY || "";

export const isClerkConfigured = Boolean(
  rawKey &&
    (rawKey.startsWith("pk_test_") || rawKey.startsWith("pk_live_")) &&
    !rawKey.includes("replace_with") &&
    !rawKey.includes("replace_me")
);

// Stable function: does not get recreated on every render
const getLocalToken = async () => null;

export function useClerkSafeAuth() {
  if (!isClerkConfigured) {
    return {
      isLoaded: true,
      isSignedIn: true,
      getToken: getLocalToken,
      userName: "Local Preview",
      userEmail: "demo@documind.local",
      avatarUrl: undefined as string | undefined,
    };
  }

  // eslint-disable-next-line react-hooks/rules-of-hooks
  const { isLoaded, isSignedIn, getToken } = useAuth();

  // eslint-disable-next-line react-hooks/rules-of-hooks
  const { user } = useUser();

  return {
    isLoaded,
    isSignedIn: Boolean(isSignedIn),
    getToken,
    userName: user?.fullName || user?.firstName || "Workspace User",
    userEmail: user?.primaryEmailAddress?.emailAddress || "",
    avatarUrl: user?.imageUrl,
  };
}
