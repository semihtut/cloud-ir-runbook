import { describe, expect, it } from "vitest";
import { nextNode, type Tree } from "./tree";

const tree: Tree = {
  alert: "demo",
  title: "Demo",
  start: "a",
  nodes: [
    {
      id: "a", question: "A?", query: null, how_to_read: "r", may_mislead: "m", verify_with: "v",
      outcomes: [{ id: "go", label: "Go", next: "b", close: null, evidence: null }],
    },
    {
      id: "b", question: "B?", query: "q1", how_to_read: "r", may_mislead: "m", verify_with: "v",
      outcomes: [
        { id: "ok", label: "Fine", next: null, close: "benign", evidence: "Because." },
        { id: "bad", label: "Bad", next: null, close: "escalate", evidence: null },
      ],
    },
  ],
};

describe("nextNode", () => {
  it("follows_next", () => {
    const r = nextNode(tree, "a", "go");
    expect(r.node?.id).toBe("b");
    expect(r.closed).toBeNull();
  });
  it("returns_closed_state_on_close_outcome", () => {
    expect(nextNode(tree, "b", "ok")).toEqual({ node: null, closed: "benign" });
    expect(nextNode(tree, "b", "bad")).toEqual({ node: null, closed: "escalate" });
  });
  it("unknown_outcome_throws", () => {
    expect(() => nextNode(tree, "a", "nope")).toThrow();
  });
  it("unknown_node_throws", () => {
    expect(() => nextNode(tree, "zzz", "go")).toThrow();
  });
});
