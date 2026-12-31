export function offlineBlock(text: string, attachments: number, memory: boolean,
                             embedding: boolean, routed: boolean): string {
  if (attachments || memory || embedding || routed)
    return "Para consultar sem modelo, remova anexos, memória, seleção semântica e roteamento.";
  if (Array.from(text.trim()).length > 400)
    return "Sem modelo, use até 400 caracteres para uma pergunta operacional.";
  return "";
}

export async function askOffline(text: string, call: (question: string) => Promise<unknown>,
                                 canceled: () => boolean): Promise<string | null> {
  const question = text.trim();
  if (!question || Array.from(question).length > 400) throw Error("HTTP 422");
  if (canceled()) return null;
  const value = await call(question);
  if (canceled()) return null;
  const result = value as Record<string, unknown> | null;
  if (result?.source !== "local_operational_facts" || result.inference !== false ||
      result.authorization_to_execute !== false || typeof result.answer !== "string" ||
      !result.answer.trim()) throw Error("Invalid operational response");
  return result.answer;
}
