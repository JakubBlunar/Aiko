export type MemorySubTab =
  | "memories"
  | "knowledge"
  | "gaps"
  | "conflicts"
  | "beliefs"
  | "cues"
  | "topics"
  | "concepts"
  | "hypotheses"
  | "discoveries"
  | "evolution"
  | "story"
  | "goals"
  | "agenda";

export const MEMORY_SUB_TABS: ReadonlyArray<{ id: MemorySubTab; label: string }> = [
  { id: "memories", label: "Memories" },
  { id: "knowledge", label: "Knowledge" },
  { id: "gaps", label: "Knowledge gaps" },
  { id: "conflicts", label: "Conflicts" },
  { id: "beliefs", label: "Beliefs" },
  { id: "cues", label: "Cues" },
  { id: "topics", label: "Topics" },
  { id: "concepts", label: "Concepts" },
  { id: "hypotheses", label: "Hypotheses" },
  { id: "discoveries", label: "Discoveries" },
  { id: "evolution", label: "Evolution" },
  { id: "story", label: "Story" },
  { id: "goals", label: "Goals" },
  { id: "agenda", label: "Agenda" },
];
