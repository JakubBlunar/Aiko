/** Keep the sentence around the particular occurrence the reader selected. */
export function pronunciationSentence(text: string, start: number, end: number) {
  const name = text.slice(start, end).trim();
  for (const part of new Intl.Segmenter(undefined, { granularity: "sentence" }).segment(text)) {
    if (part.index <= start && end <= part.index + part.segment.length) {
      return { name, sentence: part.segment.trim() };
    }
  }
  return { name, sentence: text.trim() };
}
