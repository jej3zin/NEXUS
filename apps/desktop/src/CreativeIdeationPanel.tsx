import { invoke } from "@tauri-apps/api/core";
import { useState } from "react";

type Worksheet = {
  goal: string;
  constraints: string[];
  perspectives: { id: string; title: string; question: string; review: string }[];
};

export function CreativeIdeationPanel() {
  const [goal, setGoal] = useState("");
  const [constraintLines, setConstraintLines] = useState("");
  const [result, setResult] = useState<Worksheet | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const constraints = constraintLines.split("\n").map(line => line.trim()).filter(Boolean);
  const validConstraints = constraints.length <= 5 && constraints.every(line => line.length <= 200);

  async function generate() {
    setBusy(true);
    setResult(null);
    setError("");
    try {
      const worksheet = await invoke<Worksheet>("backend_cognition", {
        action: "ideation",
        item: "",
        payload: { goal, constraints },
      });
      setResult(worksheet);
    } catch {
      setError("Roteiro indisponível. Confira a entrada e o Guardian.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h2>Roteiro de ideias</h2>
      <label>Objetivo <input value={goal} maxLength={500} disabled={busy} onChange={event => setGoal(event.target.value)}/></label>
      <label>Restrições (até cinco linhas, 200 caracteres por linha)
        <textarea value={constraintLines} maxLength={1004} disabled={busy} onChange={event => setConstraintLines(event.target.value)}/>
      </label>
      <button disabled={busy || !goal.trim() || !validConstraints} onClick={() => void generate()}>
        {busy ? "Preparando…" : "Preparar roteiro"}
      </button>
      {error && <p role="alert">{error}</p>}
      {result && (
        <>
          <h3>{result.goal}</h3>
          {result.constraints.length > 0 && <ul>{result.constraints.map((item, index) => <li key={index}>{item}</li>)}</ul>}
          {result.perspectives.map(perspective => (
            <article key={perspective.id}>
              <h4>{perspective.title}</h4>
              <p>{perspective.question}</p>
              <p>{perspective.review}</p>
            </article>
          ))}
        </>
      )}
    </section>
  );
}
