import { GeminiKey } from "./gemini-key";
import { ModelSettings } from "./model-settings";
import { Card } from "./ui/card";
import { useState } from "react";
import { Check, Copy, ExternalLink, HardDrive, Plug } from "lucide-react";
import { API, api, json, type Health } from "@/lib/workspace";
import { Button } from "./ui/button";

export function Settings({
  health,
  refresh,
}: {
  health: Health | null;
  refresh: () => Promise<void>;
}) {
  const [copied, setCopied] = useState(false),
    [error, setError] = useState("");
  const url = health?.mcp_url || API + "/mcp/";
  const [token, setToken] = useState(""),
    [notice, setNotice] = useState("");
  async function manageToken(revoke = false) {
    setError("");
    setNotice("");
    try {
      const result = await api<{ token?: string }>(
        revoke ? "/api/auth/revoke" : "/api/auth/token",
        json({}),
      );
      setToken(result.token || "");
      setNotice(
        revoke
          ? "Accès MCP révoqué."
          : "Copiez ce jeton maintenant. Il remplace le précédent.",
      );
    } catch (e) {
      setError((e as Error).message);
    }
  }
  return (
    <div className="settings-stack">
      {health?.cloud && <GeminiKey health={health} refresh={refresh} />}
      {health && (
        <ModelSettings
          key={JSON.stringify(health)}
          health={health}
          refresh={refresh}
        />
      )}
      <Card className="panel analysis-panel">
        <div className="section-heading">
          <span className="stat-icon green">
            <Plug size={18} />
          </span>
          <h2>Connexion MCP</h2>
        </div>
        <p className="muted">
          Ajoutez cette adresse comme serveur HTTP dans votre assistant IA. Les
          outils exposent les sources validées et leurs références.
        </p>
        <div className="endpoint">
          <code>{url}</code>
          <Button
            variant="ghost"
            size="sm"
            onClick={async () => {
              try {
                await navigator.clipboard.writeText(url);
                setCopied(true);
                setError("");
              } catch {
                setError("Sélectionnez et copiez l’adresse du serveur.");
              }
            }}
          >
            {copied ? <Check size={15} /> : <Copy size={15} />}{" "}
            {copied ? "Copiée" : "Copier"}
          </Button>
        </div>
        <p className="muted">
          Dans le client MCP, utilisez un jeton personnel avec
          l’authentification Bearer.
        </p>
        <div className="detail-actions">
          <Button variant="outline" size="sm" onClick={() => manageToken()}>
            Générer un jeton
          </Button>
          <Button variant="ghost" size="sm" onClick={() => manageToken(true)}>
            Révoquer le jeton
          </Button>
        </div>
        {notice && <p role="status">{notice}</p>}
        {token && (
          <div className="endpoint">
            <code>{token}</code>
            <Button
              size="sm"
              variant="ghost"
              onClick={() =>
                navigator.clipboard
                  .writeText(token)
                  .then(() => setNotice("Jeton copié."))
                  .catch(() =>
                    setError("Sélectionnez le jeton pour le copier."),
                  )
              }
            >
              Copier le jeton
            </Button>
          </div>
        )}
        {error && <small role="alert">{error}</small>}
      </Card>
      <Card className="panel analysis-panel">
        <div className="section-heading">
          <span className="stat-icon amber">
            <HardDrive size={18} />
          </span>
          <h2>API locale</h2>
        </div>
        <p className="muted">
          Consultez les opérations d’importation, de validation et de recherche
          dans la documentation interactive de FastAPI.
        </p>
        <Button asChild variant="outline" size="sm">
          <a href={API + "/docs"} target="_blank" rel="noreferrer">
            Documentation API <ExternalLink size={15} />
          </a>
        </Button>
      </Card>
    </div>
  );
}
