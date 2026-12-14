import { createRoot } from "react-dom/client";
import "@fontsource-variable/inter/wght.css";
import "./styles/globals.css";
import "./styles/workspace.css";
import App from "./App";

createRoot(document.getElementById("root")!).render(<App />);
