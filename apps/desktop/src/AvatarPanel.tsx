import { useState } from "react";
import { AVATAR_CHANGED, AVATAR_DEFAULT, AVATAR_KEY, AVATAR_PRESETS, decodeAvatar, type AvatarPreferences, type AvatarPreset } from "./avatarPreferences";

function storedAvatar(): AvatarPreferences {
  try {
    return decodeAvatar(window.localStorage.getItem(AVATAR_KEY));
  } catch {
    return AVATAR_DEFAULT;
  }
}

export function AvatarPanel() {
  const [avatar, setAvatar] = useState(storedAvatar);
  const [error, setError] = useState("");
  function apply(next: AvatarPreferences) {
    setAvatar(next);
    window.dispatchEvent(new CustomEvent(AVATAR_CHANGED, { detail: next.preset }));
    setError("");
    try {
      if (next === AVATAR_DEFAULT) window.localStorage.removeItem(AVATAR_KEY);
      else window.localStorage.setItem(AVATAR_KEY, JSON.stringify(next));
    } catch {
      setError("A preferência vale nesta sessão. O armazenamento local está indisponível.");
    }
  }

  return (
    <section className="spectral-overview identity-studio">
      <div className="identity-mirror">
        <div className={`nexus-avatar nexus-avatar--${avatar.preset}`} aria-hidden="true" />
        <span>Espelho Virtual</span>
      </div>
      <div>
      <h2>Avatar do NEXUS</h2>
      <p><strong>NEXUS</strong>{avatar.nickname.trim() && <> · {avatar.nickname.trim()}</>}</p>
      <label>Forma
        <select value={avatar.preset} onChange={event => apply({ ...avatar, preset: event.target.value as AvatarPreset })}>
          {Object.entries(AVATAR_PRESETS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <label>Apelido do avatar
        <input value={avatar.nickname} maxLength={40} onChange={event => apply({ ...avatar, nickname: event.target.value })}/>
      </label>
      <button onClick={() => apply(AVATAR_DEFAULT)}>Restaurar avatar padrão</button>
      {error && <p role="alert">{error}</p>}
      </div>
    </section>
  );
}
