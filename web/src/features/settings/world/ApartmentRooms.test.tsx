import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import type { WorldSnapshot } from "../../../types";
import { ApartmentRooms } from "./ApartmentRooms";

const table = { id: 8, slug: "reading_table", name: "reading side table", location_id: 1,
  state: { home_area: { label: "Reading corner", slug: "beanbag", renovation: true },
    home_surfaces: { side_table: { name: "side table", capacity: 3 } } } };
const beanbag = { id: 9, slug: "reading_beanbag", name: "Cloud seat", location_id: 1,
  state: { seat: true } };
const display = { anchor_id: 8, surface: "side_table" };
const book = { id: 21, name: "Almanac", kind: "book", location_id: 1,
  state: { display, usual_surface: display } };

function render(items: unknown[], scene = 2) {
  const world = { state: { scene_id: scene }, locations: [{ id: 1, scene_id: 2 }],
    items } as unknown as WorldSnapshot;
  return renderToStaticMarkup(<ApartmentRooms world={world} choices={[
    { item_id: 21, fixture_id: 8, spot: "clear", needs_pot: false, token: "remove" },
    { item_id: 22, fixture_id: 44, spot: "table", needs_pot: false, token: "elsewhere" },
  ]} busy={false} onPlace={() => {}} />);
}

it("scopes items, seat and controls to this fixture, including after a move", () => {
  const html = render([table, beanbag, book, { ...book, id: 22, name: "Foreign",
    state: { display: { ...display, anchor_id: 44 } } }]);
  expect(html).toContain("Cloud seat");
  expect(html).toContain("1/3");
  expect(html).toContain("Almanac #21");
  expect(html).toContain("usual spot");
  expect(html).not.toContain("Foreign");
  expect(html).toContain("hasn’t noticed");
  const away = render([table, { ...beanbag, location_id: 2 }, book], 3);
  expect(away).not.toContain("Cloud seat");
  expect(away).toContain("disabled");
});

it("shows the recorded revision, without fetching or exposing the underlying work", () => {
  const html = render([{ ...table, state: { home_area: { label: "Studio", slug: "desk" },
    studio_papers: [{ title: "Wind", revision: 3, place: "pinboard", digest: "secret" }] } }]);
  expect(html).toContain("Wind · revision 3 · pinboard");
  expect(html).not.toContain("secret");
  expect(html).not.toContain("hasn’t noticed");
});
