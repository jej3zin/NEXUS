export function isExchange(value: unknown): value is Exchange {
  if (!value || typeof value !== "object" || Array.isArray(value)) return false;
  const { version, id, kind, title, text, author } = value as Partial<Exchange>;
  return Object.keys(value).length === 6 && version === 1 &&
    typeof id === "string" && /^[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$/.test(id) &&
    (kind === "proposta" || kind === "resultado") &&
    typeof title === "string" && title.trim().length > 0 && title.length <= 100 &&
    typeof author === "string" && author.trim().length > 0 && author.length <= 80 &&
    typeof text === "string" && text.trim().length > 0 && text.length <= 4000;
}


export type Exchange = {
  version: 1;
  id: string;
  kind: "proposta" | "resultado";
  title: string;
  text: string;
  author: string;
};

const format = "nexus-signed-exchange-v1";
const curve = { name: "ECDSA", namedCurve: "P-256" };
const algorithm = { name: "ECDSA", hash: "SHA-256" };

type SignedExchange = {
  format: typeof format;
  exchange: Exchange;
  publicKey: string;
  signature: string;
};

function canonical(exchange: Exchange) {
  return new TextEncoder().encode(JSON.stringify([
    format, exchange.version, exchange.id, exchange.kind, exchange.title, exchange.author, exchange.text,
  ]));
}

function hex(bytes: ArrayBuffer) {
  return Array.from(new Uint8Array(bytes), byte => byte.toString(16).padStart(2, "0")).join("");
}

function unhex(value: string, length: number) {
  if (value.length !== length * 2 || !/^[0-9a-f]+$/.test(value)) throw new Error("Assinatura inválida.");
  const bytes = new Uint8Array(length);
  for (let index = 0; index < length; index++) {
    bytes[index] = Number.parseInt(value.slice(index * 2, index * 2 + 2), 16);
  }
  return bytes;
}

let sessionKeys: Promise<CryptoKeyPair> | undefined;

export async function signExchange(exchange: Exchange) {
  if (!isExchange(exchange)) {
    throw new Error("Invalid exchange");
  }
  sessionKeys ??= crypto.subtle.generateKey(curve, false, ["sign", "verify"]).catch(error => {
    sessionKeys = undefined;
    throw error;
  });
  const keys = await sessionKeys;
  const publicBytes = await crypto.subtle.exportKey("raw", keys.publicKey);
  const signature = await crypto.subtle.sign(algorithm, keys.privateKey, canonical(exchange));
  const envelope: SignedExchange = { format, exchange, publicKey: hex(publicBytes), signature: hex(signature) };
  return { envelope, fingerprint: hex(await crypto.subtle.digest("SHA-256", publicBytes)) };
}

export async function verifySignedExchange(value: unknown, validExchange: (value: unknown) => value is Exchange) {
  if (!value || typeof value !== "object" || Array.isArray(value)) return null;
  if (!("format" in value)) return null;
  if (value.format !== format || Object.keys(value).length !== 4) throw new Error("Formato de assinatura incompatível.");
  const { exchange, publicKey, signature } = value as Partial<SignedExchange>;
  if (!validExchange(exchange) || typeof publicKey !== "string" || typeof signature !== "string") {
    throw new Error("Pacote assinado inválido.");
  }
  const publicBytes = unhex(publicKey, 65);
  const signatureBytes = unhex(signature, 64);
  try {
    const key = await crypto.subtle.importKey("raw", publicBytes, curve, false, ["verify"]);
    if (await crypto.subtle.verify(algorithm, key, signatureBytes, canonical(exchange))) {
      return { exchange, fingerprint: hex(await crypto.subtle.digest("SHA-256", publicBytes)) };
    }
  } catch {
    throw new Error("Não foi possível verificar a assinatura do pacote.");
  }
  throw new Error("A assinatura não corresponde ao conteúdo do pacote.");
}
