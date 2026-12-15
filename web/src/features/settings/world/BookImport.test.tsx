import { renderToStaticMarkup } from "react-dom/server";
import { expect, it } from "vitest";
import { BookImport, bookSelection } from "./BookImport";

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
