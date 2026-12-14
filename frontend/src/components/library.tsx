import {
  Card,
  CardHeader,
  CardTitle,
  CardContent,
  CardDescription,
} from "./ui/card";
import { Tabs, TabsList, TabsContent, TabsTrigger } from "./ui/tabs";
import { Badge } from "./ui/badge";
import {
  Table,
  TableHeader,
  TableBody,
  TableRow,
  TableHead,
  TableCell,
} from "./ui/table";
import { lazy, Suspense, useState } from "react";
import {
  ArrowRight,
  BookOpen,
  CheckCheck,
  ChevronRight,
  CircleDashed,
  FileText,
  Files,
  Film,
  FolderOpen,
  Layers3,
  ListChecks,
  Presentation,
  Search,
  SlidersHorizontal,
} from "lucide-react";
import {
  dateLabel,
  fileSize,
  kinds,
  navigate,
  statuses,
  type Kind,
  type Source,
  type Status,
} from "@/lib/workspace";
import { Button } from "./ui/button";

const Chart = lazy(() => import("./chart"));

export function FormatIcon({ kind }: { kind: Kind }) {
  const Icon = {
    pdf: FileText,
    word: BookOpen,
    slides: Presentation,
    video: Film,
  }[kind];
  return (
    <span className={"format-icon format-" + kind}>
      <Icon size={20} strokeWidth={1.65} />
    </span>
  );
}
export function StatusPill({ status }: { status: Status }) {
  return (
    <Badge
      variant={
        status === "error"
          ? "destructive"
          : status === "ready"
            ? "default"
            : status === "review"
              ? "secondary"
              : "outline"
      }
    >
      {statuses[status]}
    </Badge>
  );
}

export function SourceList({
  sources,
  empty,
  loading,
}: {
  sources: Source[];
  empty: string;
  loading?: boolean;
}) {
  if (loading)
    return (
      <div className="empty compact" role="status">
        <CircleDashed className="spin" />
        Chargement des sources…
      </div>
    );
  if (!sources.length)
    return (
      <div className="empty compact">
        <FolderOpen />
        <p>{empty}</p>
      </div>
    );
  return (
    <div className="table-scroll">
      <Table className="sources-table">
        <TableHeader>
          <TableRow>
            <TableHead>Nom de la source</TableHead>
            <TableHead>Format</TableHead>
            <TableHead>Statut</TableHead>
            <TableHead>Importation</TableHead>
            <TableHead>
              <span className="sr-only">Ouvrir</span>
            </TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {sources.map((s) => (
            <TableRow key={s.id} onClick={() => navigate("source", s.id)}>
              <TableCell>
                <a
                  className="source-name"
                  href={"#source/" + s.id}
                  onClick={(e) => e.stopPropagation()}
                >
                  <FormatIcon kind={s.kind} />
                  <span className="name-text">
                    <strong>{s.name}</strong>
                    <small>
                      {fileSize(s.size)}
                      {s.example && " · Exemple"}
                    </small>
                  </span>
                </a>
              </TableCell>
              <TableCell>
                <span className="format-label">{kinds[s.kind]}</span>
              </TableCell>
              <TableCell>
                <StatusPill status={s.status} />
              </TableCell>
              <TableCell className="date-cell">
                {dateLabel(s.created_at)}
              </TableCell>
              <TableCell>
                <ChevronRight size={15} />
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

export function Dashboard({
  sources,
  loading,
}: {
  sources: Source[];
  loading: boolean;
}) {
  const ready = sources.filter((s) => s.status === "ready");
  const stats = [
    {
      label: "Sources",
      value: sources.length,
      icon: Files,
      caption: fileSize(sources.reduce((n, s) => n + s.size, 0)) + " au total",
    },
    {
      label: "À valider",
      value: sources.filter((s) => s.status === "review").length,
      icon: ListChecks,
      caption: "En attente de relecture",
    },
    {
      label: "Indexées",
      value: ready.length,
      icon: CheckCheck,
      caption: "Disponibles dans l’assistant",
    },
    {
      label: "Passages",
      value: ready.reduce((n, s) => n + s.passage_count, 0),
      icon: Layers3,
      caption: "Dans les sources indexées",
    },
  ];
  const now = new Date();
  const months = Array.from({ length: 12 }, (_, i) => {
    const d = new Date(now.getFullYear(), now.getMonth() - 11 + i, 1);
    return {
      name: d.toLocaleDateString("fr-FR", { month: "short" }),
      total: sources.filter((s) => {
        const t = new Date(s.created_at);
        return (
          t.getMonth() === d.getMonth() && t.getFullYear() === d.getFullYear()
        );
      }).length,
    };
  });
  return (
    <Tabs defaultValue="overview" className="gap-5">
      <TabsList>
        <TabsTrigger value="overview">Vue d’ensemble</TabsTrigger>
        <TabsTrigger value="formats">Par format</TabsTrigger>
      </TabsList>
      <div className="grid gap-4 @sm/content:grid-cols-2 @4xl/content:grid-cols-4">
        {stats.map(({ label, value, caption, icon: Icon }) => (
          <Card key={label} className="gap-2">
            <CardHeader className="flex flex-row items-center justify-between">
              <CardTitle className="text-sm font-medium">{label}</CardTitle>
              <Icon className="size-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <div className="text-2xl font-bold">{loading ? "…" : value}</div>
              <p className="text-xs text-muted-foreground">{caption}</p>
            </CardContent>
          </Card>
        ))}
      </div>
      <div className="grid gap-4 @4xl/content:grid-cols-7">
        <Card className="min-w-0 @4xl/content:col-span-4">
          <Suspense
            fallback={
              <div
                className="h-[310px]"
                role="status"
                aria-label="Chargement du graphique"
              />
            }
          >
            <TabsContent value="overview">
              <CardHeader>
                <CardTitle>Importations</CardTitle>
                <CardDescription>
                  Sources ajoutées au cours des 12 derniers mois
                </CardDescription>
              </CardHeader>
              <CardContent className="mt-6 ps-0">
                <Chart data={months} />
              </CardContent>
            </TabsContent>
            <TabsContent value="formats">
              <CardHeader>
                <CardTitle>Répartition par format</CardTitle>
                <CardDescription>Ensemble de la bibliothèque</CardDescription>
              </CardHeader>
              <CardContent className="mt-6 ps-0">
                <Chart
                  data={Object.entries(kinds).map(([kind, name]) => ({
                    name,
                    total: sources.filter((s) => s.kind === kind).length,
                  }))}
                />
              </CardContent>
            </TabsContent>
          </Suspense>
        </Card>
        <Card className="min-w-0 @4xl/content:col-span-3">
          <CardHeader>
            <CardTitle>Sources récentes</CardTitle>
            <CardDescription>Les cinq dernières importations</CardDescription>
          </CardHeader>
          <CardContent className="grid gap-6">
            {sources.slice(0, 5).map((s) => (
              <a
                key={s.id}
                href={"#source/" + s.id}
                className="flex min-w-0 items-center gap-3 hover:underline"
              >
                <FormatIcon kind={s.kind} />
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium">{s.name}</div>
                  <p className="text-xs text-muted-foreground">
                    {dateLabel(s.created_at)}
                  </p>
                </div>
                <StatusPill status={s.status} />
              </a>
            ))}
            {!sources.length && (
              <div className="empty">
                <FolderOpen />
                <p>
                  {loading
                    ? "Chargement…"
                    : "Importez un document ou une vidéo pour commencer."}
                </p>
              </div>
            )}
            <Button variant="outline" onClick={() => navigate("bibliotheque")}>
              Voir la bibliothèque <ArrowRight />
            </Button>
          </CardContent>
        </Card>
      </div>
    </Tabs>
  );
}
export function Library({
  sources,
  review = false,
  loading,
}: {
  sources: Source[];
  review?: boolean;
  loading: boolean;
}) {
  const [term, setTerm] = useState(""),
    [kind, setKind] = useState(""),
    [status, setStatus] = useState("");
  const normalize = (s: string) =>
    s
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
  const base = review ? sources.filter((s) => s.status === "review") : sources;
  const rows = base.filter(
    (s) =>
      normalize(s.name).includes(normalize(term)) &&
      (!kind || s.kind === kind) &&
      (!status || s.status === status),
  );
  return (
    <>
      {review && (
        <div className="info-strip">
          <CheckCheck size={21} />
          <p>
            Relisez la synthèse et les passages de chaque source. Votre
            validation autorise leur indexation et leur utilisation par
            l’assistant.
          </p>
        </div>
      )}
      <Card className="gap-4 overflow-hidden pb-0">
        <div className="panel-heading">
          <h2>
            {review ? "Sources à valider" : "Toutes les sources"}{" "}
            <span className="count">{base.length}</span>
          </h2>
        </div>
        <div className="filters">
          <label className="search-field">
            <Search size={17} />
            <input
              aria-label="Rechercher une source"
              placeholder="Rechercher une source…"
              value={term}
              onChange={(e) => setTerm(e.target.value)}
            />
          </label>
          <label className="select-wrap">
            <SlidersHorizontal size={15} />
            <select
              aria-label="Filtrer par format"
              value={kind}
              onChange={(e) => setKind(e.target.value)}
            >
              <option value="">Tous les formats</option>
              {Object.entries(kinds).map(([v, t]) => (
                <option key={v} value={v}>
                  {t}
                </option>
              ))}
            </select>
          </label>
          {!review && (
            <label className="select-wrap">
              <select
                aria-label="Filtrer par statut"
                value={status}
                onChange={(e) => setStatus(e.target.value)}
              >
                <option value="">Tous les statuts</option>
                {Object.entries(statuses).map(([v, t]) => (
                  <option key={v} value={v}>
                    {t}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        <SourceList
          sources={rows}
          loading={loading}
          empty={
            term || kind || status
              ? "Aucune source ne correspond à ces filtres."
              : review
                ? "Aucune source en attente de validation."
                : "Votre bibliothèque est vide."
          }
        />
      </Card>
    </>
  );
}
