import { useState, useRef } from "react";
import {
  Dialog,
  DialogContent,
  DialogTitle,
  DialogDescription,
} from "./ui/dialog";
import {
  ArrowRight,
  FolderOpen,
  Layers3,
  LoaderCircle,
  Upload,
  X,
} from "lucide-react";
import { api, fileSize, type Source } from "@/lib/workspace";
import { Button } from "./ui/button";

const accept = ".pdf,.docx,.pptx,.mp4,.mov,.mkv,.webm,.m4v";
export function ImportDialog({
  open,
  onClose,
  onImported,
}: {
  open: boolean;
  onClose: () => void;
  onImported: (message: string) => void;
}) {
  const [files, setFiles] = useState<File[]>([]),
    [drag, setDrag] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const input = useRef<HTMLInputElement>(null);
  function add(incoming: FileList | null) {
    if (!incoming) return;
    const valid: File[] = [],
      invalid: string[] = [];
    for (const f of Array.from(incoming)) {
      if (
        !accept.split(",").some((ext) => f.name.toLowerCase().endsWith(ext)) ||
        !f.size ||
        f.size > 256 * 1024 * 1024
      )
        invalid.push(f.name);
      else valid.push(f);
    }
    setError(
      invalid.length
        ? "Format ou taille non admis pour " + invalid.join(", ") + "."
        : "",
    );
    setFiles((previous) => [
      ...previous,
      ...valid.filter(
        (f) => !previous.some((x) => x.name === f.name && x.size === f.size),
      ),
    ]);
  }
  async function submit(examples = false) {
    setBusy(true);
    setError("");
    try {
      let count = 0;
      if (examples)
        count = (await api<Source[]>("/api/examples", { method: "POST" }))
          .length;
      else
        for (const file of files) {
          const form = new FormData();
          form.append("file", file);
          await api("/api/sources", { method: "POST", body: form });
          count++;
          setFiles((r) => r.filter((x) => x !== file));
        }
      onImported(
        count
          ? count +
              " fichier" +
              (count > 1 ? "s importés" : " importé") +
              ". L’analyse est en cours."
          : "La collection d’exemples est déjà dans votre bibliothèque.",
      );
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        if (!v && !busy) onClose();
      }}
    >
      <DialogContent
        showCloseButton={!busy}
        className="max-h-[90svh] overflow-y-auto"
      >
        <DialogTitle>Importer des sources</DialogTitle>
        <DialogDescription>
          Ajoutez les documents et vidéos à analyser dans votre espace.
        </DialogDescription>
        <input
          type="file"
          ref={input}
          accept={accept}
          multiple
          hidden
          aria-label="Fichiers à importer"
          onChange={(e) => {
            add(e.target.files);
            e.target.value = "";
          }}
        />
        <button
          className={"dropzone" + (drag ? " dragging" : "")}
          disabled={busy}
          onDragOver={(e) => {
            e.preventDefault();
            setDrag(true);
          }}
          onDragLeave={() => setDrag(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDrag(false);
            add(e.dataTransfer.files);
          }}
          onClick={() => input.current?.click()}
        >
          <Upload size={26} />
          <strong>Déposez vos fichiers ici</strong>
          <span>
            ou <u>parcourez votre ordinateur</u>
          </span>
          <small>PDF, DOCX, PPTX et vidéos · 256 Mio par fichier</small>
        </button>
        {files.length > 0 && (
          <ul className="upload-files">
            {files.map((f) => (
              <li key={f.name + f.size}>
                <FolderOpen size={15} />
                <span>{f.name}</span>
                <small>{fileSize(f.size)}</small>
                <button
                  className="bare"
                  aria-label={"Retirer " + f.name}
                  disabled={busy}
                  onClick={() => setFiles((r) => r.filter((x) => x !== f))}
                >
                  <X size={15} />
                </button>
              </li>
            ))}
          </ul>
        )}
        {error && (
          <p className="error-box" role="alert">
            {error}
          </p>
        )}
        <div className="modal-actions">
          <Button
            variant="ghost"
            size="sm"
            disabled={busy}
            onClick={() => submit(true)}
          >
            <Layers3 size={16} />
            Charger les exemples
          </Button>
          <Button disabled={!files.length || busy} onClick={() => submit()}>
            {busy ? (
              <LoaderCircle className="spin" size={16} />
            ) : (
              <ArrowRight size={16} />
            )}
            Importer{files.length > 0 ? " (" + files.length + ")" : ""}
          </Button>
        </div>
      </DialogContent>
    </Dialog>
  );
}
