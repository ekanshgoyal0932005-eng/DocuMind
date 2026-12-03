import { create } from "zustand";
import type { Citation } from "@/types/api";

const safeGetItem = (key: string): string | null => {
  if (typeof window !== "undefined" && typeof window.localStorage?.getItem === "function") {
    return window.localStorage.getItem(key);
  }
  return null;
};

const safeSetItem = (key: string, value: string): void => {
  if (typeof window !== "undefined" && typeof window.localStorage?.setItem === "function") {
    window.localStorage.setItem(key, value);
  }
};

interface UIState {
  activeWorkspaceId: string | null;
  setActiveWorkspaceId: (id: string | null) => void;
  sidebarCollapsed: boolean;
  setSidebarCollapsed: (collapsed: boolean) => void;
  mobileNavOpen: boolean;
  setMobileNavOpen: (open: boolean) => void;
  uploadDialogOpen: boolean;
  setUploadDialogOpen: (open: boolean) => void;
  onboardingDismissed: boolean;
  setOnboardingDismissed: (dismissed: boolean) => void;
  activeViewerPage: number;
  setActiveViewerPage: (page: number) => void;
  highlightedCitation: Citation | null;
  setHighlightedCitation: (citation: Citation | null) => void;
}

export const useUIStore = create<UIState>((set) => ({
  activeWorkspaceId: safeGetItem("documind-workspace"),
  setActiveWorkspaceId: (id) => {
    if (id) safeSetItem("documind-workspace", id);
    set({ activeWorkspaceId: id });
  },
  sidebarCollapsed: false,
  setSidebarCollapsed: (sidebarCollapsed) => set({ sidebarCollapsed }),
  mobileNavOpen: false,
  setMobileNavOpen: (mobileNavOpen) => set({ mobileNavOpen }),
  uploadDialogOpen: false,
  setUploadDialogOpen: (uploadDialogOpen) => set({ uploadDialogOpen }),
  onboardingDismissed: safeGetItem("documind-onboarding-dismissed") === "true",
  setOnboardingDismissed: (dismissed) => {
    safeSetItem("documind-onboarding-dismissed", String(dismissed));
    set({ onboardingDismissed: dismissed });
  },
  activeViewerPage: 1,
  setActiveViewerPage: (activeViewerPage) => set({ activeViewerPage }),
  highlightedCitation: null,
  setHighlightedCitation: (highlightedCitation) =>
    set({
      highlightedCitation,
      activeViewerPage: highlightedCitation?.page_number ?? 1,
    }),
}));
