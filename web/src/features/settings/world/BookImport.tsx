import { useState } from "react";
import { api } from "@/api";
import { useWorldStore } from "@/stores/useWorldStore";
import type { WorldItemPayload } from "@/types";

type Preview = Awaited<ReturnType<typeof api.previewBook>>;

export function bookSelection(book: Preview, title: string, author: string,
  count: number, shelf: number): WorldItemPayload {
  const chapters = book.passages.slice(0, count);
  return {
    name: title.trim(), kind: "book", location_id: shelf,
    slug: `reading_${book.edition}_${book.offset}_${chapters.length}`,
    state: {
      title: title.trim(), author: author.trim(), edition: book.edition,
      private_reading: true, source_offset: book.offset, source_passages: book.total,
      chapters, text_unit: "passage", total: chapters.length, progress: 0, status: "unread",
    },
  };
}

export function BookImport({ shelf }: { shelf: number }) {
  const apply = useWorldStore(s => s.applyWorldPatch);
  const [book, setBook] = useState<Preview | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [author, setAuthor] = useState("");
  const [count, setCount] = useState(1);
  const [start, setStart] = useState("1");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  async function preview(next: File, offset: number) {
    setBusy(true);
    setMessage("");
    try {
      if (next.size > 16 * 1024 * 1024) throw Error("Choose a file up to 16 MiB.");
      const result = await api.previewBook(next, offset);
      if (file !== next) {
        setTitle(result.title);
        setAuthor(result.author);
      }
      setStart(String(result.offset + 1));
      setBook(result);
      setFile(next);
      setCount(1);
    } catch (e) {
      setMessage(String(e));
    } finally { setBusy(false); }
  }

  function clear() {
    setBook(null);
    setFile(null);
    setTitle("");
    setAuthor("");
    setMessage("");
  }

  async function save(whole = false) {
    if (!book || !file || !title.trim()) return;
    setBusy(true);
    try {
      const result = whole ? await api.importBook(file, {
        title: title.trim(), author: author.trim(), edition: book.edition, total: book.total, shelf,
      }) : await api.createWorldItem(bookSelection(book, title, author, count, shelf));
      apply({ item: result.item });
      clear();
      setMessage(`On the bookshelf · ${result.item.name}`);
    } catch (e) {
      setMessage(String(e));
    } finally { setBusy(false); }
  }

  const field = "w-full min-w-0 rounded bg-black/30 px-2 py-1 text-xs";
  const button = "rounded border border-white/15 px-2 py-1.5 hover:bg-white/10 disabled:opacity-40";
  return <details className="min-w-0 text-xs">
    <summary className="cursor-pointer">Share a book with Aiko</summary>
    <fieldset disabled={busy} className="mt-3 min-w-0 space-y-3">
      <p className="leading-relaxed text-ink-100/70">
        Preview an unprotected EPUB, classic MOBI, DOCX or UTF-8 text file up to 16 MiB.
        Your Aiko server reads the file in memory. Only the passages you add go on the shelf.
        Aiko can read them during idle life and discuss them using your configured model.
        Use local models for sensitive material.
      </p>
      {!book && <input type="file" className="w-full" aria-label="Choose a book to preview"
        accept=".epub,.mobi,.docx,.txt" onChange={event => {
          const selected = event.target.files?.[0];
          event.target.value = "";
          if (selected) void preview(selected, 0);
        }} />}
      {book && file && <>
        <label className="block">Title<input className={field} maxLength={120}
          value={title} onChange={e => setTitle(e.target.value)} /></label>
        <label className="block">Author if known<input className={field} maxLength={100}
          value={author} onChange={e => setAuthor(e.target.value)} /></label>
        <div className="flex flex-wrap items-center gap-2">
          <label>Start at passage{" "}
            <input type="number" min={1} max={book.total} className="w-20 rounded bg-black/30 p-1"
              value={start} onChange={e => setStart(e.target.value)} />
          </label>
          <button type="button" className={button}
            disabled={!Number.isInteger(+start) || +start < 1 || +start > book.total}
            onClick={() => preview(file, +start - 1)}>Preview</button>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={button} disabled={!book.offset}
            onClick={() => preview(file, Math.max(0, book.offset - 12))}>Previous</button>
          <label>From passage {book.offset + 1} through{" "}
            <select className="rounded bg-black/30 p-1" value={count}
              onChange={e => setCount(Number(e.target.value))}>
              {book.passages.map((_, i) => <option value={i + 1} key={i}>
                {book.offset + i + 1}
              </option>)}
            </select> of {book.total}
          </label>
          <button type="button" className={button}
            disabled={book.offset + book.passages.length >= book.total}
            onClick={() => preview(file, book.offset + book.passages.length)}>Next</button>
        </div>
        <div className="max-h-48 space-y-3 overflow-auto whitespace-pre-wrap rounded bg-black/20 p-3 leading-relaxed [overflow-wrap:anywhere]">
          {book.passages.slice(0, count).map((text, i) => <p key={i}>{text}</p>)}
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className={button}
            disabled={!title.trim() || +start !== book.offset + 1} onClick={() => save()}>
            Add selection to bookshelf
          </button>
          <button type="button" className={button} onClick={clear}>Cancel</button>
        </div>
        <details key={book.edition} className="space-y-2 border-t border-white/10 pt-2">
          <summary className="cursor-pointer">Share the whole book instead</summary>
          <p className="leading-relaxed text-ink-100/70">
            Save all {book.total} passages in Aiko’s local library, starting at passage 1.
            Anyone with access to this world can inspect them. Your configured models can receive
            passages as Aiko reads. Search filters reduce leaks but cannot catch every paraphrase.
          </p>
          <button type="button" className={button} disabled={!title.trim()}
            onClick={() => save(true)}>Add all {book.total} passages</button>
        </details>
      </>}
      <p role="status">{busy ? "Working…" : message}</p>
    </fieldset>
  </details>;
}
