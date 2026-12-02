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
export type AvatarPreferences = { preset: AvatarPreset; nickname: string; voice?: NativeVoice };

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
    return isNativeVoice(voice) ? { preset, nickname, voice } : { preset, nickname };
  } catch {
    return AVATAR_DEFAULT;
  }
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
