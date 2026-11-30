import { useState } from "react";
import { useLocalCollection } from "./localCollection";
import { AVATAR_CHANGED, AVATAR_DEFAULT, AVATAR_KEY, AVATAR_PRESETS, decodeAvatar, isNativeVoice, NATIVE_VOICES, type AvatarPreferences, type AvatarPreset } from "./avatarPreferences";

function storedAvatar(): AvatarPreferences {
  try {
    return decodeAvatar(window.localStorage.getItem(AVATAR_KEY));
  } catch {
    return AVATAR_DEFAULT;
  }
}

type SavedAppearance = AvatarPreferences & { id: string; name: string };

function isSavedAppearance(value: unknown): value is SavedAppearance {
  if (!value || typeof value !== "object") return false;
  const { id, name, preset, nickname, voice } = value as Partial<SavedAppearance>;
  return typeof id === "string" && id.length === 36 &&
    typeof name === "string" && Boolean(name.trim()) && name.length <= 40 &&
    (preset === "spectral" || preset === "ana" || preset === "arthur") &&
    typeof nickname === "string" && nickname.length <= 40 && (voice === undefined || isNativeVoice(voice));
}

export function AvatarPanel() {
  const [draft, setDraft] = useState(storedAvatar);
  const { items, save, refresh, conflict, error: collectionError, saving } =
    useLocalCollection("nexus.avatar.wardrobe.v1", 20, isSavedAppearance);
  const [appearanceId, setAppearanceId] = useState("");
  const [appearanceName, setAppearanceName] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  function apply(next: AvatarPreferences) {
    setDraft(next);
    window.dispatchEvent(new CustomEvent(AVATAR_CHANGED, { detail: next }));
    setError("");
    try {
      if (next === AVATAR_DEFAULT) window.localStorage.removeItem(AVATAR_KEY);
      else window.localStorage.setItem(AVATAR_KEY, JSON.stringify(next));
    } catch {
      setError("A preferência vale nesta sessão. O armazenamento local está indisponível.");
    }
  }

  function selectAppearance(id: string) {
    const appearance = items.find(item => item.id === id);
    setAppearanceId(id);
    setAppearanceName(appearance?.name ?? "");
    if (appearance) setDraft({ preset: appearance.preset, nickname: appearance.nickname, voice: appearance.voice });
    setStatus("");
  }

  async function saveAppearance() {
    const name = appearanceName.trim();
    if (!name) return;
    const item = { id: appearanceId || crypto.randomUUID(), name, ...draft };
    const next = appearanceId ? items.map(previous => previous.id === appearanceId ? item : previous) : [...items, item];
    if (await save(next)) {
      setAppearanceId(item.id);
      setAppearanceName(item.name);
      setStatus("Aparência salva no Armário.");
    }
  }

  return <section aria-busy={saving}>
    <h2>Avatar do NEXUS</h2>
    <div className={`nexus-avatar nexus-avatar--${draft.preset}`} aria-hidden="true" />
    <p><strong>Prévia do NEXUS</strong>{draft.nickname.trim() && <> · {draft.nickname.trim()}</>}</p>
    <fieldset disabled={saving}>
      <legend>Armário</legend>
      <label>Forma
        <select value={draft.preset} onChange={event => setDraft({ ...draft, preset: event.target.value as AvatarPreset })}>
          {Object.entries(AVATAR_PRESETS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      <label>Apelido do avatar
        <input value={draft.nickname} maxLength={40} onChange={event => setDraft({ ...draft, nickname: event.target.value })}/>
      </label>
      <label>Voz da aparência <select value={draft.voice ?? ""} onChange={event => {
        const voice = event.target.value;
        setDraft({ ...draft, voice: isNativeVoice(voice) ? voice : undefined });
      }}>
        <option value="">Usar a preferência de voz do chat</option>
        {Object.entries(NATIVE_VOICES).map(([id, label]) => <option key={id} value={id}>{label} · eSpeak NG</option>)}
      </select></label>
      <button onClick={() => apply(draft)}>Aplicar aparência</button>
      <button onClick={() => {
        apply(AVATAR_DEFAULT);
        setAppearanceId("");
        setAppearanceName("");
        setStatus("");
      }}>Restaurar avatar padrão</button>
      <label>Aparência salva <select value={appearanceId} onChange={event => selectAppearance(event.target.value)}>
        <option value="">Nova aparência</option>
        {items.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
      </select></label>
      <label>Nome no Armário <input value={appearanceName} maxLength={40}
        onChange={event => setAppearanceName(event.target.value)}/></label>
      <button disabled={!appearanceName.trim()} onClick={() => void saveAppearance()}>
        {appearanceId ? "Atualizar aparência salva" : "Salvar no Armário"}
      </button>
      {appearanceId && <button onClick={async () => {
        if (await save(items.filter(item => item.id !== appearanceId))) {
          selectAppearance("");
          setStatus("Aparência removida do Armário.");
        }
      }}>Remover aparência salva</button>}
    </fieldset>
    {conflict && <button disabled={saving} onClick={() => {
      if (refresh()) selectAppearance("");
    }}>Carregar Armário atualizado</button>}
    {status && <p role="status">{status}</p>}
    {error && <p role="alert">{error}</p>}
    {collectionError && <p role="alert">{collectionError}</p>}
  </section>;
}
