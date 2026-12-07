import { expect, it } from "vitest";
import { pronunciationSentence } from "./pronunciationSelection";

it("previews the sentence at the selected occurrence", () => {
  const text = "Saoirse called. We met Saoirse in Saoirseville! We went home.";
  const start = text.indexOf("Saoirse in");
  expect(pronunciationSentence(text, start, start + 7)).toEqual({
    name: "Saoirse", sentence: "We met Saoirse in Saoirseville!",
  });
});
