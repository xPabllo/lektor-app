import { useEffect, useState } from "react";
import { api, type Health } from "./api/client";
import { Header } from "./components/Header";
export default function App() {
  const [health, setHealth] = useState<Health>();
  const [error, setError] = useState("");
  useEffect(() => {
    api<Health>("/health")
      .then(setHealth)
      .catch((e) => setError(e.message));
  }, []);
  return (
    <>
      <Header health={health} />
      <main>
        <h1>Wgraj audio</h1>
        {(error || health?.message) && (
          <p role="alert">{error || health?.message}</p>
        )}
      </main>
    </>
  );
}
