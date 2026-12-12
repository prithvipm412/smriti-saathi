import {Preferences} from '@capacitor/preferences';
// Preferences uses native preferences on Android and localStorage in a browser.
// Read legacy web keys once so an upgrade preserves pending answers.
export const storage = {
  async get(key: string) {
    const {value} = await Preferences.get({key});
    if (value !== null) return value;
    const legacy = window.localStorage.getItem(key);
    if (legacy !== null) { await Preferences.set({key, value: legacy}); window.localStorage.removeItem(key); }
    return legacy;
  },
  async set(key: string, value: string) { await Preferences.set({key, value}); },
  async remove(key: string) { await Preferences.remove({key}); window.localStorage.removeItem(key); },
};
export async function readStored<T>(key: string, fallback: T): Promise<T> {
  const raw = await storage.get(key);
  if (!raw) return fallback;
  try { return JSON.parse(raw) as T; } catch { return fallback; }
}
