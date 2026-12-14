import { describe, expect, it } from "vitest";
import { signExchange, verifySignedExchange, isExchange, type Exchange } from "./federationSignature";

describe("signed collaboration packages", () => {
  const message: Exchange = {
    version: 1, id: "00000000-0000-0000-0000-000000000001",
    kind: "proposta", title: "Plano", text: "Texto revisado", author: "Remetente",
  };
  const validFixture = isExchange;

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

  it("rejects executable fields and invalid package lengths", () => {
    expect(isExchange({...message, execute:true})).toBe(false);
    expect(isExchange({...message, text:"x".repeat(4001)})).toBe(false);
    expect(isExchange({...message, author:" "})).toBe(false);
    expect(isExchange({...message, kind:"command"})).toBe(false);
  });

  it("rejects unknown signature formats and modified authors", async () => {
    const { envelope } = await signExchange(message);

    await expect(verifySignedExchange({
      ...envelope, format:"unknown"
    }, isExchange)).rejects.toThrow();

    await expect(verifySignedExchange({
      ...envelope,
      exchange:{...message, author:"Other sender"}
    }, isExchange)).rejects.toThrow();
  });

});
