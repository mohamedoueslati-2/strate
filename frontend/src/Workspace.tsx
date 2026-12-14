import { useCallback, useEffect, useState } from "react";
import { Check, Plus, RefreshCw, X } from "lucide-react";
import { WorkspaceShell } from "@/components/shell";
import type { Account } from "@/lib/workspace";
import { Dashboard, Library } from "@/components/library";
import { ImportDialog } from "@/components/import-dialog";
import { SourceDetail } from "@/components/source-detail";
import { Assistant } from "@/components/assistant";
import { GeminiKey } from "@/components/gemini-key";
import { Settings } from "@/components/settings";
import { Button } from "@/components/ui/button";
import {
  api,
  navigate,
  pageNames,
  type Health,
  type Source,
  type View,
} from "@/lib/workspace";

const subtitles: Record<string, string> = {
  accueil: "Suivez l’analyse de vos documents et de vos vidéos.",
  bibliotheque:
    "Retrouvez vos fichiers, leur contenu extrait et leur état d’analyse.",
  validation:
    "Vérifiez le contenu extrait avant de le rendre disponible à la recherche.",
  assistant: "Interrogez vos contenus validés et remontez à leurs sources.",
  parametres: "Consultez les moteurs actifs et connectez vos assistants IA.",
};
function readRoute() {
  const [view = "accueil", id = "", p = "1"] = window.location.hash
    .slice(1)
    .split("/");
  return {
    view: (Object.hasOwn(pageNames, view) ? view : "accueil") as View,
    id,
    position: Number(p) || 1,
  };
}
export default function Workspace({ account }: { account: Account }) {
  const [route, setRoute] = useState({
      view: "accueil" as View,
      id: "",
      position: 1,
    }),
    [sources, setSources] = useState<Source[]>([]);
  const [health, setHealth] = useState<Health | null>(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true);
  const [importing, setImporting] = useState(false),
    [toast, setToast] = useState("");
  useEffect(() => {
    const update = () => {
      setRoute(readRoute());
      window.scrollTo(0, 0);
    };
    update();
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  const refresh = useCallback(async () => {
    try {
      const [list, h] = await Promise.all([
        api<Source[]>("/api/sources"),
        api<Health>("/api/models"),
      ]);
      setSources(list);
      setHealth(h);
      setError("");
    } catch (e) {
      setError((e as Error).message);
      setHealth(null);
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    refresh();
    const focus = () => refresh();
    window.addEventListener("focus", focus);
    return () => window.removeEventListener("focus", focus);
  }, [refresh]);
  const active = sources.some(
    (s) => s.status === "processing" || s.status === "indexing",
  );
  useEffect(() => {
    if (active || error) {
      const timer = setInterval(refresh, 2500);
      return () => clearInterval(timer);
    }
  }, [active, error, refresh]);
  useEffect(() => {
    if (toast) {
      const timer = setTimeout(() => setToast(""), 5500);
      return () => clearTimeout(timer);
    }
  }, [toast]);
  if (loading)
    return (
      <div className="empty" role="status">
        Ouverture de Strate…
      </div>
    );
  if (health?.cloud && health.keys.gemini !== "personal") {
    return (
      <main className="mx-auto flex min-h-svh max-w-xl flex-col justify-center gap-4 px-4 py-10">
        <h1 className="text-2xl font-bold tracking-tight">
          Configurer votre espace Strate
        </h1>
        <p className="text-sm text-muted-foreground">
          Compte de {account.email}. Google AI Studio est proposé par défaut.
          Vous pourrez choisir un autre modèle d’analyse dans les paramètres.
        </p>
        <GeminiKey health={health} refresh={refresh} />
        <Button
          variant="ghost"
          onClick={() => window.dispatchEvent(new Event("strate-logout"))}
        >
          Se déconnecter
        </Button>
      </main>
    );
  }
  const view = route.view;
  return (
    <WorkspaceShell
      account={account}
      sources={sources}
      view={view}
      count={sources.filter((s) => s.status === "review").length}
      health={health}
      offline={!!error}
    >
      {view !== "source" && (
        <div className="mb-5 flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">
              {view === "accueil" ? "Tableau de bord" : pageNames[view]}
            </h1>
            {view !== "accueil" && (
              <p className="text-sm text-muted-foreground">{subtitles[view]}</p>
            )}
          </div>
          {["accueil", "bibliotheque", "validation"].includes(view) && (
            <Button disabled={!health} onClick={() => setImporting(true)}>
              <Plus size={17} />
              Importer des fichiers
            </Button>
          )}
        </div>
      )}
      {error && (
        <div className="error-box" role="alert">
          {error}
          <Button variant="ghost" size="sm" onClick={refresh}>
            <RefreshCw size={15} />
            Réessayer
          </Button>
        </div>
      )}
      {view === "accueil" && <Dashboard sources={sources} loading={loading} />}
      {(view === "bibliotheque" || view === "validation") && (
        <Library
          key={view}
          sources={sources}
          review={view === "validation"}
          loading={loading}
        />
      )}
      {view === "source" && (
        <SourceDetail
          key={route.id}
          id={route.id}
          position={route.position}
          changed={refresh}
          notify={setToast}
        />
      )}
      {view === "assistant" && (
        <Assistant accountId={account.id} sources={sources} health={health} />
      )}
      {view === "parametres" && <Settings health={health} refresh={refresh} />}
      {importing && (
        <ImportDialog
          open
          onClose={() => setImporting(false)}
          onImported={(message) => {
            setImporting(false);
            setToast(message);
            refresh();
            navigate("bibliotheque");
          }}
        />
      )}
      {toast && (
        <div className="toast" role="status">
          <Check size={17} />
          {toast}
          <button
            className="bare"
            onClick={() => setToast("")}
            aria-label="Fermer la notification"
          >
            <X size={15} />
          </button>
        </div>
      )}
    </WorkspaceShell>
  );
}
