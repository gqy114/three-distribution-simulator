import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { createProductionApi } from "./domain/productionLoader";
import "./styles.css";

const productionApi = createProductionApi();

createRoot(document.getElementById("root")!).render(
  <StrictMode><App loadSimulation={productionApi.loadSimulation}
    loadPresetCatalog={productionApi.loadPresetCatalog} /></StrictMode>,
);
