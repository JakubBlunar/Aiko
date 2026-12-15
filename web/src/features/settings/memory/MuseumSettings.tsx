type Props = {
  enabled: boolean;
  saving: boolean;
  images: boolean;
  onImages: (enabled: boolean) => void;
  onChange: (enabled: boolean) => void;
};

export function MuseumSettings({ enabled, images, onImages, saving, onChange }: Props) {
  return (
    <>
      <label className="flex items-start gap-2">
        <input type="checkbox" className="mt-1" checked={enabled}
          disabled={saving} onChange={event => onChange(event.target.checked)} />
        <span>Let Aiko explore paintings at the Art Institute of Chicago
          <span className="block text-xs">During idle life she can send a general topic from a fixed
            list to the museum. This can reveal an interest. Uses the idle curiosity budget.
            She can keep up to 12 listings locally. Turning this off stops new searches.</span>
        </span>
      </label>
      <label className="flex items-start gap-2">
        <input type="checkbox" className="mt-1" checked={images}
          disabled={saving || !enabled} onChange={event => onImages(event.target.checked)} />
        <span>Let Aiko look at a painting she chooses
          <span className="block text-xs">Requires discovery above and a local Ollama worker with
            vision. Sends the image ID to the museum. A selected image uses one idle request
            and one local vision call. Only her notes and source details are saved.</span>
        </span>
      </label>
    </>
  );
}
