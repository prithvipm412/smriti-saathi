export type LastHeard = {text: string; confidence: number; at: number} | null;

let current: LastHeard = null;
const listeners = new Set<(v: LastHeard) => void>();

export function setLastHeard(alternatives: Array<{text: string; confidence: number}>) {
  if (!alternatives.length) return;
  const best = alternatives.reduce((a, b) => (b.confidence > a.confidence ? b : a), alternatives[0]);
  current = {text: best.text, confidence: best.confidence, at: Date.now()};
  listeners.forEach(l => l(current));
}

export function getLastHeard(): LastHeard {
  return current;
}

export function subscribeLastHeard(cb: (v: LastHeard) => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}
