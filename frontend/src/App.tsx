import { useEffect } from "react";
import { Link, Navigate, Route, Routes, useNavigate } from "react-router-dom";

import ProtectedRoute from "./components/ProtectedRoute";
import EditorDemo from "./pages/EditorDemo";
import History from "./pages/History";
import Home from "./pages/Home";
import Login from "./pages/Login";
import Record from "./pages/Record";
import Register from "./pages/Register";
import Transcript from "./pages/Transcript";
import Upload from "./pages/Upload";
import { useAuthStore } from "./store/auth";

export default function App() {
  const restore = useAuthStore((s) => s.restore);
  const status = useAuthStore((s) => s.status);
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const navigate = useNavigate();

  useEffect(() => {
    if (status === "idle") {
      void restore();
    }
  }, [status, restore]);

  async function onLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  const showNav = status === "authenticated";

  return (
    <>
      {showNav && (
        <nav
          style={{
            display: "flex",
            gap: "1rem",
            alignItems: "center",
            borderBottom: "1px solid var(--color-border)",
            paddingBottom: "0.75rem",
            marginBottom: "1.5rem",
            fontSize: "0.95rem",
          }}
        >
          <Link to="/">Home</Link>
          <Link to="/upload">Upload</Link>
          <Link to="/record">Record</Link>
          <Link to="/history">History</Link>
          <Link to="/editor-demo" style={{ color: "var(--color-warn)" }}>
            Editor Demo
          </Link>
          <span style={{ flex: 1 }} />
          <span style={{ color: "var(--color-muted)" }}>{user?.email}</span>
          <button onClick={onLogout}>Sign out</button>
        </nav>
      )}

      <Routes>
        <Route
          path="/"
          element={
            <ProtectedRoute>
              <Home />
            </ProtectedRoute>
          }
        />
        <Route
          path="/upload"
          element={
            <ProtectedRoute>
              <Upload />
            </ProtectedRoute>
          }
        />
        <Route
          path="/record"
          element={
            <ProtectedRoute>
              <Record />
            </ProtectedRoute>
          }
        />
        <Route
          path="/history"
          element={
            <ProtectedRoute>
              <History />
            </ProtectedRoute>
          }
        />
        <Route
          path="/transcripts/:id"
          element={
            <ProtectedRoute>
              <Transcript />
            </ProtectedRoute>
          }
        />
        <Route
          path="/editor-demo"
          element={
            <ProtectedRoute>
              <EditorDemo />
            </ProtectedRoute>
          }
        />
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}