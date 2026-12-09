export const AVATAR_CHANGED = "nexus-avatar-changed";
export const AVATAR_KEY = "nexus.avatar.v1";
export const AVATAR_DEFAULT = { preset: "spectral", nickname: "" } as const;
export const AVATAR_PRESETS = { spectral: "Espectral", ana: "Ana", arthur: "Arthur" } as const;

export type AvatarPreset = keyof typeof AVATAR_PRESETS;
export const NATIVE_VOICES = {
  "pt-BR": "Português (Brasil)",
  "en-US": "Inglês (Estados Unidos)",
  "es": "Espanhol",
  "pt-BR+f3": "Português (Brasil) · Ana",
  "pt-BR+m3": "Português (Brasil) · Arthur",
} as const;

export type NativeVoice = keyof typeof NATIVE_VOICES;
export const FIGURE_CHOICES = {
  height: ["Baixa", "Média", "Alta"],
  build: ["Leve", "Média", "Musculosa"],
  bust: ["Menor", "Médio", "Maior"],
  hips: ["Menor", "Médio", "Maior"],
  hair: ["Curto", "Médio", "Longo"],
  face: ["Oval", "Arredondado", "Angular"],
  outfit: ["Túnica", "Jaqueta", "Manto"],
  accessory: ["Sem acessório", "Coroa", "Colar"],
} as const;
export type Figure = { [K in keyof typeof FIGURE_CHOICES]: number };
export function defaultFigure(preset: AvatarPreset): Figure {
  return { height: 1, build: preset === "arthur" ? 2 : 1, bust: preset === "ana" ? 2 : 1,
    hips: preset === "ana" ? 2 : 1, hair: preset === "ana" ? 2 : 0, face: 0, outfit: 0, accessory: 0 };
}
export function validFigure(value: unknown): value is Figure {
  if (!value || typeof value !== "object") return false;
  const fields = Object.entries(value);
  return fields.length === Object.keys(FIGURE_CHOICES).length && fields.every(([k, v]) =>
    Object.hasOwn(FIGURE_CHOICES, k) && Number.isInteger(v) && v >= 0 && v <= 2);
}
export type AvatarPreferences = { figure?: Figure; preset: AvatarPreset; nickname: string; voice?: NativeVoice };

export function isNativeVoice(value: unknown): value is NativeVoice {
  return typeof value === "string" && Object.hasOwn(NATIVE_VOICES, value);
}

export function decodeAvatar(raw: string | null): AvatarPreferences {
  if (!raw) return AVATAR_DEFAULT;
  try {
    const value: unknown = JSON.parse(raw);
    if (!value || typeof value !== "object" || !("preset" in value) || !("nickname" in value)) {
      return AVATAR_DEFAULT;
    }
    const { preset, nickname } = value;
    if (preset !== "spectral" && preset !== "ana" && preset !== "arthur") return AVATAR_DEFAULT;
    if (typeof nickname !== "string" || nickname.length > 40) return AVATAR_DEFAULT;
    const voice = "voice" in value ? value.voice : undefined;
    const figure = "figure" in value && validFigure(value.figure) ? value.figure : undefined;
    return { preset, nickname, ...(isNativeVoice(voice) && { voice }), ...(figure && { figure }) };
  } catch {
    return AVATAR_DEFAULT;
  }
}

export function exportAppearance(avatar: AvatarPreferences): string {
  const { preset, nickname, voice, figure } = avatar;
  return JSON.stringify({ version: 1, preset, nickname, voice, figure }, null, 2);
}

export function importAppearance(raw: string): AvatarPreferences {
  if (raw.length > 2048) throw Error("Aparência muito grande.");
  const data = JSON.parse(raw);
  if (!data || data.version !== 1 || typeof data.preset !== "string" || !Object.hasOwn(AVATAR_PRESETS, data.preset) || typeof data.nickname !== "string" || data.nickname.length > 40 ||
      (data.voice !== undefined && !isNativeVoice(data.voice)) ||
      (data.figure !== undefined && !validFigure(data.figure)) ||
      Object.keys(data).some(key => !["version", "preset", "nickname", "voice", "figure"].includes(key))) {
    throw Error("Formato de aparência inválido.");
  }
  return { preset: data.preset, nickname: data.nickname, voice: data.voice, ...(data.figure && { figure: data.figure }) };
}

export const DEFAULT_PROFILE = "default";
const ACTIVE_PROFILE_KEY = "nexus.personalization.active.v1";
const profileIdPattern = /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/;

export function isProfileId(value: unknown): value is string {
  return typeof value === "string" && profileIdPattern.test(value);
}

export function activeProfile() {
  try {
    const id = window.localStorage.getItem(ACTIVE_PROFILE_KEY);
    return isProfileId(id) ? id : DEFAULT_PROFILE;
  } catch {
    return DEFAULT_PROFILE;
  }
}

export function setActiveProfile(profileId: string) {
  if (profileId === DEFAULT_PROFILE) window.localStorage.removeItem(ACTIVE_PROFILE_KEY);
  else window.localStorage.setItem(ACTIVE_PROFILE_KEY, profileId);
}

export function profileKey(key: string, profileId: string) {
  return profileId === DEFAULT_PROFILE ? key : `${key}.profile.${profileId}`;
}

export function readAvatar(profileId: string): AvatarPreferences {
  try {
    return decodeAvatar(window.localStorage.getItem(profileKey(AVATAR_KEY, profileId)));
  } catch {
    return AVATAR_DEFAULT;
  }
}

export type AvatarContext = { profileId: string; avatar: AvatarPreferences };

export function notifyAvatar(profileId: string, avatar: AvatarPreferences) {
  window.dispatchEvent(new CustomEvent<AvatarContext>(AVATAR_CHANGED, { detail: { profileId, avatar } }));
}

export function appearanceVoice(): NativeVoice {
  const avatar = readAvatar(activeProfile());
  return avatar.voice ?? (avatar.preset === "ana" ? "pt-BR+f3" : avatar.preset === "arthur" ? "pt-BR+m3" : "pt-BR");
}

/** Spoken conversation always uses pt-BR, without overwriting study/preview preferences. */
export function conversationVoice(avatar: AvatarPreferences = readAvatar(activeProfile())): NativeVoice {
  const voice = avatar.voice;
  if (voice === "pt-BR" || voice === "pt-BR+f3" || voice === "pt-BR+m3") return voice;
  return avatar.preset === "ana" ? "pt-BR+f3" : avatar.preset === "arthur" ? "pt-BR+m3" : "pt-BR";
}
