import { create } from "zustand";

const seenKey = "aiko.work.reviewed";
function savedReviews(): string[] {
  try {
    const saved: unknown = JSON.parse(localStorage.getItem(seenKey) ?? "[]");
    return Array.isArray(saved) ? saved.filter((v): v is string => typeof v === "string").slice(-64) : [];
  } catch { return []; }
}

interface WorkStore {
  seen: string[];
  acknowledge: (key: string) => void;
  open: boolean;
  selected: number | null;
  drafts: Record<number, string>;
  show: (id?: number) => void;
  close: () => void;
  select: (id: number) => void;
  draft: (id: number, text: string) => void;
}

export const useWorkStore = create<WorkStore>((set) => ({
  open: false, selected: null, drafts: {}, seen: savedReviews(),
  acknowledge: (key) => set(s => {
    if (s.seen.includes(key)) return s;
    const seen = [...s.seen.slice(-63), key];
    try { localStorage.setItem(seenKey, JSON.stringify(seen)); } catch { /* in-memory still works */ }
    return { seen };
  }),
  show: (id) => set((s) => ({ open: true, selected: id ?? s.selected })),
  close: () => set({ open: false }),
  select: (id) => set({ selected: id }),
  draft: (id, text) => set((s) => ({ drafts: { ...s.drafts, [id]: text } })),
}));
