import {useEffect,useRef,useState} from "react";
import {AVATAR_CHANGED, AVATAR_KEY, AVATAR_PRESETS} from "./avatarPreferences";
import {type ConfigurationAnchor, decodeAnchor, defaultAnchor, makeAnchor, SCALE_KEY} from "./configurationAnchor";
import {SPECTRAL_KEY} from "./spectralState";

const ANCHOR_KEY = "nexus.settings.anchor.saved.v1";

export function ConfigurationAnchorPanel({scale, onScale}: {scale: number; onScale: (scale: number) => void}) {
  const importVersion = useRef(0);
  const [candidate, setCandidate] = useState<ConfigurationAnchor>();
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [exported, setExported] = useState("");
  const [systemReduced, setSystemReduced] = useState(() => window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    const preference = window.matchMedia("(prefers-reduced-motion: reduce)");
    const change = () => setSystemReduced(preference.matches);
    preference.addEventListener("change", change);
    return () => preference.removeEventListener("change", change);
  }, []);
  let current: ConfigurationAnchor | undefined;
  try {current = makeAnchor(scale, localStorage);} catch {/* Storage is reported by the relevant operation. */}
  const suggestStatic = systemReduced && current?.spectral.motion === true;

  function save(exportFile: boolean) {
    try {
      const raw = JSON.stringify(makeAnchor(scale, localStorage), null, 2);
      if (exportFile) setExported(raw);
      else localStorage.setItem(ANCHOR_KEY, raw);
      setMessage(exportFile ? "Arquivo de preferências preparado." : "Âncora gravada neste dispositivo.");
      setError("");
    } catch {
      setError("Não foi possível acessar as preferências locais.");
    }
  }

  function open(raw: string | null) {
    try {
      if (!raw) throw new Error("Nenhuma âncora foi gravada.");
      setCandidate(decodeAnchor(raw));
      setMessage("");
      setError("");
    } catch (failure) {
      setCandidate(undefined);
      setError(failure instanceof Error ? failure.message : "Preferências indisponíveis.");
    }
  }

  function restore() {
    if (!candidate || !window.confirm("Aplicar a escala, o avatar e as preferências espectrais da âncora?")) return;
    const entries = [
      [AVATAR_KEY, JSON.stringify(candidate.avatar)],
      [SPECTRAL_KEY, JSON.stringify(candidate.spectral)],
      [SCALE_KEY, String(candidate.scale)],
    ] as const;
    const previous = new Map<string, string | null>();
    try {
      for (const [key] of entries) previous.set(key, localStorage.getItem(key));
      for (const [key, value] of entries) localStorage.setItem(key, value);
    } catch {
      try {
        for (const [key, value] of previous) value === null ? localStorage.removeItem(key) : localStorage.setItem(key, value);
      } catch {
        setError("A restauração falhou e o armazenamento local não confirmou a reversão.");
        return;
      }
      setError("A restauração falhou. As preferências anteriores foram recuperadas.");
      return;
    }
    onScale(candidate.scale);
    window.dispatchEvent(new CustomEvent(AVATAR_CHANGED, {detail: candidate.avatar.preset}));
    window.dispatchEvent(new CustomEvent("nexus:spectral-preferences", {detail: {motion: candidate.spectral.motion}}));
    setCandidate(undefined);
    setError("");
    setMessage("Preferências da âncora aplicadas.");
  }

  async function importFile(file: File) {
    const version = ++importVersion.current;
    if (file.size > 8192) {
      setCandidate(undefined);
      setError("Arquivo de preferências excede 8 KiB.");
      return;
    }
    try {
      const raw = await file.text();
      if (version === importVersion.current) open(raw);
    } catch {
      if (version === importVersion.current) {
        setCandidate(undefined);
        setError("Não foi possível ler o arquivo.");
      }
    }
  }

  return <section>
    <h2>Âncora de Configuração</h2>
    {suggestStatic && current && <div className="timeline-record">
      <h3>Ponto de Equilíbrio</h3>
      <p>O sistema solicita movimento reduzido. O NEXUS respeita esse sinal no computador atual.</p>
      <p>Grave o modo estático na âncora para preservá-lo em outros ambientes. As animações opcionais ficarão desligadas até que você as reative.</p>
      <button type="button" onClick={() => {
        importVersion.current++;
        setCandidate({...current, spectral: {...current.spectral, motion: false, ambientMotion: false}});
        setMessage("");
        setError("");
      }}>Revisar modo estático</button>
    </div>}
    <p>Escala da interface, avatar e preferências espectrais.</p>
    <button type="button" onClick={() => save(false)}>Gravar âncora</button>
    <button type="button" onClick={() => {
      try {importVersion.current++; open(localStorage.getItem(ANCHOR_KEY));}
      catch {setError("Armazenamento local indisponível.");}
    }}>Revisar âncora gravada</button>
    <button type="button" onClick={() => save(true)}>Preparar exportação</button>
    <button type="button" onClick={() => {setCandidate(defaultAnchor()); setMessage(""); setError("");}}>Revisar padrões</button>
    {exported && <p><a href={`data:application/json;charset=utf-8,${encodeURIComponent(exported)}`}
      download="nexus-configuracao.json">Baixar preferências</a></p>}
    <label>Importar preferências <input type="file" accept=".json,application/json" onChange={event => {
      const file = event.target.files?.[0];
      event.target.value = "";
      if (file) void importFile(file);
    }}/></label>
    {candidate && <div className="timeline-record">
      <p>Escala {candidate.scale}% · {AVATAR_PRESETS[candidate.avatar.preset]} · {candidate.spectral.environment}
        {" · "}Movimento {candidate.spectral.motion ? "ativo" : "reduzido"}</p>
      <button type="button" onClick={restore}>Aplicar preferências</button>
      <button type="button" onClick={() => setCandidate(undefined)}>Descartar prévia</button>
    </div>}
    {message && <p role="status">{message}</p>}
    {error && <p role="alert">{error}</p>}
  </section>;
}
