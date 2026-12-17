import type { Outfit } from "./catalogue";

export type Clothing = {
  garment?: number;
  hair?: boolean;
  hood?: boolean | number;
  shoes?: boolean;
  bare?: boolean;
  toenail?: boolean;
};

// The export uses separate masks for skin under clothes and for bare feet.
// Select the entire outfit from one frame, including the hood's hair mask.
export function visibleInOutfit(part: Clothing, outfit: Outfit, bare: boolean) {
  const hooded = outfit === "pajamas_hooded";
  if (part.garment && part.garment !== (outfit === "day" ? 1 : 3)) return false;
  if (part.shoes && bare) return false;
  if (part.bare !== undefined && bare !== part.bare) return false;
  if (part.hair && hooded) return false;
  if (part.hood !== undefined && !!part.hood !== hooded) return false;
  return !(part.toenail && outfit !== "day" && !bare);
}

type Panel = Clothing & { name: string; src?: string; art?: number };

// Older local files still work. Let their owners know why the trousers look different.
export function wardrobeNotice(meshes: Panel[]) {
  const missing = ["seat", "leg.L", "leg.R"].some(
    (key) =>
      !meshes.some((m) => m.name === "Joggers / " + key && m.garment === 1 && m.src && m.art),
  );
  return missing || meshes.some((m) => m.name === "Joggers / seated")
    ? "This file lacks the updated casual trousers. Choose the latest aiko-flow preview.json."
    : "";
}
