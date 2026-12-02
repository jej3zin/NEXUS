import { invoke } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";
import { notify } from "./notifications";

type Session = { instance: string; epoch: number };

export function AgendaSessionReminders({ events }: {events: unknown[]}) {
  const [session, setSession] = useState<Session>();
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const generation = useRef(0);
  const tick = useRef<(() => void) | undefined>(undefined);

  useEffect(() => () => { generation.current++; }, []);

  async function start() {
    const id = ++generation.current;
    setStarting(true);
    setError("");
    try {
      const observed = await invoke<Session>("backend_agenda_reminders", {action: "start", payload: {confirmed: true}});
      if (id === generation.current) setSession(observed);
    } catch {
      if (id === generation.current) setError("Não foi possível iniciar avisos. Confira o backend e o Guardian.");
    } finally {
      if (id === generation.current) setStarting(false);
    }
  }

  useEffect(() => {
    if (!session) return;
    const id = generation.current;
    let active = true;
    let querying = false;
    async function claim() {
      if (!active || querying) return;
      querying = true;
      try {
        const { due } = await invoke<{due:number}>("backend_agenda_reminders", {action: "claim", payload: session});
        if (active && id === generation.current && Number.isInteger(due) && due > 0) {
          notify("info", "Lembrete da Agenda", due === 1 ? "Há um evento para hoje." : `Há ${due} eventos para hoje.`, {source: "agenda"});
        }
      } catch {
        if (active && id === generation.current) {
          setSession(undefined);
          setError("Avisos pausados. Confira o backend e o Guardian antes de reativar.");
        }
      } finally {
        querying = false;
      }
    }
    tick.current = () => void claim();
    void claim();
    const timer = window.setInterval(tick.current, 60000);
    return () => { active = false; window.clearInterval(timer); tick.current = undefined; };
  }, [session]);
  useEffect(() => { tick.current?.(); }, [events]);

  return <div>
    {session ? <button onClick={() => { generation.current++; setSession(undefined); }}>Pausar avisos desta sessão</button>
      : <button disabled={starting} onClick={() => void start()}>Iniciar avisos desta sessão</button>}
    {error && <p role="status">{error}</p>}
  </div>;
}
