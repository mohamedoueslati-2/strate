import { Input } from "./ui/input";
import { Textarea } from "./ui/textarea";
import { Card } from "./ui/card";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "./ui/dialog";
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
  Pencil,
  Trash2,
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
    [selected, setSelected] = useState(position),
    [tab, setTab] = useState("structured");
  const [reload, setReload] = useState(0);
  const [dialog, setDialog] = useState<
    "rename" | "delete" | "passage" | "reopen" | null
  >(null);
  const [name, setName] = useState("");
  const [dialogError, setDialogError] = useState("");
  function open(action: typeof dialog) {
    setDialogError("");
    setDialog(action);
  }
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
    setSelected(position);
    setTab("structured");
  }, [position]);
  async function act(
    decision: "save" | "approve" | "reject" | "reopen" | "retry",
  ) {
    if (!source) return;
    setBusy(true);
    setError("");
    try {
      const originals = new Map(source.passages.map((p) => [p.id, p]));
      const updates = parts
        .filter((p) => {
          const original = originals.get(p.id);
          originals.delete(p.id);
          return p.title !== original?.title || p.text !== original?.text;
        })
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
              removed: [...originals.keys()],
            }),
      );
      display(data);
      changed();
      if (["processing", "indexing"].includes(data.status))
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
  const pick = Math.max(
      0,
      parts.findIndex((p) => p.position === selected),
    ),
    part = parts[pick],
    editable = source?.status === "review";
  async function confirmAction() {
    if (!source || busy) return;
    if (dialog === "passage") {
      if (parts.length <= 1) return;
      setSelected((parts[pick + 1] ?? parts[pick - 1]).position);
      setParts(parts.filter((p) => p.id !== part.id));
      open(null);
      return;
    }
    if (dialog === "reopen") {
      open(null);
      setTab("structured");
      await act("reopen");
      return;
    }
    setBusy(true);
    const url = "/api/sources/" + id;
    try {
      if (dialog === "delete") {
        await api(url + "?revision=" + source.revision, { method: "DELETE" });
        navigate("bibliotheque");
        notify("Source supprimée.");
      } else {
        const data = await api<Detail>(url, {
          ...json({ name, revision: source.revision }),
          method: "PATCH",
        });
        // Keep unsaved passage edits and summary intact.
        setSource(data);
        notify("Source renommée.");
      }
      open(null);
      changed();
    } catch (e) {
      setDialogError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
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
            onClick={() => open("reopen")}
          >
            <Pencil size={15} />
            Modifier le contenu
          </Button>
        )}
        {!["processing", "indexing"].includes(source.status) && (
          <>
            <Button
              variant="outline"
              size="sm"
              disabled={busy}
              onClick={() => {
                setName(source.name.slice(0, -source.extension.length));
                open("rename");
              }}
            >
              <Pencil /> Renommer
            </Button>
            <Button
              variant="ghost"
              className="text-destructive"
              size="sm"
              disabled={busy}
              onClick={() => open("delete")}
            >
              <Trash2 /> Supprimer la source
            </Button>
          </>
        )}
      </div>
      <Dialog
        open={!!dialog}
        onOpenChange={(visible) => {
          if (!visible && !busy) open(null);
        }}
      >
        <DialogContent>
          <form
            className="grid gap-5"
            onSubmit={(e) => {
              e.preventDefault();
              void confirmAction();
            }}
          >
            <DialogHeader>
              <DialogTitle>
                {dialog === "rename"
                  ? "Renommer la source"
                  : dialog === "passage"
                    ? "Supprimer ce passage ?"
                    : dialog === "reopen"
                      ? "Modifier le contenu ?"
                      : "Supprimer la source ?"}
              </DialogTitle>
              <DialogDescription className="break-words">
                {dialog === "rename"
                  ? "Le nom sera mis à jour dans la bibliothèque et les prochaines citations."
                  : dialog === "passage"
                    ? `« ${part?.locator} » sera retiré à l’enregistrement. Vérifiez aussi la synthèse. Le fichier original reste intact.`
                    : dialog === "reopen"
                      ? "La source repassera en validation. L’assistant pourra la consulter après une nouvelle validation et indexation."
                      : `Le fichier « ${source.name} », ses passages et son index seront définitivement supprimés de Strate.`}
              </DialogDescription>
            </DialogHeader>
            {dialog === "rename" && (
              <label className="grid gap-2 text-sm">
                Nom de la source
                <span className="flex items-center gap-2">
                  <Input
                    required
                    maxLength={245 - source.extension.length}
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                  />
                  {source.extension}
                </span>
              </label>
            )}
            {dialogError && (
              <p role="alert" className="text-sm text-destructive">
                {dialogError}
              </p>
            )}
            <DialogFooter>
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                onClick={() => open(null)}
              >
                Annuler
              </Button>
              <Button
                type="submit"
                variant={
                  dialog === "delete" || dialog === "passage"
                    ? "destructive"
                    : "default"
                }
                disabled={busy || (dialog === "rename" && !name.trim())}
              >
                {dialog === "rename"
                  ? "Renommer"
                  : dialog === "reopen"
                    ? "Modifier"
                    : "Supprimer"}
              </Button>
            </DialogFooter>
          </form>
        </DialogContent>
      </Dialog>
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
                    onClick={() => setSelected(parts[pick - 1].position)}
                  >
                    <ChevronLeft size={16} />
                  </button>
                  <label>
                    <span className="sr-only">Sélectionner un passage</span>
                    <select
                      value={part.position}
                      onChange={(e) => setSelected(Number(e.target.value))}
                    >
                      {parts.map((p, i) => (
                        <option key={p.id} value={p.position}>
                          {i + 1} · {p.locator}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    aria-label="Passage suivant"
                    disabled={pick === parts.length - 1}
                    onClick={() => setSelected(parts[pick + 1].position)}
                  >
                    <ChevronRight size={16} />
                  </button>
                  {editable && parts.length > 1 && (
                    <Button
                      variant="ghost"
                      size="sm"
                      className="text-destructive"
                      disabled={busy}
                      onClick={() => open("passage")}
                    >
                      <Trash2 /> Supprimer le passage
                    </Button>
                  )}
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
              {parts.length < source.passages.length && (
                <Button
                  variant="outline"
                  disabled={busy}
                  onClick={() => {
                    const kept = new Map(parts.map((p) => [p.id, p]));
                    setParts(source.passages.map((p) => kept.get(p.id) ?? p));
                  }}
                >
                  Annuler les suppressions (
                  {source.passages.length - parts.length})
                </Button>
              )}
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
