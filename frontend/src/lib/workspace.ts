export const API = (
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8010"
).replace(/\/$/, "");
export type Kind = "pdf" | "word" | "slides" | "video";
export type Account = { id: string; name: string; email: string };
export type Status =
  "processing" | "review" | "indexing" | "ready" | "rejected" | "error";
export type Source = {
  id: string;
  name: string;
  kind: Kind;
  extension: string;
  size: number;
  created_at: string;
  status: Status;
  stage: string;
  quota_retry_at: number | null;
  example: boolean;
  summary: string;
  error: string;
  engine: string;
  index_engine: string;
  revision: number;
  duration: number | null;
  passage_count: number;
};
export type Passage = {
  id: string;
  source_id: string;
  position: number;
  locator: string;
  title: string;
  text: string;
  raw: string;
  preview_url: string | null;
  page: number | null;
  start: number | null;
  end: number | null;
};
export type Detail = Source & { passages: Passage[] };
export const providerNames = {
  gemini: "Google AI Studio",
  openai: "OpenAI · GPT",
  anthropic: "Anthropic · Claude",
  ollama: "Ollama",
  lmstudio: "LM Studio",
  local: "Extraction sans LLM",
};
export type Provider = keyof typeof providerNames;
export type Health = {
  cloud: boolean;
  default_gemini: string;
  vision: boolean;
  keys: Partial<Record<Provider, "server" | "personal" | "missing">>;
  status: string;
  mode: Provider;
  model: string | null;
  embedding_model: string | null;
  mcp_url: string;
};
export type Citation = {
  number: number;
  id: string;
  source_id: string;
  position: number;
  locator: string;
  title: string;
  text: string;
  name: string;
  kind: Kind;
  original_url: string;
};
export type Answer = {
  model?: string;
  mode: Provider;
  claims: { text: string; references: number[] }[];
  citations: Citation[];
};
export const kinds: Record<Kind, string> = {
  pdf: "PDF",
  word: "Word",
  slides: "PowerPoint",
  video: "Vidéo",
};
export const statuses: Record<Status, string> = {
  processing: "En analyse",
  review: "À valider",
  indexing: "Indexation",
  ready: "Indexée",
  rejected: "Écartée",
  error: "En échec",
};
export const pageNames = {
  accueil: "Vue d’ensemble",
  bibliotheque: "Bibliothèque",
  validation: "Validation",
  assistant: "Assistant",
  parametres: "Paramètres",
  source: "Fiche source",
};
export type View = keyof typeof pageNames;

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(API + path, {
      cache: "no-store",
      credentials: "include",
      ...options,
    });
  } catch {
    throw new Error(
      "L’API locale est inaccessible. Vérifiez que FastAPI est démarré.",
    );
  }
  if (!response.ok) {
    if (response.status === 401 && path !== "/api/auth/login")
      window.dispatchEvent(new Event("strate-expired"));
    const body = await response.json().catch(() => ({}));
    throw new Error(
      typeof body.detail === "string"
        ? body.detail
        : "La requête a échoué (" + response.status + ").",
    );
  }
  return response.json();
}
export function json(data: unknown): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  };
}
export const fileSize = (n: number) =>
  n >= 1048576
    ? (n / 1048576).toLocaleString("fr-FR", { maximumFractionDigits: 1 }) +
      " Mio"
    : Math.max(1, Math.round(n / 1024)) + " Kio";
export const dateLabel = (s: string) =>
  new Intl.DateTimeFormat("fr-FR", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date(s));
export function navigate(view: View, id?: string, position?: number) {
  window.location.hash = [view, id, position].filter(Boolean).join("/");
}
export function stageLabel(stage: string) {
  if (stage.startsWith("structure"))
    return (
      "Structuration des passages" +
      (stage.includes(":") ? " · " + stage.split(":")[1] : "")
    );
  return (
    (
      {
        extract: "Extraction du contenu",
        synthesis: "Rédaction de la synthèse",
        index: "Indexation des passages validés",
      } as Record<string, string>
    )[stage] || ""
  );
}
