import {platform} from '../platform';
import {stopSpeaking} from './tts';
import {abortListening} from './recognizer';

export type ConversationTask = (gen: number) => Promise<void>;

let generation = 0;
let busy = false;
let activeLabel: string | null = null;
const queue: Array<{label: string; run: ConversationTask}> = [];
const listeners = new Set<(busy: boolean, label: string | null) => void>();

function notify() {
  listeners.forEach(l => l(busy, activeLabel));
}

export function subscribeConversation(cb: (busy: boolean, label: string | null) => void): () => void {
  listeners.add(cb);
  return () => listeners.delete(cb);
}

export function isConversationBusy(): boolean {
  return busy;
}

export function isCurrentGeneration(gen: number): boolean {
  return gen === generation;
}

async function drain() {
  if (busy) return;
  const next = queue.shift();
  if (!next) return;
  generation++;
  const gen = generation;
  busy = true;
  activeLabel = next.label;
  notify();
  await platform.device.keepAwake(true).catch(()=>{});
  try {
    await next.run(gen);
  } catch {
    /* a conversation task failing should never jam the queue */
  }
  if (gen === generation) {
    await platform.device.keepAwake(false).catch(()=>{});
    busy = false;
    activeLabel = null;
    notify();
    void drain();
  }
}

// Queues a conversation (dose reminder, check-in, game round, manual tap).
// If nothing is active it starts immediately; otherwise it waits its turn.
export function runConversation(label: string, run: ConversationTask) {
  queue.push({label, run});
  void drain();
}

// Hard stop: cancels speech, aborts the recognizer, drops anything queued,
// and invalidates the generation so the active task's own checks bail out
// instead of continuing to speak/listen/act after being stopped.
export function stopConversation() {
  generation++;
  queue.length = 0;
  void stopSpeaking();
  void platform.device.keepAwake(false).catch(()=>{});
  abortListening();
  busy = false;
  activeLabel = null;
  notify();
}
