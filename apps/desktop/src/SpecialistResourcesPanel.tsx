import {useRef, useState} from "react";
import {invoke} from "@tauri-apps/api/core";

type Specialist = {name: string; description: string; effective: boolean; implemented: boolean};
type Snapshot = {areas: {agents: Specialist[]}[]; running: {id: string; agent: string; state: string}[]};
type Profile = {
  profile: {minimum_available_ram_mib: number};
};

export function SpecialistResourcesPanel({onAgents}: {onAgents: () => void}) {
  const [catalog, setCatalog] = useState<Snapshot>();
  const [selected, setSelected] = useState<Specialist>();
  const [profile, setProfile] = useState<Profile>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);

  async function read(agent?: Specialist) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setError("");
    setSelected(agent);
    setProfile(undefined);
    try {
      if (agent) {
        setProfile(await invoke<Profile>("backend_agent_profile", {agent: agent.name, payload: null}));
      } else {
        setCatalog(await invoke<Snapshot>("backend_agent_controls", {kind: "", name: "", enabled: null}));
      }
    } catch {
      setError("Não foi possível consultar os limites do especialista.");
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return <section>
    <h2>Corrente Vital</h2>
    <p>Limites configurados e tarefas registradas. O consumo por especialista não é medido nesta instalação.</p>
    <button disabled={busy} type="button" onClick={() => void read()}>Consultar especialistas</button>
    {catalog && <ul>{catalog.areas.flatMap(area => area.agents).filter(agent => agent.implemented).map(agent =>
      <li key={agent.name}><button type="button" disabled={busy} aria-pressed={selected?.name === agent.name}
        onClick={() => void read(agent)}>{agent.name} · {agent.effective ? "Habilitado" : "Desabilitado"}</button></li>)}</ul>}
    {selected && profile && <article>
      <h3>{selected.name}</h3>
      <dl className="spectral-metrics">
        <div><dt>RAM disponível mínima</dt><dd>{profile.profile.minimum_available_ram_mib} MiB</dd></div>
        <div><dt>Tarefas em execução no último registro</dt><dd>{
          catalog?.running.filter(task => task.agent === selected.name && task.state === "running").length ?? 0
        }</dd></div>
      </dl>
      <button type="button" onClick={onAgents}>Abrir perfis na Constelação</button>
    </article>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
