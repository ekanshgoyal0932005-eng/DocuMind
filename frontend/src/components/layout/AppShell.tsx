import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation } from "react-router-dom";
import { UserButton } from "@clerk/react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  Check,
  ChevronDown,
  FileText,
  GitCompare,
  LayoutDashboard,
  Menu,
  MessageSquareText,
  PanelLeftClose,
  PanelLeftOpen,
  Plus,
  Radar,
  Search,
  Settings,
  Sparkles,
  Upload,
  X,
} from "lucide-react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import {
  Tooltip,
  TooltipContent,
  TooltipProvider,
  TooltipTrigger,
} from "@/components/ui/tooltip";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import { UploadDialog } from "@/components/documents/UploadDialog";
import { api } from "@/lib/api";
import { isClerkConfigured, useClerkSafeAuth } from "@/lib/auth";
import { cn } from "@/lib/utils";
import { useUIStore } from "@/stores/uiStore";

const NAV_ITEMS = [
  { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
  { to: "/documents", label: "Documents", icon: FileText },
  { to: "/chat", label: "AI Workspace", icon: MessageSquareText },
  { to: "/search", label: "Intelligent Search", icon: Search },
  { to: "/compare", label: "Compare Documents", icon: GitCompare },
  { to: "/radar", label: "Knowledge Impact Radar", icon: Radar },
  { to: "/activity", label: "Activity", icon: Activity },
  { to: "/settings", label: "Settings", icon: Settings },
];

const ROUTE_TITLES: Record<string, string> = {
  "": "Overview",
  documents: "Documents",
  chat: "AI Workspace",
  search: "Intelligent Search",
  compare: "Compare Documents",
  radar: "Knowledge Impact Radar",
  activity: "Activity",
  settings: "Settings",
};

function SidebarContent({
  mobile = false,
  sidebarCollapsed,
  setSidebarCollapsed,
  setMobileNavOpen,
  workspaces,
  activeWorkspace,
  wsDropdownOpen,
  setWsDropdownOpen,
  onSelectWorkspace,
  onCreateWorkspace,
  setUploadDialogOpen,
  userName,
  userEmail,
}: {
  mobile?: boolean;
  sidebarCollapsed: boolean;
  setSidebarCollapsed: (value: boolean) => void;
  setMobileNavOpen: (value: boolean) => void;
  workspaces: Awaited<ReturnType<typeof api.listWorkspaces>>;
  activeWorkspace:
    | Awaited<ReturnType<typeof api.listWorkspaces>>[number]
    | undefined;
  wsDropdownOpen: boolean;
  setWsDropdownOpen: (value: boolean) => void;
  onSelectWorkspace: (id: string) => void;
  onCreateWorkspace: () => void;
  setUploadDialogOpen: (value: boolean) => void;
  userName: string;
  userEmail: string;
}) {
  const collapsed = sidebarCollapsed && !mobile;

  return (
    <TooltipProvider delayDuration={180}>
      <div className="flex h-full flex-col justify-between bg-surface px-3 py-3.5">
        <div className="space-y-4">
          {/* Brand Header */}
          <div className="flex items-center justify-between px-1">
            <div className="flex items-center gap-2.5 overflow-hidden">
              <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-primary/40 bg-primary/15 text-primary">
                <Sparkles className="h-4 w-4" />
              </div>
              {!collapsed && (
                <div className="min-w-0">
                  <span className="block truncate text-sm font-semibold tracking-tight text-foreground">
                    DocuMind
                  </span>
                  <span className="block truncate text-[10px] font-medium text-muted-foreground">
                    Intelligence OS
                  </span>
                </div>
              )}
            </div>

            {!mobile && (
              <Tooltip>
                <TooltipTrigger asChild>
                  <Button
                    variant="ghost"
                    size="icon"
                    className="h-7 w-7 text-muted-foreground hover:text-foreground"
                    onClick={() => setSidebarCollapsed(!sidebarCollapsed)}
                    aria-label="Toggle sidebar"
                  >
                    {sidebarCollapsed ? (
                      <PanelLeftOpen className="h-3.5 w-3.5" />
                    ) : (
                      <PanelLeftClose className="h-3.5 w-3.5" />
                    )}
                  </Button>
                </TooltipTrigger>
                <TooltipContent side="right">
                  {sidebarCollapsed ? "Expand sidebar" : "Collapse sidebar"}
                </TooltipContent>
              </Tooltip>
            )}

            {mobile && (
              <Button
                variant="ghost"
                size="icon"
                className="h-7 w-7"
                onClick={() => setMobileNavOpen(false)}
                aria-label="Close menu"
              >
                <X className="h-4 w-4" />
              </Button>
            )}
          </div>

          {/* Workspace Switcher */}
          {!collapsed && (
            <div className="relative">
              <button
                type="button"
                onClick={() => setWsDropdownOpen(!wsDropdownOpen)}
                aria-expanded={wsDropdownOpen}
                className="flex w-full items-center justify-between rounded-lg border border-border bg-card/80 px-2.5 py-2 text-left text-xs transition-colors hover:border-primary/40 hover:bg-card"
              >
                <div className="min-w-0">
                  <p className="truncate font-medium text-foreground">
                    {activeWorkspace?.name || "Select workspace"}
                  </p>
                  <p className="tabular-nums text-[10px] text-muted-foreground">
                    {activeWorkspace?.document_count ?? 0} documents
                  </p>
                </div>
                <ChevronDown className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
              </button>

              {wsDropdownOpen && (
                <div className="absolute left-0 right-0 top-full z-40 mt-1.5 rounded-lg border border-border bg-popover p-1 shadow-elevated">
                  {workspaces.map((ws) => (
                    <button
                      key={ws.id}
                      type="button"
                      onClick={() => onSelectWorkspace(ws.id)}
                      className="flex w-full items-center justify-between rounded-md px-2 py-1.5 text-left text-xs transition-colors hover:bg-accent"
                    >
                      <span className="truncate font-medium">{ws.name}</span>
                      {ws.id === activeWorkspace?.id && (
                        <Check className="h-3.5 w-3.5 text-primary" />
                      )}
                    </button>
                  ))}

                  <div className="my-1 h-px bg-border" />

                  <button
                    type="button"
                    onClick={onCreateWorkspace}
                    className="flex w-full items-center gap-1.5 rounded-md px-2 py-1.5 text-xs font-medium text-primary transition-colors hover:bg-accent"
                  >
                    <Plus className="h-3.5 w-3.5" />
                    New Workspace
                  </button>
                </div>
              )}
            </div>
          )}

          {/* Primary Upload CTA */}
          {collapsed ? (
            <Tooltip>
              <TooltipTrigger asChild>
                <Button
                  onClick={() => setUploadDialogOpen(true)}
                  className="w-full justify-center px-0"
                  size="sm"
                  aria-label="Upload Document"
                >
                  <Upload className="h-3.5 w-3.5" />
                </Button>
              </TooltipTrigger>
              <TooltipContent side="right">Upload Document</TooltipContent>
            </Tooltip>
          ) : (
            <Button
              onClick={() => setUploadDialogOpen(true)}
              className="w-full justify-center gap-2 font-medium"
              size="sm"
            >
              <Upload className="h-3.5 w-3.5" />
              <span>Upload Document</span>
            </Button>
          )}

          {/* Navigation */}
          <nav className="space-y-0.5" aria-label="Primary navigation">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;

              const link = (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  onClick={() => mobile && setMobileNavOpen(false)}
                  className={({ isActive }) =>
                    cn(
                      "group relative flex items-center gap-2.5 rounded-lg px-2.5 py-2 text-[13px] font-medium transition-colors",
                      isActive
                        ? "text-foreground"
                        : "text-muted-foreground hover:bg-accent/60 hover:text-foreground",
                      collapsed && "justify-center px-2"
                    )
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && (
                        <motion.span
                          layoutId={mobile ? "mobile-nav-pill" : "sidebar-nav-pill"}
                          transition={{ type: "spring", stiffness: 420, damping: 34 }}
                          className="absolute inset-0 rounded-lg border border-primary/25 bg-card"
                        />
                      )}
                      <motion.span
                        whileHover={{ scale: 1.08 }}
                        transition={{ duration: 0.14 }}
                        className={cn(
                          "relative z-10 flex items-center justify-center",
                          isActive && "text-primary"
                        )}
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                      </motion.span>
                      {!collapsed && (
                        <span className="relative z-10 truncate">{item.label}</span>
                      )}
                    </>
                  )}
                </NavLink>
              );

              if (!collapsed) return link;

              return (
                <Tooltip key={item.to}>
                  <TooltipTrigger asChild>{link}</TooltipTrigger>
                  <TooltipContent side="right">{item.label}</TooltipContent>
                </Tooltip>
              );
            })}
          </nav>
        </div>

        {/* Bottom Profile & Theme Bar */}
        <div className="space-y-2 border-t border-border/80 pt-3">
          <div
            className={cn(
              "flex items-center justify-between gap-2 rounded-lg px-1.5 py-1",
              collapsed && "flex-col"
            )}
          >
            <div className="flex min-w-0 items-center gap-2">
              {isClerkConfigured ? (
                <UserButton />
              ) : (
                <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full border border-primary/30 bg-primary/15 text-xs font-semibold text-primary">
                  {userName.slice(0, 1).toUpperCase()}
                </div>
              )}

              {!collapsed && (
                <div className="min-w-0">
                  <p className="truncate text-xs font-medium text-foreground">
                    {userName}
                  </p>
                  <p className="truncate text-[10px] text-muted-foreground">
                    {userEmail}
                  </p>
                </div>
              )}
            </div>
            <ThemeToggle />
          </div>
        </div>
      </div>
    </TooltipProvider>
  );
}

export function AppShell() {
  const location = useLocation();
  const queryClient = useQueryClient();
  const { getToken, userName, userEmail } = useClerkSafeAuth();

  const {
    activeWorkspaceId,
    setActiveWorkspaceId,
    sidebarCollapsed,
    setSidebarCollapsed,
    mobileNavOpen,
    setMobileNavOpen,
    setUploadDialogOpen,
  } = useUIStore();

  const [wsDropdownOpen, setWsDropdownOpen] = useState(false);
  const [newWsOpen, setNewWsOpen] = useState(false);
  const [newWsName, setNewWsName] = useState("");

  const {
    data: workspaces = [],
    isLoading: workspacesLoading,
    isError: workspacesError,
    error: workspacesErrorDetail,
    refetch: refetchWorkspaces,
  } = useQuery({
    queryKey: ["workspaces"],
    queryFn: () => api.listWorkspaces(getToken),
  });

  useEffect(() => {
    if (workspaces.length > 0) {
      const exists = workspaces.some(
        (workspace) => workspace.id === activeWorkspaceId
      );

      if (!activeWorkspaceId || !exists) {
        setActiveWorkspaceId(workspaces[0].id);
      }
    }
  }, [workspaces, activeWorkspaceId, setActiveWorkspaceId]);

  useEffect(() => {
    setWsDropdownOpen(false);
  }, [activeWorkspaceId, location.pathname]);

  const createWorkspaceMutation = useMutation({
    mutationFn: (name: string) => api.createWorkspace({ name }, getToken),
    onSuccess: async (workspace) => {
      await queryClient.invalidateQueries({ queryKey: ["workspaces"] });
      setActiveWorkspaceId(workspace.id);
      setNewWsName("");
      setNewWsOpen(false);
      toast.success(`Workspace "${workspace.name}" created.`);
    },
    onError: (error: Error) => {
      toast.error(error.message || "Unable to create workspace.");
    },
  });

  const activeWorkspace =
    workspaces.find((workspace) => workspace.id === activeWorkspaceId) ||
    workspaces[0];

  const handleCreateWorkspace = () => {
    setWsDropdownOpen(false);
    setNewWsOpen(true);
  };

  const handleSelectWorkspace = (id: string) => {
    setActiveWorkspaceId(id);
    setWsDropdownOpen(false);
    setMobileNavOpen(false);
  };

  const handleCreateSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const name = newWsName.trim();
    if (!name) {
      toast.error("Please enter a workspace name.");
      return;
    }
    if (name.length > 100) {
      toast.error("Workspace name must be 100 characters or fewer.");
      return;
    }
    if (!createWorkspaceMutation.isPending) {
      createWorkspaceMutation.mutate(name);
    }
  };

  const sidebarProps = {
    sidebarCollapsed,
    setSidebarCollapsed,
    setMobileNavOpen,
    workspaces,
    activeWorkspace,
    wsDropdownOpen,
    setWsDropdownOpen,
    onSelectWorkspace: handleSelectWorkspace,
    onCreateWorkspace: handleCreateWorkspace,
    setUploadDialogOpen,
    userName,
    userEmail,
  };

  const routeKey = location.pathname.split("/")[1] || "";
  const pageTitle = ROUTE_TITLES[routeKey] || "Overview";

  return (
    <div className="flex h-screen w-full overflow-hidden bg-background">
      {/* Desktop Sidebar */}
      <aside
        className={cn(
          "hidden shrink-0 border-r border-border transition-all duration-200 md:block",
          sidebarCollapsed ? "w-[68px]" : "w-[252px]"
        )}
      >
        <SidebarContent {...sidebarProps} />
      </aside>

      {/* Mobile Drawer */}
      <AnimatePresence>
        {mobileNavOpen && (
          <div className="fixed inset-0 z-50 md:hidden">
            <motion.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              onClick={() => setMobileNavOpen(false)}
              className="fixed inset-0 bg-black/60"
            />

            <motion.aside
              initial={{ x: -264 }}
              animate={{ x: 0 }}
              exit={{ x: -264 }}
              transition={{ type: "spring", stiffness: 360, damping: 34 }}
              className="fixed bottom-0 left-0 top-0 z-50 w-64 border-r border-border bg-surface"
            >
              <SidebarContent {...sidebarProps} mobile />
            </motion.aside>
          </div>
        )}
      </AnimatePresence>

      {/* Content Area */}
      <div className="flex min-w-0 flex-1 flex-col overflow-hidden">
        <header className="flex h-13 shrink-0 items-center justify-between border-b border-border/80 bg-surface/75 px-4 py-2.5 backdrop-blur-md md:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <Button
              variant="ghost"
              size="icon"
              className="h-8 w-8 md:hidden"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open menu"
            >
              <Menu className="h-4 w-4" />
            </Button>

            <div className="flex min-w-0 items-center gap-2 text-xs text-muted-foreground">
              <span className="relative flex h-2 w-2 shrink-0">
                <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-cyanaccent opacity-55" />
                <span className="relative inline-flex h-2 w-2 rounded-full bg-cyanaccent" />
              </span>
              <span className="max-w-[160px] truncate font-medium text-foreground">
                {activeWorkspace?.name || "Workspace"}
              </span>
              <span className="text-border">/</span>
              <motion.span
                key={pageTitle}
                initial={{ opacity: 0, x: -4 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.2, ease: "easeOut" }}
                className="truncate font-medium text-muted-foreground"
              >
                {pageTitle}
              </motion.span>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-2">
            {!isClerkConfigured && (
              <span className="hidden rounded-md border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-400 sm:inline-flex">
                Local Preview Mode
              </span>
            )}

            <Button
              variant="outline"
              size="sm"
              className="h-8 gap-1.5 text-xs"
              onClick={() => setUploadDialogOpen(true)}
            >
              <Plus className="h-3.5 w-3.5" />
              <span className="hidden sm:inline">Upload</span>
            </Button>
          </div>
        </header>

        <main className="flex-1 overflow-y-auto">
          {workspacesError ? (
            <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center">
              <p className="text-sm font-medium">Unable to load workspaces</p>
              <p className="max-w-md text-xs text-muted-foreground">
                {workspacesErrorDetail instanceof Error
                  ? workspacesErrorDetail.message
                  : "Please check your connection and try again."}
              </p>
              <Button
                size="sm"
                variant="outline"
                onClick={() => refetchWorkspaces()}
              >
                Retry
              </Button>
            </div>
          ) : workspacesLoading ? (
            <div className="flex h-full items-center justify-center text-sm text-muted-foreground">
              Loading workspace...
            </div>
          ) : (
            <motion.div
              key={location.pathname}
              initial={{ opacity: 0, y: 10, scale: 0.994 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
              className="h-full"
            >
              <Outlet />
            </motion.div>
          )}
        </main>
      </div>

      <UploadDialog />

      <Dialog
        open={newWsOpen}
        onOpenChange={(open) => {
          if (!createWorkspaceMutation.isPending) {
            setNewWsOpen(open);
            if (!open) setNewWsName("");
          }
        }}
      >
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>Create Workspace</DialogTitle>
            <DialogDescription>
              Keep documents, chats, and vector indexes isolated per project or
              team.
            </DialogDescription>
          </DialogHeader>

          <form onSubmit={handleCreateSubmit} className="space-y-4">
            <Input
              placeholder="e.g. Q4 Legal Review"
              value={newWsName}
              onChange={(event) => setNewWsName(event.target.value)}
              maxLength={100}
              autoFocus
            />

            <div className="flex justify-end gap-2">
              <Button
                type="button"
                variant="outline"
                onClick={() => setNewWsOpen(false)}
                disabled={createWorkspaceMutation.isPending}
              >
                Cancel
              </Button>

              <Button
                type="submit"
                disabled={
                  createWorkspaceMutation.isPending || !newWsName.trim()
                }
              >
                {createWorkspaceMutation.isPending ? "Creating..." : "Create"}
              </Button>
            </div>
          </form>
        </DialogContent>
      </Dialog>
    </div>
  );
}
