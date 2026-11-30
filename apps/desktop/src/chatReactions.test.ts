import { expect, it } from "vitest";
import { setReaction, type ChatTurn } from "./chatReactions";

it("adds, replaces and removes only the reaction for the selected message", () => {
  const turns: ChatTurn[] = [
    { id: 1, user: "First", assistant: "Answer" },
    { id: 2, user: "Second", assistant: "Another answer" },
  ];
  const first = setReaction(turns, 1, "user", "👍");
  const otherSide = setReaction(first, 1, "assistant", "❓");
  const changed = setReaction(otherSide, 1, "user", "💡");
  const removed = setReaction(changed, 1, "user");
  expect(removed[0]).toEqual({ ...turns[0], reactions: { assistant: "❓" } });
  expect(changed[0].reactions?.user).toBe("💡");
  expect(removed[1]).toBe(turns[1]);
  expect(turns[0].reactions).toBeUndefined();
});
