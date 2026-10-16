import { useNavigate } from "react-router-dom";

import { useAuthStore } from "../store/auth";

export default function Home() {
  const user = useAuthStore((s) => s.user);
  const logout = useAuthStore((s) => s.logout);
  const navigate = useNavigate();

  async function onLogout() {
    await logout();
    navigate("/login", { replace: true });
  }

  return (
    <main>
      <h1>AI Transcription &amp; Document Editor</h1>
      <p>
        Signed in as <strong>{user?.email}</strong>.
      </p>
      <p style={{ color: "var(--color-muted)", fontSize: "0.9rem" }}>
        The transcription and editing features arrive in later phases.
      </p>
      <button onClick={onLogout}>Sign out</button>
    </main>
  );
}