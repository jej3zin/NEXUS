import { describe, expect, it } from "vitest";
import { signExchange, verifySignedExchange, type Exchange } from "./federationSignature";

describe("signed collaboration packages", () => {
  const message: Exchange = {
    version: 1, id: "00000000-0000-0000-0000-000000000001",
    kind: "proposta", title: "Plano", text: "Texto revisado", author: "Remetente",
  };
  const validFixture = (value: unknown): value is Exchange =>
    !!value && typeof value === "object" && "version" in value && value.version === 1;

  it("returns the same public fingerprint after verification", async () => {
    const { envelope, fingerprint } = await signExchange(message);
    expect(await verifySignedExchange(envelope, validFixture)).toEqual({ exchange: message, fingerprint });
  });

  it("rejects changes to signed content and recognizes unsigned messages separately", async () => {
    const { envelope } = await signExchange(message);
    const edited = { ...envelope, exchange: { ...message, text: "Texto alterado" } };
    await expect(verifySignedExchange(edited, validFixture)).rejects.toThrow();
    expect(await verifySignedExchange(message, validFixture)).toBeNull();
  });
});
