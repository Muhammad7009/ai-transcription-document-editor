import { useEffect } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import ProtectedRoute from "./components/ProtectedRoute";
import Home from "./pages/Home";
import Login from "./pages/Login";
import Register from "./pages/Register";
import { useAuthStore } from "./store/auth";

export default function App() {
  const restore = useAuthStore((s) => s.restore);
  const status = useAuthStore((s) => s.status);

  // On first mount, try to restore a session from the refresh cookie.
  useEffect(() => {
    if (status === "idle") {
      void restore();
    }
  }, [status, restore]);

  return (
    <Routes>
      <Route
        path="/"
        element={
          <ProtectedRoute>
            <Home />
          </ProtectedRoute>
        }
      />
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}