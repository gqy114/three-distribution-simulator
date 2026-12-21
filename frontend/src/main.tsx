import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "./App";
import { DynamicClassroom } from "./DynamicClassroom";
import { createProductionApi } from "./domain/productionLoader";
import "./styles.css";

const productionApi = createProductionApi();

createRoot(document.getElementById("root")!).render(
  <StrictMode>{new URLSearchParams(location.search).get("view") !== "fixed"
    ? <DynamicClassroom /> : <App loadSimulation={productionApi.loadSimulation}
    loadPresetCatalog={productionApi.loadPresetCatalog} />}</StrictMode>,
);
