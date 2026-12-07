import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import type { WorldItem, WorldSnapshot } from "../../../types";
import { ApartmentPanel, DrawingLoans } from "./ApartmentPanel";

it("offers apartment delivery spots and shows the actual display anchor", () => {
  const tree: WorldItem = { id: 8, name: "Christmas tree", slug: "tree", kind: "decor",
    quantity: 1, description: "", consumable: false, location_id: 1, given_by: "household",
    state: { kit_piece: "tree" }, created_at: "", updated_at: "" };
  const desk = { id: 1, slug: "desk", name: "Writing desk", scene_id: 1, description: "",
    locked: true, position: 0 };
  const world: WorldSnapshot = { enabled: true, scenes: [
    { id: 1, slug: "apartment", name: "Apartment", origin: "builtin", description: "",
      locked: true, created_at: "", updated_at: "" }],
    state: { scene_id: 1, location_id: 1, activity: "idle", posture: "sitting",
      mood_note: "", updated_at: "" },
    locations: [desk, { ...desk, id: 2, scene_id: 2, name: "Visiting room" }],
    items: [tree, { ...tree, id: 9, name: "Parcel", kind: "container",
      state: { display: { relation: "under", anchor_id: tree.id } } }] };
  const html = renderToStaticMarkup(<ApartmentPanel world={world} />);
  expect(html).toContain("Writing desk");
  expect(html).not.toContain("Visiting room");
  expect(html).toContain("under Christmas tree");
  expect(html).toContain("Save the first opening");
});

it("distinguishes an unanswered request from holding the same named set", () => {
  const html = renderToStaticMarkup(<DrawingLoans busy={false} canOffer={false} onAction={() => {}}
    loans={[{ id: 8, name: "Pencils", owner: "user", holder: "user", proposed_by: "aiko",
      version: 3, actions: ["accept", "decline"] },
      { id: 9, name: "Pencils", owner: "aiko", holder: "user", proposed_by: null,
        version: 5, actions: ["return"] }]} />);
  expect(html).toContain("Aiko asked to borrow it.");
  expect(html).toContain("Accept · Pencils #8");
  expect(html).toContain("Return to Aiko · Pencils #9");
  expect(html).not.toContain("Offer my pencil set");
});
