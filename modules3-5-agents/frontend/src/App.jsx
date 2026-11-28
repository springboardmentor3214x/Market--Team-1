import { useEffect, useState } from "react";
import { api } from "./api";
import Auth from "./Auth.jsx";
import Workspace from "./Workspace.jsx";

export default function App() {
  const [token, setToken] = useState(() => localStorage.getItem("token"));
  const [user, setUser] = useState(null);

  const logout = () => { localStorage.removeItem("token"); setToken(null); setUser(null); };

  useEffect(() => {
    if (!token) return;
    api("/auth/me", { token }).then(setUser).catch(logout); // expired/invalid token -> back to login
  }, [token]);

  if (!token) return <Auth onToken={(t) => { localStorage.setItem("token", t); setToken(t); }} />;
  if (!user) return <p className="boot">Loading your workspace…</p>;
  return <Workspace token={token} user={user} setUser={setUser} onLogout={logout} />;
}
