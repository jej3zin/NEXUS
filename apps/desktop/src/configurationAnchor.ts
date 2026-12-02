import {AVATAR_DEFAULT, AVATAR_KEY, decodeAvatar, type AvatarPreferences} from "./avatarPreferences";
import {defaults, parsePreferences, SPECTRAL_KEY, type SpectralPreferences} from "./spectralState";

export const SCALE_KEY = "nexus-ui-scale";
export type ConfigurationAnchor = {
  schema: "nexus.settings.anchor.v1";
  scale: number;
  avatar: AvatarPreferences;
  spectral: SpectralPreferences;
};

export function validScale(value: unknown): value is number {
  return typeof value === "number" && value >= 80 && value <= 130 && value % 5 === 0;
}

export function makeAnchor(scale: number, store: Pick<Storage, "getItem">): ConfigurationAnchor {
  return {
    schema: "nexus.settings.anchor.v1", scale,
    avatar: decodeAvatar(store.getItem(AVATAR_KEY)),
    spectral: parsePreferences(store.getItem(SPECTRAL_KEY)),
  };
}

export function decodeAnchor(raw: string): ConfigurationAnchor {
  if (raw.length > 8192) throw new Error("Arquivo de preferências muito grande.");
  const value = JSON.parse(raw);
  if (!value || value.schema !== "nexus.settings.anchor.v1" || !validScale(value.scale)
    || !value.avatar || typeof value.avatar !== "object" || !value.spectral || typeof value.spectral !== "object"
    || decodeAvatar(JSON.stringify(value.avatar)) === AVATAR_DEFAULT) {
    throw new Error("Arquivo de preferências incompatível.");
  }
  const spectral = parsePreferences(JSON.stringify(value.spectral));
  if (Object.entries(spectral).some(([key, entry]) => value.spectral[key] !== entry)) {
    throw new Error("Preferências espectrais fora dos limites.");
  }
  return {schema: value.schema, scale: value.scale, avatar: decodeAvatar(JSON.stringify(value.avatar)), spectral};
}

export function defaultAnchor(): ConfigurationAnchor {
  return {schema: "nexus.settings.anchor.v1", scale: 100, avatar: {...AVATAR_DEFAULT}, spectral: {...defaults}};
}
