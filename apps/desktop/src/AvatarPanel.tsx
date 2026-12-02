import { ProfileSoundPanel } from "./ProfileSoundPanel";
import { useState, type CSSProperties } from "react";
import { useLocalCollection } from "./localCollection";
import {
  activeProfile, AVATAR_DEFAULT, AVATAR_KEY, AVATAR_PRESETS, DEFAULT_PROFILE,
  FIGURE_CHOICES, defaultFigure, validFigure, exportAppearance, importAppearance, isNativeVoice, isProfileId, NATIVE_VOICES, notifyAvatar, profileKey, readAvatar,
  setActiveProfile, type AvatarPreferences, type AvatarPreset,
} from "./avatarPreferences";

type Profile = { id: string; name: string };

function isProfile(value: unknown): value is Profile {
  if (!value || typeof value !== "object") return false;
  const { id, name } = value as Partial<Profile>;
  return isProfileId(id) && typeof name === "string" && Boolean(name.trim()) && name.length <= 40;
}

export function AvatarPanel() {
  const { items, save, refresh, conflict, error, saving } =
    useLocalCollection("nexus.personalization.profiles.v1", 8, isProfile);
  const [profileId, setProfileId] = useState(activeProfile);
  const [name, setName] = useState("");
  const [profileError, setProfileError] = useState("");

  function switchProfile(id: string) {
    try {
      setActiveProfile(id);
    } catch {
      setProfileError("Não foi possível ativar o perfil no armazenamento local.");
      return;
    }
    setProfileError("");
    setProfileId(id);
    notifyAvatar(id, readAvatar(id));
  }

  return <section>
    <h2>Avatar do NEXUS</h2>
    <label>Perfil do Armário <select value={profileId} disabled={saving}
      onChange={event => switchProfile(event.target.value)}>
      <option value={DEFAULT_PROFILE}>Padrão</option>
      {profileId !== DEFAULT_PROFILE && !items.some(item => item.id === profileId) &&
        <option value={profileId}>Perfil indisponível</option>}
      {items.map(profile => <option key={profile.id} value={profile.id}>{profile.name}</option>)}
    </select></label>
    <p>O perfil do Armário troca a aparência e a voz. A conversa e a memória pertencem à sessão do Foundation.</p>
    <form onSubmit={async event => {
      event.preventDefault();
      const title = name.trim();
      if (!title) return;
      const profile = { id: crypto.randomUUID(), name: title };
      if (await save([...items, profile])) {
        setName("");
        switchProfile(profile.id);
      }
    }}>
      <label>Novo perfil <input maxLength={40} value={name} disabled={saving}
        onChange={event => setName(event.target.value)}/></label>
      <button disabled={saving || !name.trim() || items.length >= 8}>Criar perfil</button>
    </form>
    {conflict && <button disabled={saving} onClick={() => refresh()}>Carregar perfis atuais</button>}
    {error && <p role="alert">{error}</p>}
    {profileError && <p role="alert">{profileError}</p>}
    <ProfileSoundPanel/>
    <AvatarWardrobe key={profileId} profileId={profileId}/>
  </section>;
}

type SavedAppearance = AvatarPreferences & { id: string; name: string };

function isSavedAppearance(value: unknown): value is SavedAppearance {
  if (!value || typeof value !== "object") return false;
  const { id, name, preset, nickname, voice, figure } = value as Partial<SavedAppearance>;
  return isProfileId(id) && (figure === undefined || validFigure(figure)) &&
    typeof name === "string" && Boolean(name.trim()) && name.length <= 40 &&
    (preset === "spectral" || preset === "ana" || preset === "arthur") &&
    typeof nickname === "string" && nickname.length <= 40 && (voice === undefined || isNativeVoice(voice));
}

function AvatarWardrobe({ profileId }: { profileId: string }) {
  const [draft, setDraft] = useState(() => readAvatar(profileId));
  const { items, save, refresh, conflict, error: collectionError, saving } =
    useLocalCollection(profileKey("nexus.avatar.wardrobe.v1", profileId), 20, isSavedAppearance);
  const [transfer, setTransfer] = useState("");
  const [appearanceId, setAppearanceId] = useState("");
  const [appearanceName, setAppearanceName] = useState("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  function apply(next: AvatarPreferences) {
    setDraft(next);
    notifyAvatar(profileId, next);
    setError("");
    try {
      const key = profileKey(AVATAR_KEY, profileId);
      if (next === AVATAR_DEFAULT) window.localStorage.removeItem(key);
      else window.localStorage.setItem(key, JSON.stringify(next));
    } catch {
      setError("A preferência vale nesta sessão. O armazenamento local está indisponível.");
    }
  }

  function selectAppearance(id: string) {
    const appearance = items.find(item => item.id === id);
    setAppearanceId(id);
    setAppearanceName(appearance?.name ?? "");
    if (appearance) setDraft({ preset: appearance.preset, nickname: appearance.nickname, voice: appearance.voice, figure: appearance.figure });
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

  const figure = draft.figure ?? defaultFigure(draft.preset);
  return <div className="spectral-overview identity-studio" aria-busy={saving}>
    <div className="identity-mirror">
    {draft.preset === "spectral" ? <div className="nexus-avatar" aria-hidden="true"/> :
      <div className="wardrobe-figure" aria-hidden="true" data-outfit={figure.outfit} data-accessory={figure.accessory}
        style={{ "--height": 0.85 + figure.height * 0.075, "--shoulders": (41 + figure.build * 8) + "%",
          "--bust": (37 + figure.bust * 7) + "%", "--hips": (36 + figure.hips * 8) + "%",
          "--hair": (27 + figure.hair * 13) + "%", "--face": ["45%", "50%", "22%"][figure.face] } as CSSProperties}>
        <i className="wardrobe-hair"/><i className="wardrobe-body"/><i className="wardrobe-face"/><i className="wardrobe-accessory"/>
      </div>}
    <span>Espelho Virtual</span></div><div>
    <p><strong>Prévia do NEXUS</strong>{draft.nickname.trim() && <> · {draft.nickname.trim()}</>}</p>
    <fieldset disabled={saving}>
      <legend>Armário</legend>
      <label>Forma
        <select value={draft.preset} onChange={event => setDraft({ ...draft, preset: event.target.value as AvatarPreset, figure: undefined })}>
          {Object.entries(AVATAR_PRESETS).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
        </select>
      </label>
      {draft.preset !== "spectral" && <details><summary>Editar figura</summary>
        {(Object.keys(FIGURE_CHOICES) as (keyof typeof FIGURE_CHOICES)[]).map(key =>
          <label key={key}>{{height: "Estatura", build: "Musculatura", bust: "Busto", hips: "Quadris",
            hair: "Cabelo", face: "Rosto", outfit: "Vestuário", accessory: "Acessório"}[key]}
            <select value={figure[key]} onChange={event => setDraft({...draft, figure: {...figure, [key]: Number(event.target.value)}})}>
              {FIGURE_CHOICES[key].map((name, i) => <option key={name} value={i}>{name}</option>)}
            </select>
          </label>)}
      </details>}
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
      <button disabled={!appearanceName.trim() || (!appearanceId && items.length >= 20)} onClick={() => void saveAppearance()}>
        {appearanceId ? "Atualizar aparência salva" : "Salvar no Armário"}
      </button>
      {appearanceId && <button onClick={async () => {
        if (await save(items.filter(item => item.id !== appearanceId))) {
          selectAppearance("");
          setStatus("Aparência removida do Armário.");
        }
      }}>Remover aparência salva</button>}
      <details>
        <summary>Transferir aparência</summary>
        <label>Preferências em JSON <textarea value={transfer} maxLength={2048}
          onChange={event => setTransfer(event.target.value)} /></label>
        <button type="button" onClick={() => setTransfer(exportAppearance(draft))}>Exportar prévia</button>
        <button type="button" disabled={!transfer} onClick={() => {
          try {
            setDraft(importAppearance(transfer));
            setAppearanceId("");
            setAppearanceName("");
            setError("");
            setStatus("Prévia importada. Use Aplicar aparência para ativá-la.");
          } catch {
            setError("JSON de aparência inválido ou incompatível.");
          }
        }}>Importar na prévia</button>
      </details>
    </fieldset>
    {conflict && <button disabled={saving} onClick={() => {
      if (refresh()) selectAppearance("");
    }}>Carregar Armário atualizado</button>}
    {status && <p role="status">{status}</p>}
    {error && <p role="alert">{error}</p>}
    {collectionError && <p role="alert">{collectionError}</p>}
  </div></div>;
}
