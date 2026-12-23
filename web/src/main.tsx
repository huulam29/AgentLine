import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import "@xyflow/react/dist/style.css";
import "./styles.css";
import "./styles/touch.css";
import { App } from "./App";
import { takeTokenFromUrl } from "./api";
import { followSystemTheme } from "./lib/theme";

followSystemTheme(); // light or dark, as the system is set
takeTokenFromUrl(); // the sign-in address `agentline serve` prints ends in #token=...

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
