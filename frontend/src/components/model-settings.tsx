import { useState } from "react";
import { CircuitBoard, RefreshCw, LoaderCircle } from "lucide-react";
import {
  api,
  json,
  providerNames,
  type Provider,
  type Health,
} from "@/lib/workspace";
import { Card } from "./ui/card";
import { Button } from "./ui/button";
import { Input } from "./ui/input";
import { Badge } from "./ui/badge";

export function ModelSettings({
  health,
  refresh,
}: {
  health: Health;
  refresh: () => Promise<void>;
}) {
  const [provider, setProvider] = useState<Provider>(health.mode);
  const [model, setModel] = useState(health.model || "");
  const [key, setKey] = useState("");
  const [vision, setVision] = useState(health.vision);
  const [choices, setChoices] = useState<string[]>([]);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [tested, setTested] = useState(false);
  const auth = health.keys[provider];
  const disabled =
    !!busy ||
    (provider !== "local" && !model.trim()) ||
    (auth === "missing" && !key.trim());
  function reset() {
    setMessage("");
    setError("");
    setTested(false);
  }
  function select(p: Provider) {
    reset();
    setChoices([]);
    setKey("");
    setProvider(p);
    setModel(
      p === health.mode
        ? health.model || ""
        : p === "gemini"
          ? health.default_gemini
          : "",
    );
    setVision(
      p === health.mode
        ? health.vision
        : ["openai", "gemini", "anthropic"].includes(p),
    );
  }
  async function action(kind: "list" | "test" | "save" | "forget") {
    setBusy(kind);
    setMessage("");
    setError("");
    const data = { provider, model: model.trim(), vision, api_key: key.trim() };
    try {
      if (kind === "list") {
        const list = await api<string[]>(
          "/api/models/list",
          json({ ...data, model: "" }),
        );
        setChoices(list);
        setMessage(
          list.length
            ? list.length +
                " modèles détectés. Sélectionnez un modèle dans la liste."
            : "Aucun modèle détecté.",
        );
      } else if (kind === "forget") {
        await api("/api/models/forget", json({ provider }));
        setKey("");
        setTested(false);
        await refresh();
      } else {
        if (!tested && provider !== "local") {
          await api("/api/models/test", json(data));
          setTested(true);
        }
        if (kind === "save") {
          await api("/api/models", json(data));
          setKey("");
          setTested(false);
          await refresh();
          setMessage("Préférences enregistrées.");
        } else setMessage("Test de génération réussi avec " + model + ".");
      }
    } catch (e) {
      setTested(false);
      setError((e as Error).message);
    } finally {
      setBusy("");
    }
  }
  return (
    <Card className="panel analysis-panel">
      <div className="section-heading">
        <span className="stat-icon">
          <CircuitBoard size={18} />
        </span>
        <h2>Modèle d’analyse</h2>
        <Badge variant="secondary" className="max-w-full truncate">
          Actif · {health.model || providerNames.local}
        </Badge>
      </div>
      <p className="muted">
        Ce modèle analyse les documents, produit les synthèses et répond aux
        questions de l’assistant et de MCP.
      </p>
      <fieldset disabled={!!busy} className="grid w-full min-w-0 gap-4">
        <label className="grid gap-2 font-medium">
          Fournisseur d’analyse
          <select
            className="h-9 w-full rounded-md border bg-background px-3 font-normal shadow-xs"
            value={provider}
            onChange={(e) => select(e.target.value as Provider)}
          >
            {Object.entries(providerNames).map(([p, label]) => (
              <option
                key={p}
                value={p}
                disabled={!health.cloud && !!health.keys[p as Provider]}
              >
                {label}
              </option>
            ))}
          </select>
        </label>
        {!health.cloud && (
          <p className="muted">
            Le serveur est configuré en mode local uniquement.
          </p>
        )}
        {provider !== "local" && (
          <>
            {provider === "gemini" ? (
              <p className="muted">
                Votre clé personnelle Google AI Studio est utilisée pour cette
                analyse.
              </p>
            ) : auth ? (
              <div className="grid gap-2">
                <label className="grid gap-2 font-medium">
                  Clé API personnelle · {providerNames[provider]}
                  <Input
                    type="password"
                    autoComplete="off"
                    maxLength={512}
                    placeholder={
                      auth === "server"
                        ? "Clé du serveur disponible"
                        : auth === "personal"
                          ? "Clé personnelle enregistrée"
                          : "Clé requise"
                    }
                    value={key}
                    onChange={(e) => {
                      reset();
                      setKey(e.target.value);
                      setChoices([]);
                    }}
                  />
                </label>
                <p className="text-xs text-muted-foreground">
                  {auth === "server"
                    ? "Laissez vide pour utiliser la clé du serveur. "
                    : ""}
                  Les clés personnelles sont chiffrées sur ce poste.
                </p>
                {auth === "personal" && (
                  <Button
                    className="justify-self-start"
                    size="sm"
                    variant="outline"
                    onClick={() => action("forget")}
                  >
                    Supprimer ma clé
                  </Button>
                )}
              </div>
            ) : (
              <p className="muted">
                Démarrez {providerNames[provider]} sur ce poste au port{" "}
                {provider === "ollama" ? "11434" : "1234"} et chargez un modèle
                compatible JSON.
              </p>
            )}
            <div className="flex flex-wrap items-end gap-2">
              <label className="grid min-w-0 flex-1 basis-56 gap-2 font-medium">
                Identifiant du modèle
                <Input
                  autoComplete="off"
                  value={model}
                  placeholder="Saisir ou choisir un modèle"
                  onChange={(e) => {
                    reset();
                    setModel(e.target.value);
                  }}
                />
              </label>
              <Button
                variant="outline"
                disabled={auth === "missing" && !key.trim()}
                onClick={() => action("list")}
              >
                <RefreshCw className={busy === "list" ? "spin" : ""} />
                Lister les modèles
              </Button>
            </div>
            {choices.length > 0 && (
              <select
                aria-label="Modèles disponibles"
                className="h-9 w-full min-w-0 rounded-md border bg-background px-2"
                value={choices.includes(model) ? model : ""}
                onChange={(e) => {
                  reset();
                  setModel(e.target.value);
                }}
              >
                <option value="" disabled>
                  Choisir dans la liste
                </option>
                {choices.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            )}
            {provider !== "gemini" && (
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={vision}
                  onChange={(e) => {
                    reset();
                    setVision(e.target.checked);
                  }}
                />
                Inclure les images et les captures vidéo si le modèle accepte
                les images
              </label>
            )}
          </>
        )}
        <div className="rounded-lg bg-muted p-3 text-sm">
          {health.cloud
            ? "La recherche utilise Gemini Embedding 2 et pgvector dans PostgreSQL. Changer le modèle d’analyse ne modifie pas les vecteurs existants."
            : "Recherche textuelle PostgreSQL hors ligne."}
        </div>
        {provider !== "local" && (
          <p className="text-xs text-muted-foreground">
            Le test envoie un court texte sans document. Enregistrer lance ce
            test si nécessaire. Le fournisseur peut facturer cet appel.
          </p>
        )}
        <div className="flex flex-wrap gap-2">
          <Button disabled={disabled} onClick={() => action("save")}>
            {busy === "save" && <LoaderCircle className="spin" />}Enregistrer le
            modèle
          </Button>
          {provider !== "local" && (
            <Button
              variant="outline"
              disabled={disabled || tested}
              onClick={() => action("test")}
            >
              {busy === "test" && <LoaderCircle className="spin" />}Tester le
              modèle
            </Button>
          )}
        </div>
      </fieldset>
      {error && (
        <p className="text-destructive" role="alert">
          {error}
        </p>
      )}
      {message && <p role="status">{message}</p>}
    </Card>
  );
}
