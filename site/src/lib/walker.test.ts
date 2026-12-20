import { describe, expect, it } from "vitest";
import type { Tree } from "./tree";
import { choose, currentNodeId, goBack, restartWalk, startWalk } from "./walker";

const node = (id: string, outcomes: any[]) => ({
  id, question: `${id}?`, query: null, how_to_read: "r", may_mislead: "m", verify_with: "v", outcomes,
});
const tree: Tree = {
  alert: "demo", title: "Demo", start: "a",
  nodes: [
    node("a", [{ id: "go", label: "Go", next: "b", close: null, evidence: null }]),
    node("b", [
      { id: "ok", label: "Fine", next: null, close: "benign", evidence: "Because." },
      { id: "bad", label: "Bad", next: null, close: "escalate", evidence: null },
    ]),
  ],
};

describe("walker", () => {
  it("starts at the start node with no history", () => {
    const s = startWalk(tree);
    expect(currentNodeId(s)).toBe("a");
    expect(s.choices).toEqual([]);
    expect(s.closed).toBeNull();
  });
  it("walks to a benign close carrying the evidence", () => {
    const s = choose(tree, choose(tree, startWalk(tree), "go"), "ok");
    expect(s.closed).toEqual({ kind: "benign", evidence: "Because." });
    expect(s.choices.map((c) => c.outcomeId)).toEqual(["go", "ok"]);
    expect(s.choices[0].label).toBe("Go");
  });
  it("walks to an escalate close", () => {
    const s = choose(tree, choose(tree, startWalk(tree), "go"), "bad");
    expect(s.closed?.kind).toBe("escalate");
  });
  it("goes back from a closed state to the node that was closed", () => {
    const closed = choose(tree, choose(tree, startWalk(tree), "go"), "ok");
    const s = goBack(closed);
    expect(s.closed).toBeNull();
    expect(currentNodeId(s)).toBe("b");
    expect(s.choices).toHaveLength(1);
  });
  it("goes back from an open node and is a no-op at the start", () => {
    const s = goBack(choose(tree, startWalk(tree), "go"));
    expect(currentNodeId(s)).toBe("a");
    expect(goBack(s)).toEqual(s);
  });
  it("restarts", () => {
    const moved = choose(tree, startWalk(tree), "go");
    expect(moved.path).toHaveLength(2);
    expect(restartWalk(tree)).toEqual(startWalk(tree));
  });
  it("does not mutate the previous state", () => {
    const s0 = startWalk(tree);
    choose(tree, s0, "go");
    expect(s0.path).toEqual(["a"]);
  });
  it("throws on an unknown outcome and when already closed", () => {
    expect(() => choose(tree, startWalk(tree), "nope")).toThrow();
    const closed = choose(tree, choose(tree, startWalk(tree), "go"), "ok");
    expect(() => choose(tree, closed, "ok")).toThrow();
  });
});
