import { useEffect, useState } from "react";
import { Moon, Sun } from "lucide-react";
import { Button } from "./ui/button";

export function ThemeSwitch() {
  const [dark, setDark] = useState(false);
  useEffect(() => {
    const saved = localStorage.getItem("strate.theme") === "dark";
    setDark(saved);
    document.documentElement.classList.toggle("dark", saved);
  }, []);
  return (
    <Button
      type="button"
      variant="ghost"
      size="icon"
      aria-label={dark ? "Mode clair" : "Mode sombre"}
      onClick={() => {
        document.documentElement.classList.toggle("dark", !dark);
        localStorage.setItem("strate.theme", dark ? "light" : "dark");
        setDark(!dark);
      }}
    >
      {dark ? <Sun /> : <Moon />}
    </Button>
  );
}
