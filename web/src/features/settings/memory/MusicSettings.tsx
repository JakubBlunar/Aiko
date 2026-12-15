import { useState } from "react";

type Props = {
  enabled: boolean;
  saving: boolean;
  onChange: (contact: string) => void;
};

export function MusicSettings({ enabled, saving, onChange }: Props) {
  const [contact, setContact] = useState("");
  return (
    <div className="space-y-1">
      <div>Music discovery · {enabled ? "On" : "Off"}</div>
      <p className="text-xs">
        While idle, Aiko can explore compositions and recordings on MusicBrainz.
        Each request sends a broad music tag and your chosen public contact for API support.
        No conversation text goes to MusicBrainz. Listings contain no audio.
      </p>
      {enabled ? (
        <button type="button" className="underline" disabled={saving}
          onClick={() => { setContact(""); onChange(""); }}>
          Disable discovery and remove contact
        </button>
      ) : (
        <>
          <label className="block text-xs">
            Public contact page (HTTPS) or email for MusicBrainz
            <input className="mt-1 w-full rounded border border-white/10 bg-transparent p-2"
              value={contact} autoComplete="off" disabled={saving} maxLength={180}
              onChange={event => setContact(event.target.value)} />
          </label>
          <button type="button" className="underline" disabled={saving || !contact.trim()}
            onClick={() => onChange(contact.trim())}>
            Enable music discovery
          </button>
        </>
      )}
    </div>
  );
}
