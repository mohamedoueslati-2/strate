import { Textarea } from "./ui/textarea";
import { Card } from "./ui/card";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  Layers3,
  LoaderCircle,
  Plus,
  ScanText,
  Sparkles,
} from "lucide-react";
import {
  api,
  json,
  navigate,
  type Answer,
  type Health,
  type Source,
} from "@/lib/workspace";
import { Button } from "./ui/button";

type Turn = { question: string; answer: Answer };
const suggestions = [
  "À quelle altitude se situe le col des Aulnes ?",
  "Comment les stations sont-elles réparties ?",
];
export function Assistant({
  accountId,
  sources,
  health,
}: {
  accountId: string;
  sources: Source[];
  health: Health | null;
}) {
  const [text, setText] = useState(""),
    [scope, setScope] = useState(""),
    [turns, setTurns] = useState<Turn[]>([]),
    [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [pending, setPending] = useState("");
  const last = useRef<HTMLDivElement>(null),
    input = useRef<HTMLTextAreaElement>(null),
    inflight = useRef(false);
  const ready = sources.filter((s) => s.status === "ready");
  useEffect(() => {
    try {
      setTurns(
        JSON.parse(
          sessionStorage.getItem("strate.dialogue." + accountId) || "[]",
        ),
      );
    } catch {}
  }, [accountId]);
  useEffect(() => {
    if (turns.length || busy)
      last.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [turns, busy]);
  function remember(value: Turn[]) {
    setTurns(value);
    try {
      sessionStorage.setItem(
        "strate.dialogue." + accountId,
        JSON.stringify(value),
      );
    } catch {}
  }
  async function ask(question = text) {
    const q = question.trim();
    if (!q || inflight.current || !ready.length) return;
    inflight.current = true;
    setBusy(true);
    setPending(q);
    setText("");
    setError("");
    try {
      const answer = await api<Answer>(
        "/api/ask",
        json({ question: q, source_id: scope || null }),
      );
      remember([...turns, { question: q, answer }]);
    } catch (e) {
      setError((e as Error).message);
      setText(q);
    } finally {
      setBusy(false);
      setPending("");
      inflight.current = false;
    }
  }
  return (
    <Card className="panel chat-panel">
      <div className="chat-toolbar">
        <label className="select-wrap">
          <Layers3 size={16} />
          <select
            aria-label="Sources de la question"
            value={scope}
            onChange={(e) => setScope(e.target.value)}
            disabled={busy}
          >
            <option value="">
              Toutes les sources indexées ({ready.length})
            </option>
            {ready.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </label>
        {turns.length > 0 && (
          <Button
            size="sm"
            variant="ghost"
            disabled={busy}
            onClick={() => {
              remember([]);
              setError("");
              input.current?.focus();
            }}
          >
            <Plus size={15} />
            Nouvelle recherche
          </Button>
        )}
      </div>
      <div className="chat-body">
        {!turns.length && !busy && (
          <div className="chat-empty">
            <span className="chat-symbol">
              <Sparkles size={29} />
            </span>
            <h2>
              {ready.length
                ? "Que souhaitez-vous explorer ?"
                : "Votre assistant attend sa première source."}
            </h2>
            <p>
              {ready.length
                ? "Posez une question sur les contenus validés de votre bibliothèque."
                : "Importez une source, puis validez son contenu pour pouvoir l’interroger."}
            </p>
            {!ready.length ? (
              <Button
                variant="outline"
                onClick={() =>
                  navigate(sources.length ? "validation" : "bibliotheque")
                }
              >
                <BookOpen size={16} />
                {sources.length
                  ? "Ouvrir la validation"
                  : "Ouvrir la bibliothèque"}
              </Button>
            ) : (
              ready.some((s) => s.example) && (
                <div className="suggestions">
                  {suggestions.map((q) => (
                    <button key={q} onClick={() => ask(q)}>
                      {q}
                      <ArrowUpRight size={15} />
                    </button>
                  ))}
                </div>
              )
            )}
          </div>
        )}
        {turns.map((t, i) => (
          <article className="turn" key={i}>
            <div className="user-message">{t.question}</div>
            <div className="answer-label">
              <span>
                <Sparkles size={15} />
              </span>
              {t.answer.mode !== "local"
                ? t.answer.model || "Réponse de Strate"
                : "Extraits correspondants"}
            </div>
            {t.answer.claims.length ? (
              t.answer.claims.map((claim, k) => (
                <p className="claim" key={k}>
                  {claim.text}{" "}
                  {claim.references.map((n) => {
                    const c = t.answer.citations.find((c) => c.number === n);
                    return (
                      c && (
                        <button
                          className="ref"
                          key={n}
                          aria-label={"Ouvrir la référence " + n}
                          onClick={() =>
                            navigate("source", c.source_id, c.position)
                          }
                        >
                          {n}
                        </button>
                      )
                    );
                  })}
                </p>
              ))
            ) : (
              <p className="claim">
                Les sources validées ne contiennent pas suffisamment
                d’informations pour répondre à cette question.
              </p>
            )}
            {!!t.answer.citations.length && (
              <div className="citations">
                <h3>
                  <ScanText size={15} />
                  Sources citées
                </h3>
                {t.answer.citations.map((c) => (
                  <button
                    key={c.number}
                    onClick={() => navigate("source", c.source_id, c.position)}
                  >
                    <b>{c.number}</b>
                    <span>
                      {c.name}
                      <small>{c.locator}</small>
                    </span>
                    <ArrowUpRight size={15} />
                  </button>
                ))}
              </div>
            )}
          </article>
        ))}
        {busy && (
          <>
            <div className="user-message">{pending}</div>
            <p className="waiting">
              <LoaderCircle className="spin" size={17} />
              Recherche dans les sources validées…
            </p>
          </>
        )}
        <div ref={last} />
      </div>
      {error && (
        <p className="error-box" role="alert">
          {error}
        </p>
      )}
      <form
        className="composer"
        onSubmit={(e) => {
          e.preventDefault();
          ask();
        }}
      >
        <Textarea
          aria-label="Votre question"
          rows={2}
          ref={input}
          maxLength={4000}
          placeholder="Posez une question à vos sources…"
          value={text}
          disabled={!ready.length || busy}
          onChange={(e) => setText(e.target.value)}
          onKeyDown={(e) => {
            if (
              e.key === "Enter" &&
              !e.shiftKey &&
              !e.nativeEvent.isComposing
            ) {
              e.preventDefault();
              ask();
            }
          }}
        />
        <div>
          <small>
            {health?.mode === "local" && !health.embedding_model
              ? "Recherche textuelle locale"
              : health?.model || "Recherche hybride"}
          </small>
          <Button
            type="submit"
            size="icon"
            aria-label="Envoyer la question"
            disabled={!text.trim() || busy || !ready.length}
          >
            <ArrowUp size={18} />
          </Button>
        </div>
      </form>
    </Card>
  );
}
