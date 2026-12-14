import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
  type FormEvent,
} from "react";
import { ArrowRight, LoaderCircle, Layers } from "lucide-react";
import { api, json, type Account } from "@/lib/workspace";
import { Input } from "./ui/input";
import { PasswordInput } from "./password-input";
import { Button } from "./ui/button";
import { ThemeSwitch } from "./theme-switch";
import { Card, CardHeader, CardDescription, CardContent } from "./ui/card";

export function Access({
  children,
}: {
  children: (account: Account) => ReactNode;
}) {
  const sessionChannel = useRef<BroadcastChannel | null>(null);
  const [account, setAccount] = useState<Account | null>();
  const [signup, setSignup] = useState(false),
    [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  useEffect(() => {
    let current = true;
    const channel = new BroadcastChannel("strate-session");
    sessionChannel.current = channel;
    function expire() {
      sessionStorage.removeItem("strate.dialogue");
      for (const key of Object.keys(sessionStorage))
        if (key.startsWith("strate.dialogue.")) sessionStorage.removeItem(key);
      setAccount(null);
      setSignup(false);
      setError("");
    }
    async function logout() {
      try {
        await api("/api/auth/logout", json({}));
        expire();
        channel.postMessage("changed");
        window.location.hash = "accueil";
      } catch (e) {
        setError((e as Error).message);
      }
    }
    function check() {
      api<Account | null>("/api/auth/me")
        .then((user) => {
          if (current) {
            setAccount(user);
            setError("");
          }
        })
        .catch((e) => {
          if (current) {
            setAccount(null);
            setError(e.message);
          }
        });
    }
    check();
    channel.onmessage = expire;
    window.addEventListener("strate-expired", expire);
    window.addEventListener("strate-logout", logout);
    window.addEventListener("pageshow", check);
    return () => {
      current = false;
      channel.close();
      window.removeEventListener("strate-expired", expire);
      window.removeEventListener("strate-logout", logout);
      window.removeEventListener("pageshow", check);
    };
  }, []);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const values = Object.fromEntries(new FormData(event.currentTarget));
      const user = await api<Account>(
        "/api/auth/" + (signup ? "register" : "login"),
        json(values),
      );
      sessionChannel.current?.postMessage("changed");
      setAccount(user);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }
  if (account === undefined)
    return (
      <div className="empty" role="status">
        Ouverture de Strate…
      </div>
    );
  if (account)
    return (
      <>
        {error && (
          <p className="error-box" role="alert">
            {error}
          </p>
        )}
        {children(account)}
      </>
    );
  return (
    <main className="grid min-h-svh place-items-center p-5">
      <div className="absolute top-3 right-3">
        <ThemeSwitch />
      </div>
      <div className="w-full max-w-sm py-8">
        <div className="mb-4 flex items-center justify-center gap-2 text-xl font-medium">
          <Layers />
          Strate
        </div>
        <Card className="gap-4">
          <CardHeader>
            <h1 className="text-lg font-semibold tracking-tight">
              {signup ? "Créer un compte" : "Connexion"}
            </h1>
            <CardDescription>
              {signup
                ? "Créez votre bibliothèque personnelle sur ce poste."
                : "Saisissez votre adresse e-mail et votre mot de passe pour accéder à votre bibliothèque."}{" "}
              <button
                className="underline underline-offset-4 hover:text-primary"
                disabled={busy}
                onClick={() => {
                  setSignup(!signup);
                  setError("");
                }}
              >
                {signup ? "Se connecter" : "Créer un compte"}
              </button>
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form
              className="grid gap-4 text-sm [&_label]:grid [&_label]:gap-2 [&_label]:font-medium [&_input]:font-normal"
              key={String(signup)}
              onSubmit={submit}
            >
              {signup && (
                <label>
                  Nom
                  <Input
                    name="name"
                    maxLength={80}
                    autoComplete="name"
                    placeholder="Votre nom"
                    required
                  />
                </label>
              )}
              <label>
                Adresse e-mail
                <Input
                  type="email"
                  name="email"
                  autoComplete="email"
                  placeholder="vous@exemple.fr"
                  required
                />
              </label>
              <div>
                <label className="mb-2" htmlFor="password">
                  Mot de passe
                </label>
                <PasswordInput
                  id="password"
                  name="password"
                  minLength={10}
                  maxLength={256}
                  autoComplete={signup ? "new-password" : "current-password"}
                  placeholder={
                    signup ? "10 caractères minimum" : "Votre mot de passe"
                  }
                  required
                />
              </div>
              {signup && (
                <details>
                  <summary className="cursor-pointer text-sm font-medium">
                    Récupérer la bibliothèque existante
                  </summary>
                  <p className="my-2 text-xs text-muted-foreground">
                    Sur le poste d’origine, ouvrez le fichier
                    data/activation.txt du projet et copiez le code à usage
                    unique.
                  </p>
                  <label>
                    Code de récupération
                    <Input
                      name="activation"
                      autoComplete="off"
                      maxLength={128}
                    />
                  </label>
                </details>
              )}
              {error && (
                <p className="error-box" role="alert">
                  {error}
                </p>
              )}
              <Button disabled={busy} type="submit">
                {signup ? "Créer mon compte" : "Se connecter"}
                {busy ? (
                  <LoaderCircle className="spin" size={17} />
                ) : (
                  <ArrowRight size={17} />
                )}
              </Button>
            </form>
          </CardContent>
        </Card>
      </div>
    </main>
  );
}
