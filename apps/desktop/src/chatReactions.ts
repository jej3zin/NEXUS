export const reactions = [
  { emoji: "👍", label: "Gostei" },
  { emoji: "💡", label: "Boa ideia" },
  { emoji: "❓", label: "Dúvida" },
] as const;

export type Reaction = typeof reactions[number]["emoji"];
export type MessageSide = "user" | "assistant";
export type ChatTurn = {
  id: number;
  user: string;
  assistant: string;
  reactions?: Partial<Record<MessageSide, Reaction>>;
};

export function setReaction(
  history: ChatTurn[], id: number, side: MessageSide, reaction?: Reaction,
): ChatTurn[] {
  return history.map(turn => {
    if (turn.id !== id) return turn;
    const next = { ...turn.reactions };
    if (reaction === undefined) delete next[side];
    else next[side] = reaction;
    return { ...turn, reactions: next };
  });
}
