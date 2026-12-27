import { describe, expect, it } from "vitest";
import type { Todo } from "./api";
import { moveId, orderAfterMove, splitTodos } from "./todos";

const t = (id: number, position: number, done = false, scope = "global", done_at: string | null = null): Todo => ({
  id, scope, title: `t${id}`, done, position, link: null, created_at: "2026-11-01T00:00:00Z", done_at,
});

describe("splitTodos", () => {
  it("orders open by position and done newest first", () => {
    const { open, done } = splitTodos([t(1, 2), t(2, 0), t(3, 1, true, "global", "2026-11-02"), t(4, 3, true, "global", "2026-11-05")]);
    expect(open.map((x) => x.id)).toEqual([2, 1]);
    expect(done.map((x) => x.id)).toEqual([4, 3]);
  });
});

describe("moveId", () => {
  it("moves up, down and clamps", () => {
    expect(moveId([1, 2, 3], 3, 0)).toEqual([3, 1, 2]);
    expect(moveId([1, 2, 3], 1, 2)).toEqual([2, 3, 1]);
    expect(moveId([1, 2, 3], 2, 99)).toEqual([1, 3, 2]);
    expect(moveId([1, 2, 3], 9, 0)).toEqual([1, 2, 3]);
  });
});

describe("orderAfterMove", () => {
  it("reorders open items and keeps done ones after them", () => {
    expect(orderAfterMove([t(1, 0), t(2, 1), t(3, 2, true), t(4, 3)], 4, 0)).toEqual([4, 1, 2, 3]);
  });
});
