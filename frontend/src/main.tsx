import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import App from "./App";
import { configureAuth } from "./api/client";
import { useAuthStore } from "./store/auth";
import "./index.css";

// Wire the API transport to the auth store. After this, any fetch that
// gets a 401 will attempt one refresh + retry.
configureAuth(
  () => useAuthStore.getState().accessToken,
  () => useAuthStore.getState().refresh(),
);

const rootElement = document.getElementById("root");
if (!rootElement) {
  throw new Error("Root element #root not found in index.html");
}

ReactDOM.createRoot(rootElement).render(
  <React.StrictMode>
    <BrowserRouter>
      <App />
    </BrowserRouter>
  </React.StrictMode>,
);