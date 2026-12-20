import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { createProductionLoader } from "./domain/productionLoader";
import "./styles.css";

const loadSimulation = createProductionLoader();

createRoot(document.getElementById("root")!).render(
  <StrictMode><App loadSimulation={loadSimulation} /></StrictMode>,
);
