import { useState } from "react";
import { KeyRound, LoaderCircle } from "lucide-react";
import { api, json, type Health } from "@/lib/workspace";
import { Card } from "./ui/card";
import { Badge } from "./ui/badge";
import { Input } from "./ui/input";
import { Button } from "./ui/button";

export function GeminiKey({
  health,
  refresh,
}: {
  health: Health;
  refresh: () => Promise<void>;
}) {
  const required = health.keys.gemini !== "personal";
  const [editing, setEditing] = useState(required);
  const [key, setKey] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  async function save(remove = false) {
    if (
      remove &&
      !window.confirm(
        "Supprimer la clé Google AI Studio de ce compte ? Une nouvelle clé sera nécessaire pour continuer.",
      )
    )
      return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await api(
        remove ? "/api/models/forget" : "/api/models/gemini-key",
        json(remove ? { provider: "gemini" } : { api_key: key.trim() }),
      );
      setKey("");
      setEditing(false);
      setNotice("Clé vérifiée et enregistrée.");
      await refresh();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <Card className="panel analysis-panel">
      <div className="section-heading">
        <span className="stat-icon">
          <KeyRound size={18} />
        </span>
        <h2>Google AI Studio</h2>
        <Badge variant="secondary">
          {required ? "Clé obligatoire" : "Clé personnelle enregistrée"}
        </Badge>
      </div>
      <p className="muted">
        Gemini Embedding 2 indexe les passages validés et leurs médias, puis
        transforme les questions en vecteurs. Ces données sont envoyées à
        Google, même si un autre fournisseur analyse les documents.
      </p>
      {editing ? (
        <form
          className="grid w-full gap-3"
          onSubmit={(e) => {
            e.preventDefault();
            save();
          }}
        >
          <label className="grid gap-2 font-medium">
            Clé API personnelle Google AI Studio
            <Input
              type="password"
              required
              autoComplete="off"
              maxLength={512}
              value={key}
              placeholder="Collez votre clé Google AI Studio"
              onChange={(e) => setKey(e.target.value)}
              disabled={busy}
            />
          </label>
          <p className="text-xs text-muted-foreground">
            Votre clé est chiffrée sur ce poste. La vérification envoie un court
            texte de test à Google et peut être facturée.{" "}
            <a
              className="underline"
              href="https://aistudio.google.com/apikey"
              target="_blank"
              rel="noreferrer"
            >
              Obtenir une clé dans Google AI Studio
            </a>
          </p>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" disabled={!key.trim() || busy}>
              {busy && <LoaderCircle className="spin" />}Vérifier et enregistrer
            </Button>
            {!required && (
              <Button
                type="button"
                variant="outline"
                disabled={busy}
                onClick={() => {
                  setKey("");
                  setError("");
                  setEditing(false);
                }}
              >
                Annuler
              </Button>
            )}
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap gap-2">
          <Button
            variant="outline"
            disabled={busy}
            onClick={() => {
              setNotice("");
              setEditing(true);
            }}
          >
            Remplacer la clé
          </Button>
          <Button variant="ghost" disabled={busy} onClick={() => save(true)}>
            Supprimer la clé
          </Button>
        </div>
      )}
      {error && (
        <p role="alert" className="text-destructive">
          {error}
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
    </Card>
  );
}
