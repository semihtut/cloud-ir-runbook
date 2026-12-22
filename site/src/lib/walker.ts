import { nextNode, type Closed, type Tree } from "./tree";

export interface Choice { nodeId: string; outcomeId: string; label: string }
export interface WalkerState {
  path: string[];
  choices: Choice[];
  closed: { kind: Closed; evidence: string } | null;
}

export const startWalk = (tree: Tree): WalkerState => ({ path: [tree.start], choices: [], closed: null });
export const restartWalk = startWalk;
export const currentNodeId = (s: WalkerState): string => s.path[s.path.length - 1];

export function choose(tree: Tree, s: WalkerState, outcomeId: string): WalkerState {
  if (s.closed) throw new Error("walk is already closed");
  const nodeId = currentNodeId(s);
  const res = nextNode(tree, nodeId, outcomeId);
  const outcome = tree.nodes.find((n) => n.id === nodeId)!.outcomes.find((o) => o.id === outcomeId)!;
  const choices = [...s.choices, { nodeId, outcomeId, label: outcome.label }];
  if (res.closed) return { path: s.path, choices, closed: { kind: res.closed, evidence: outcome.evidence ?? "" } };
  return { path: [...s.path, res.node!.id], choices, closed: null };
}

export function goBack(s: WalkerState): WalkerState {
  if (s.choices.length === 0) return s;
  const choices = s.choices.slice(0, -1);
  if (s.closed) return { path: s.path, choices, closed: null };
  return { path: s.path.slice(0, -1), choices, closed: null };
}
