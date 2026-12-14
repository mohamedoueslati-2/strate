import { Input } from "./ui/input";
import { Textarea } from "./ui/textarea";
import { Card } from "./ui/card";
import { useEffect, useState } from "react";
import {
  ArrowLeft,
  Check,
  ChevronLeft,
  ChevronRight,
  ExternalLink,
  FileSearch,
  Image as ImageIcon,
  LoaderCircle,
  RefreshCw,
  RotateCcw,
  Save,
  X,
} from "lucide-react";
import {
  API,
  api,
  dateLabel,
  fileSize,
  json,
  kinds,
  navigate,
  stageLabel,
  type Detail,
  type Passage,
} from "@/lib/workspace";
import { FormatIcon, StatusPill } from "./library";
import { Button } from "./ui/button";

export function SourceDetail({
  id,
  position,
  changed,
  notify,
}: {
  id: string;
  position: number;
  changed: () => void;
  notify: (s: string) => void;
}) {
  const [source, setSource] = useState<Detail | null>(null),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const [summary, setSummary] = useState(""),
    [parts, setParts] = useState<Passage[]>([]),
    [selected, setSelected] = useState(Math.max(0, position - 1)),
    [tab, setTab] = useState("structured");
  const [reload, setReload] = useState(0);
  function display(data: Detail) {
    setSource(data);
    setSummary(data.summary);
    setParts(data.passages);
  }
  useEffect(() => {
    let active = true,
      timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const data = await api<Detail>("/api/sources/" + id);
        if (!active) return;
        display(data);
        setError("");
        if (["processing", "indexing"].includes(data.status))
          timer = setTimeout(load, 1800);
        else if (data.status === "error") timer = setTimeout(load, 12000);
      } catch (e) {
        if (active) {
          setError((e as Error).message);
          timer = setTimeout(load, 5000);
        }
      }
    }
    load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [id, reload]);
  useEffect(() => {
    setSelected(Math.max(0, position - 1));
  }, [position]);
  async function act(
    decision: "save" | "approve" | "reject" | "reopen" | "retry",
  ) {
    if (!source) return;
    setBusy(true);
    setError("");
    try {
      const updates = parts
        .filter(
          (p, i) =>
            p.title !== source.passages[i].title ||
            p.text !== source.passages[i].text,
        )
        .map(({ id, title, text }) => ({ id, title, text }));
      const data = await api<Detail>(
        "/api/sources/" + id + (decision === "retry" ? "/retry" : "/review"),
        decision === "retry"
          ? { method: "POST" }
          : json({
              revision: source.revision,
              decision,
              summary,
              passages: updates,
            }),
      );
      display(data);
      changed();
      setReload((v) => v + 1);
      notify(
        {
          save: "Modifications enregistrées.",
          approve: "Source validée. L’indexation est en cours.",
          reject: "Source écartée.",
          reopen: "Source rouverte pour validation.",
          retry: "Traitement relancé.",
        }[decision],
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  const pick = Math.min(selected, Math.max(0, parts.length - 1)),
    part = parts[pick],
    editable = source?.status === "review";
  function edit(key: "title" | "text", value: string) {
    setParts((prev) =>
      prev.map((p, i) => (i === pick ? { ...p, [key]: value } : p)),
    );
  }
  const file = API + "/api/sources/" + id + "/file",
    fragment =
      part?.start != null
        ? "#t=" + part.start
        : source?.kind === "pdf" && part?.page
          ? "#page=" + part.page
          : "";
  if (!source)
    return (
      <div className="empty">
        {error ? (
          <>
            <p role="alert">{error}</p>
            <Button variant="outline" onClick={() => setReload((v) => v + 1)}>
              Réessayer
            </Button>
          </>
        ) : (
          <>
            <LoaderCircle className="spin" />
            Chargement de la source…
          </>
        )}
      </div>
    );
  return (
    <>
      <button className="back-link" onClick={() => navigate("bibliotheque")}>
        <ArrowLeft size={15} />
        Bibliothèque
      </button>
      <div className="detail-heading">
        <FormatIcon kind={source.kind} />
        <div>
          <h1>{source.name}</h1>
          <p>
            {kinds[source.kind]} · {fileSize(source.size)} ·{" "}
            {dateLabel(source.created_at)}
            {source.example ? " · Exemple" : ""}
          </p>
        </div>
        <StatusPill status={source.status} />
      </div>
      {error && (
        <div className="error-box" role="alert">
          {error}{" "}
          <button
            className="text-action"
            onClick={() => setReload((v) => v + 1)}
          >
            Recharger
          </button>
        </div>
      )}
      {source.status === "error" && (
        <div className="error-box">
          <p>{source.error}</p>
          <Button
            variant="outline"
            disabled={busy}
            onClick={() => act("retry")}
          >
            <RefreshCw size={16} />
            Relancer le traitement
          </Button>
        </div>
      )}
      {["processing", "indexing"].includes(source.status) && (
        <div className="info-strip" role="status">
          <LoaderCircle className="spin" />
          <p>
            {stageLabel(source.stage)}…
            {source.quota_retry_at && source.quota_retry_at * 1000 > Date.now()
              ? " En attente du quota Gemini. Reprise automatique à " +
                new Date(source.quota_retry_at * 1000).toLocaleTimeString(
                  "fr-FR",
                ) +
                "."
              : ""}
          </p>
        </div>
      )}
      <div className="detail-actions">
        <Button asChild variant="outline" size="sm">
          <a href={file + fragment} target="_blank" rel="noreferrer">
            <ExternalLink size={15} />
            Fichier original
          </a>
        </Button>
        {(source.status === "ready" ||
          source.status === "rejected" ||
          (source.status === "error" && source.stage === "index")) && (
          <Button
            variant="outline"
            size="sm"
            disabled={busy}
            onClick={() => act("reopen")}
          >
            <RotateCcw size={15} />
            Rouvrir la validation
          </Button>
        )}
      </div>
      {parts.length > 0 && (
        <>
          <Card className="panel analysis-panel">
            <div className="section-heading">
              <span className="stat-icon indigo">
                <FileSearch size={18} />
              </span>
              <h2>Synthèse</h2>
              <small>
                {source.engine === "local"
                  ? "Extraction locale"
                  : source.engine}
              </small>
            </div>
            {editable ? (
              <Textarea
                className="editor"
                aria-label="Synthèse à valider"
                rows={4}
                value={summary}
                onChange={(e) => setSummary(e.target.value)}
              />
            ) : (
              <p className="reading">
                {summary || "Aucune synthèse enregistrée."}
              </p>
            )}
          </Card>
          {part && (
            <Card className="panel analysis-panel">
              <div className="passage-heading">
                <h2>
                  Passages <span className="count">{parts.length}</span>
                </h2>
                <div className="pager">
                  <button
                    aria-label="Passage précédent"
                    disabled={!pick}
                    onClick={() => setSelected(pick - 1)}
                  >
                    <ChevronLeft size={16} />
                  </button>
                  <label>
                    <span className="sr-only">Sélectionner un passage</span>
                    <select
                      value={pick}
                      onChange={(e) => setSelected(Number(e.target.value))}
                    >
                      {parts.map((p, i) => (
                        <option key={p.id} value={i}>
                          {i + 1} · {p.locator}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    aria-label="Passage suivant"
                    disabled={pick === parts.length - 1}
                    onClick={() => setSelected(pick + 1)}
                  >
                    <ChevronRight size={16} />
                  </button>
                </div>
              </div>
              <div className="passage-grid">
                <div className="passage-reading">
                  <div className="tabs">
                    <button
                      className={tab === "structured" ? "active" : ""}
                      onClick={() => setTab("structured")}
                    >
                      Texte structuré
                    </button>
                    <button
                      className={tab === "raw" ? "active" : ""}
                      onClick={() => setTab("raw")}
                    >
                      Extraction brute
                    </button>
                  </div>
                  {tab === "raw" ? (
                    <p className="reading">
                      {part.raw ||
                        "Ce passage contient uniquement un élément visuel."}
                    </p>
                  ) : editable ? (
                    <>
                      <label className="form-label">
                        <span id="passage-title-label">Titre du passage</span>
                        <Input
                          aria-labelledby="passage-title-label"
                          className="editor"
                          value={part.title}
                          onChange={(e) => edit("title", e.target.value)}
                        />
                      </label>
                      <label className="form-label">
                        <span id="passage-text-label">Contenu</span>
                        <Textarea
                          aria-labelledby="passage-text-label"
                          className="editor"
                          rows={8}
                          value={part.text}
                          onChange={(e) => edit("text", e.target.value)}
                        />
                      </label>
                    </>
                  ) : (
                    <>
                      <h3>{part.title}</h3>
                      <p className="reading">{part.text}</p>
                    </>
                  )}
                </div>
                <div className="preview">
                  <div>
                    <ImageIcon size={15} />
                    {part.locator}
                  </div>
                  {source.kind === "video" ? (
                    <video
                      key={part.id}
                      src={file + fragment}
                      poster={
                        part.preview_url ? API + part.preview_url : undefined
                      }
                      controls
                      preload="metadata"
                    />
                  ) : part.preview_url ? (
                    <a
                      href={API + part.preview_url}
                      target="_blank"
                      rel="noreferrer"
                    >
                      <img
                        src={API + part.preview_url}
                        alt={"Aperçu de " + part.locator}
                      />
                    </a>
                  ) : (
                    <p className="preview-text">
                      {part.raw || "Aucun visuel intégré."}
                    </p>
                  )}
                </div>
              </div>
            </Card>
          )}
          {editable && (
            <div className="review-actions">
              <Button
                variant="ghost"
                disabled={busy}
                onClick={() => act("reject")}
              >
                <X size={16} />
                Écarter
              </Button>
              <span />
              <Button
                variant="outline"
                disabled={busy}
                onClick={() => act("save")}
              >
                <Save size={15} />
                Enregistrer
              </Button>
              <Button disabled={busy} onClick={() => act("approve")}>
                {busy ? (
                  <LoaderCircle size={16} className="spin" />
                ) : (
                  <Check size={16} />
                )}
                Valider et indexer
              </Button>
            </div>
          )}
        </>
      )}
    </>
  );
}
