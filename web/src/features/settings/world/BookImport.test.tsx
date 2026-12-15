import { renderToStaticMarkup } from "react-dom/server";
import { expect, it, vi } from "vitest";
import { api } from "@/api";
import { pairedFetch } from "@/desktop/pairing";
import type { WorldItem } from "@/types";
import { BookPassages } from "./BookPassages";
import { BookImport, bookSelection } from "./BookImport";

vi.mock("@/desktop/pairing", () => ({ pairedFetch: vi.fn() }));

it("shows the position for library books without an inline passage editor", () => {
  const item: WorldItem = {
    id: 8, slug: "library_1", name: "Hill", description: "", kind: "book",
    consumable: false, quantity: 1, location_id: 4, given_by: null, created_at: "", updated_at: "",
    state: { library_book: true, total: 15, progress: 13 },
  };
  const panel = renderToStaticMarkup(<BookPassages item={item} />);
  expect(panel).toContain("13 of 15 passages read");
  expect(panel).not.toContain("Edit book text");
});

it("keeps the file name and the chosen credit out of the whole-book URL", async () => {
  const file = new File(["sample contents"], "private-file.EPUB");
  const details = { title: "Hidden", author: "Mira", shelf: 1, total: 15, edition: "123" };
  vi.mocked(pairedFetch).mockResolvedValueOnce(Response.json({ item: {} }));
  await api.importBook(file, details);
  const [url, init] = vi.mocked(pairedFetch).mock.calls[0];
  expect(String(url)).toMatch(/\/api\/world\/book-library\/epub$/);
  expect(init?.method).toBe("POST");
  expect(await (init?.body as Blob).text()).toBe(JSON.stringify(details) + "\nsample contents");
});

it("asks for a file and explains model access before sharing anything", () => {
  const panel = renderToStaticMarkup(<BookImport shelf={4} />);
  expect(panel).toContain("Choose a book to preview");
  expect(panel).toContain("configured model");
  expect(panel).not.toContain("Add to bookshelf");
});

it("adds just the approved passages with independent identities for editions and ranges", () => {
  const book = { title: "Test", author: "Kai", edition: "abcd", offset: 12, total: 14,
    passages: ["First", "Unshared"] };
  const make = (p = book) => bookSelection(p, " Tides ", "", 1, 4);
  const item = make();
  expect(item).toMatchObject({ name: "Tides", location_id: 4, kind: "book",
    state: { title: "Tides", chapters: ["First"], private_reading: true,
      source_offset: 12, status: "unread", progress: 0, total: 1 } });
  expect(JSON.stringify(item)).not.toContain("Unshared");
  expect(make({ ...book, edition: "other" }).slug).not.toBe(item.slug);
  expect(make({ ...book, offset: 0 }).slug).not.toBe(item.slug);
});
