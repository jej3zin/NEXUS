import { invoke } from "@tauri-apps/api/core";
import { useEffect, useRef, useState } from "react";
import { notify } from "./notifications";

type Session = { instance: string; epoch: number };

export function useAgendaReminders() {
  const [session, setSession] = useState<Session>();
  const [background,setBackground] = useState(false);
  const [recovery,setRecovery] = useState("today");

  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const generation = useRef(0);
  const tick = useRef<(() => void) | undefined>(undefined);

  useEffect(() => {
    const id = generation.current;
    void invoke<{session:Session|null;recovery:string}>("backend_agenda_reminders",{action:"status",payload:{}})
      .then(state => {
        if (generation.current === id && state.session) {
          setSession(state.session); setBackground(true); setRecovery(state.recovery);
        }
      }).catch(() => {});
    return () => { generation.current++; };
  }, []);

  async function pause() {
    if (!session || starting) return;
    setStarting(true);
    try {
      await invoke("backend_agenda_reminders", {action:"pause",payload:session});
      generation.current++;
      setSession(undefined);
      setError("");
    } catch { setError("Pausa sem confirmação. Consulte o histórico e o estado do backend."); }
    finally { setStarting(false); }
  }

  async function start() {
    const id = ++generation.current;
    setStarting(true);
    setError("");
    try {
      const observed = await invoke<Session>("backend_agenda_reminders", {action: "start", payload: {confirmed: true, background, recovery}});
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
          notify("info", "Lembrete da Agenda", due === 1 ? "Há um lembrete da Agenda." : `Há ${due} lembretes da Agenda.`, {source: "agenda"});
        }
      } catch {
        if (active && id === generation.current) {
          setSession(undefined);
          setError("Consulta interrompida. Confira o backend e o Guardian antes de reativar.");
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
  return {session, background, setBackground, recovery, setRecovery, starting, error, setError, start, pause, tick};
}

export function AgendaSessionReminders({ events, controls }: {
  events: {id:string;title:string}[];
  controls: ReturnType<typeof useAgendaReminders>;
}) {
  const {session, background, setBackground, recovery, setRecovery, starting, error, setError, start, pause, tick} = controls;
  const [history,setHistory] = useState<{event:string;day:string;zone:string;claimed_at:string}[]>();
  useEffect(() => { tick.current?.(); }, [events, tick]);

  async function loadHistory() {
    try {
      setHistory(await invoke<NonNullable<typeof history>>("backend_agenda_reminders",{action:"history",payload:{}}));
      setError("");
    } catch { setHistory(undefined); setError("Histórico indisponível."); }
  }

  return <div>
    {!session && <fieldset disabled={starting}>
      <label><input type="checkbox" checked={background} onChange={e=>setBackground(e.target.checked)}/> Registrar lembretes mesmo com a janela fechada enquanto o backend estiver ativo</label>
      <label>Ao recuperar lembretes <select value={recovery} onChange={e=>setRecovery(e.target.value)}>
        <option value="today">Somente hoje</option><option value="past_week">Incluir os sete dias anteriores</option>
      </select></label></fieldset>}
    {session ? <button disabled={starting} onClick={()=>void pause()}>Pausar avisos desta sessão</button>
      : <button disabled={starting} onClick={() => void start()}>Iniciar avisos desta sessão</button>}
    <button onClick={()=>void loadHistory()}>Consultar histórico de disparos</button>
    {history && (history.length ? <ul>{history.map(row=><li key={JSON.stringify([row.event,row.day,row.zone])}>
      {row.day} · {row.zone} · {events.find(item=>item.id===row.event)?.title ?? "Evento removido"}
    </li>)}</ul> : <p>Nenhum disparo registrado.</p>)}
    {error && <p role="status">{error}</p>}
  </div>;
}
