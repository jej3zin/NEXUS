import {useEffect,useState} from "react";
import {AVATAR_CHANGED, AVATAR_DEFAULT, AVATAR_KEY, AVATAR_PRESETS, decodeAvatar, type AvatarPreferences, type AvatarPreset} from "./avatarPreferences";

import {activePresence, parsePreferences, presenceProfiles, SPECTRAL_KEY} from "./spectralState";

const WARDROBE_KEY = "nexus.avatar.wardrobe.v1";
const MAX_COMBINATIONS = 12;

function storedAvatar(): AvatarPreferences {
  try {
    return decodeAvatar(window.localStorage.getItem(AVATAR_KEY));
  } catch {
    return AVATAR_DEFAULT;
  }
}

function readWardrobe(): AvatarPreferences[] {
  try {
    const stored: unknown = JSON.parse(localStorage.getItem(WARDROBE_KEY) ?? "[]");
    if (!Array.isArray(stored)) return [];
    return stored.slice(0, MAX_COMBINATIONS)
      .map(entry => decodeAvatar(JSON.stringify(entry ?? null)))
      .filter(entry => entry !== AVATAR_DEFAULT);
  } catch {
    return [];
  }
}

function readSpectral() {
  try { return parsePreferences(localStorage.getItem(SPECTRAL_KEY)); }
  catch { return parsePreferences(null); }
}

export function AvatarPanel() {
  const [applied, setApplied] = useState(storedAvatar);
  const [draft, setDraft] = useState(applied);
  const [wardrobe, setWardrobe] = useState(readWardrobe);
  const [error, setError] = useState("");
  const [presence, setPresence] = useState(() => readSpectral());
  useEffect(() => {
    const onAvatarChange = () => {const next = storedAvatar(); setApplied(next); setDraft(next);};
    const onPresenceChange = () => setPresence(readSpectral());
    window.addEventListener(AVATAR_CHANGED, onAvatarChange);
    window.addEventListener("nexus:spectral-preferences", onPresenceChange);
    return () => {
      window.removeEventListener(AVATAR_CHANGED, onAvatarChange);
      window.removeEventListener("nexus:spectral-preferences", onPresenceChange);
    };
  }, []);

  const changed = applied.preset !== draft.preset || applied.nickname !== draft.nickname;
  const backup = encodeURIComponent(JSON.stringify({schema: "nexus.avatar.studio.v1", avatar: applied, wardrobe}, null, 2));

  function apply(next: AvatarPreferences) {
    try {
      if (next === AVATAR_DEFAULT) window.localStorage.removeItem(AVATAR_KEY);
      else window.localStorage.setItem(AVATAR_KEY, JSON.stringify(next));
      setApplied(next);
      setDraft(next);
      window.dispatchEvent(new CustomEvent(AVATAR_CHANGED, {detail: next.preset}));
      setError("");
    } catch {
      setError("Não foi possível salvar o avatar. A configuração ativa foi preservada.");
    }
  }

  function saveWardrobe(next: AvatarPreferences[]) {
    try {
      localStorage.setItem(WARDROBE_KEY, JSON.stringify(next));
      setWardrobe(next);
      setError("");
    } catch {
      setError("Não foi possível salvar o armário.");
    }
  }

  return <>
    <section className="spectral-overview identity-studio">
      <div className="identity-mirror">
        <div className={`nexus-avatar nexus-avatar--${draft.preset}`} aria-hidden="true"/>
        <span>Espelho Virtual</span>
      </div>
      <div>
        <h2>Avatar do NEXUS</h2>
        <p>Ativo · {AVATAR_PRESETS[applied.preset]}{applied.nickname.trim() && <> · {applied.nickname.trim()}</>}</p>
        <label>Forma
          <select value={draft.preset} onChange={event => setDraft({...draft, preset: event.target.value as AvatarPreset})}>
            {Object.entries(AVATAR_PRESETS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
          </select>
        </label>
        <label>Apelido do avatar
          <input value={draft.nickname} maxLength={40} onChange={event => setDraft({...draft, nickname: event.target.value})}/>
        </label>
        <button type="button" disabled={!changed} onClick={() => apply(draft)}>Aplicar prévia</button>
        <button type="button" disabled={!changed} onClick={() => setDraft(applied)}>Descartar prévia</button>
        <button type="button" onClick={() => apply(AVATAR_DEFAULT)}>Restaurar avatar padrão</button>
        {error && <p role="alert">{error}</p>}
      </div>
    </section>
    <section>
      <h2>Perfis de Presença</h2>
      <p>Perfil ativo · {activePresence(presence) ?? "Personalizado"}</p>
      <div className="timeline-toolbar" role="group" aria-label="Perfis de presença">
        {Object.values(presenceProfiles).map(profile => <button key={profile.label} type="button"
          aria-pressed={activePresence(presence) === profile.label}
          onClick={() => {
            const next = {...readSpectral(), brightness: profile.brightness, speed: profile.speed};
            try {
              localStorage.setItem(SPECTRAL_KEY, JSON.stringify(next));
              setPresence(next);
              setError("");
              window.dispatchEvent(new CustomEvent("nexus:spectral-preferences", {detail: {motion: next.motion}}));
            } catch {
              setError("Não foi possível aplicar o perfil de presença.");
            }
          }}>{profile.label}</button>)}
      </div>
      <p>Os perfis ajustam luminosidade e velocidade. A preferência de redução de movimento continua em vigor.</p>
    </section>
    <section>
      <h2>Armário Pessoal</h2>
      <button type="button" disabled={wardrobe.length >= MAX_COMBINATIONS || wardrobe.some(
        item => item.preset === draft.preset && item.nickname === draft.nickname)}
      onClick={() => saveWardrobe([...wardrobe, draft])}>Salvar prévia no armário</button>
      <a href={`data:application/json;charset=utf-8,${backup}`} download="nexus-estudio.json">Exportar configurações</a>
      {!wardrobe.length && <p>Nenhuma combinação salva.</p>}
      <ul>{wardrobe.map((item, index) => {
        const label = item.nickname.trim() || AVATAR_PRESETS[item.preset];
        return <li key={JSON.stringify(item)}>
          <button type="button" onClick={() => setDraft(item)}>Prévia · {label}</button>
          <button type="button" aria-label={`Remover combinação ${label}`}
            onClick={() => saveWardrobe(wardrobe.filter((_, at) => at !== index))}>Remover</button>
        </li>;
      })}</ul>
    </section>
  </>;
}
