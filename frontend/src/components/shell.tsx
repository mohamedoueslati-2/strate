import { ThemeSwitch } from "./theme-switch";
import { providerNames } from "@/lib/workspace";
import { useState, useEffect, type ReactNode } from "react";
import {
  Layers,
  LayoutDashboard,
  Library,
  ListChecks,
  MessagesSquare,
  Settings,
  LogOut,
  Search,
} from "lucide-react";
import {
  navigate,
  pageNames,
  type Source,
  type Account,
  type View,
  type Health,
} from "@/lib/workspace";
import {
  SidebarProvider,
  SidebarInset,
  Sidebar,
  SidebarHeader,
  SidebarContent,
  SidebarFooter,
  SidebarMenu,
  SidebarMenuItem,
  SidebarMenuButton,
  SidebarMenuBadge,
  SidebarGroup,
  SidebarGroupLabel,
  SidebarRail,
  useSidebar,
} from "./ui/sidebar";
import { Avatar, AvatarFallback } from "./ui/avatar";
import {
  DropdownMenu,
  DropdownMenuTrigger,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
} from "./ui/dropdown-menu";
import { Dialog, DialogContent, DialogTitle } from "./ui/dialog";
import { Input } from "./ui/input";
import { Button } from "./ui/button";
import { Header } from "./header";
import { Main } from "./main";

const links = [
  ["accueil", LayoutDashboard],
  ["bibliotheque", Library],
  ["validation", ListChecks],
  ["assistant", MessagesSquare],
  ["parametres", Settings],
] as const;
type Props = {
  account: Account;
  view: View;
  count: number;
  health: Health | null;
  offline: boolean;
  sources: Source[];
  children: ReactNode;
};
function logout() {
  window.dispatchEvent(new Event("strate-logout"));
}
function Initials({ account }: { account: Account }) {
  return (
    <Avatar className="size-8">
      <AvatarFallback>
        {account.name
          .split(/\s+/)
          .slice(0, 2)
          .map((n) => n[0])
          .join("")
          .toUpperCase()}
      </AvatarFallback>
    </Avatar>
  );
}
function AppSidebar({ account, view, count, health, offline }: Props) {
  const { setOpenMobile } = useSidebar();
  function go(to: View) {
    setOpenMobile(false);
    navigate(to);
  }
  return (
    <Sidebar collapsible="icon" variant="inset">
      <SidebarHeader>
        <SidebarMenu>
          <SidebarMenuItem>
            <SidebarMenuButton size="lg" onClick={() => go("accueil")}>
              <div className="flex size-8 shrink-0 items-center justify-center rounded-lg bg-sidebar-primary text-sidebar-primary-foreground">
                <Layers className="size-4" />
              </div>
              <div className="grid text-left text-sm leading-tight">
                <span className="font-semibold">Strate</span>
                <span className="text-xs">Atelier multimodal</span>
              </div>
            </SidebarMenuButton>
          </SidebarMenuItem>
        </SidebarMenu>
      </SidebarHeader>
      <SidebarContent>
        <nav aria-label="Navigation principale">
          {["Espace de travail", "Configuration"].map((title, i) => (
            <SidebarGroup key={title}>
              <SidebarGroupLabel>{title}</SidebarGroupLabel>
              <SidebarMenu>
                {links.slice(i ? 4 : 0, i ? 5 : 4).map(([key, Icon]) => (
                  <SidebarMenuItem key={key}>
                    <SidebarMenuButton
                      tooltip={pageNames[key]}
                      isActive={
                        view === key ||
                        (view === "source" && key === "bibliotheque")
                      }
                      onClick={() => go(key)}
                    >
                      <Icon />
                      <span>{pageNames[key]}</span>
                    </SidebarMenuButton>
                    {key === "validation" && count > 0 && (
                      <SidebarMenuBadge>{count}</SidebarMenuBadge>
                    )}
                  </SidebarMenuItem>
                ))}
              </SidebarMenu>
            </SidebarGroup>
          ))}
        </nav>
      </SidebarContent>
      <SidebarFooter>
        <div className="mx-2 flex items-center gap-2 text-xs text-muted-foreground group-data-[collapsible=icon]:hidden">
          <span
            className={
              offline
                ? "size-2 rounded-full bg-destructive"
                : "size-2 rounded-full bg-emerald-500"
            }
          />
          {offline
            ? "Hors ligne"
            : health
              ? providerNames[health.mode]
              : "Connexion…"}
        </div>
        <div className="flex items-center gap-2 py-2 group-data-[collapsible=icon]:flex-col">
          <Initials account={account} />
          <div className="grid min-w-0 flex-1 text-sm group-data-[collapsible=icon]:hidden">
            <strong className="truncate font-medium">{account.name}</strong>
            <span className="truncate text-xs text-muted-foreground">
              {account.email}
            </span>
          </div>
          <Button
            variant="ghost"
            size="icon"
            aria-label="Se déconnecter"
            title="Se déconnecter"
            onClick={logout}
          >
            <LogOut />
          </Button>
        </div>
      </SidebarFooter>
      <SidebarRail />
    </Sidebar>
  );
}
function SearchDialog({ sources }: { sources: Source[] }) {
  const [open, setOpen] = useState(false),
    [q, setQ] = useState("");
  useEffect(() => {
    function shortcut(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        setOpen((v) => !v);
      }
    }
    window.addEventListener("keydown", shortcut);
    return () => window.removeEventListener("keydown", shortcut);
  }, []);
  const results = sources.filter((s) =>
    s.name.toLowerCase().includes(q.toLowerCase()),
  );
  return (
    <>
      <Button
        aria-label="Rechercher"
        variant="outline"
        className="text-muted-foreground sm:w-56 sm:justify-start"
        onClick={() => setOpen(true)}
      >
        <Search />
        <span className="hidden sm:inline">Rechercher…</span>
        <kbd className="ms-auto hidden rounded border bg-muted px-1 text-xs sm:inline">
          Ctrl K
        </kbd>
      </Button>
      <Dialog open={open} onOpenChange={setOpen}>
        <DialogContent aria-describedby={undefined}>
          <DialogTitle>Rechercher une source</DialogTitle>
          <Input
            placeholder="Nom du fichier"
            aria-label="Nom du fichier"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <div className="max-h-72 min-w-0 overflow-auto">
            {results.map((s) => (
              <Button
                key={s.id}
                variant="ghost"
                className="flex w-full justify-start"
                onClick={() => {
                  navigate("source", s.id);
                  setOpen(false);
                  setQ("");
                }}
              >
                <span className="truncate">{s.name}</span>
              </Button>
            ))}
            {!results.length && (
              <p className="text-sm text-muted-foreground">
                Aucune source trouvée.
              </p>
            )}
          </div>
        </DialogContent>
      </Dialog>
    </>
  );
}
export function WorkspaceShell(props: Props) {
  const { account, view, sources, children } = props;
  return (
    <SidebarProvider
      defaultOpen={!document.cookie.includes("sidebar_state=false")}
    >
      <AppSidebar {...props} />
      <SidebarInset className="@container/content min-w-0">
        <Header>
          <span className="truncate text-sm font-medium">
            {pageNames[view]}
          </span>
          <div className="ms-auto flex items-center gap-1 sm:gap-3">
            <SearchDialog sources={sources} />
            <ThemeSwitch />
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button
                  variant="ghost"
                  size="icon"
                  className="rounded-full"
                  aria-label="Mon compte"
                >
                  <Initials account={account} />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="max-w-72">
                <DropdownMenuLabel className="truncate">
                  {account.email}
                </DropdownMenuLabel>
                <DropdownMenuSeparator />
                <DropdownMenuItem onSelect={() => navigate("parametres")}>
                  <Settings />
                  Paramètres
                </DropdownMenuItem>
                <DropdownMenuItem onSelect={logout}>
                  <LogOut />
                  Se déconnecter
                </DropdownMenuItem>
              </DropdownMenuContent>
            </DropdownMenu>
          </div>
        </Header>
        <Main className="min-w-0">{children}</Main>
      </SidebarInset>
    </SidebarProvider>
  );
}
