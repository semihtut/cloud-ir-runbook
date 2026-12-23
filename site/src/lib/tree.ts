export type Closed = "benign" | "escalate";

export interface Outcome {
  id: string;
  label: string;
  next: string | null;
  close: Closed | null;
  evidence: string | null;
}

export interface Node {
  id: string;
  question: string;
  query: string | null;
  how_to_read: string;
  may_mislead: string;
  verify_with: string;
  outcomes: Outcome[];
}

export interface Tree {
  alert: string;
  title: string;
  source?: string;
  start: string;
  nodes: Node[];
}

export function nextNode(
  tree: Tree,
  nodeId: string,
  outcomeId: string,
): { node: Node | null; closed: Closed | null } {
  const node = tree.nodes.find((n) => n.id === nodeId);
  if (!node) throw new Error(`unknown node: ${nodeId}`);
  const outcome = node.outcomes.find((o) => o.id === outcomeId);
  if (!outcome) throw new Error(`unknown outcome ${outcomeId} on node ${nodeId}`);
  if (outcome.close) return { node: null, closed: outcome.close };
  const target = tree.nodes.find((n) => n.id === outcome.next);
  if (!target) throw new Error(`outcome ${outcomeId} points to unknown node: ${outcome.next}`);
  return { node: target, closed: null };
}
