type Props = {
  enabled: boolean;
  saving: boolean;
  onChange: (enabled: boolean) => void;
};

export function MuseumSettings({ enabled, saving, onChange }: Props) {
  return (
    <label className="flex items-start gap-2">
      <input type="checkbox" className="mt-1" checked={enabled}
        disabled={saving} onChange={event => onChange(event.target.checked)} />
      <span>Let Aiko explore paintings at the Art Institute of Chicago
        <span className="block text-xs">During idle life she can send a general topic from a fixed
          list to the museum. This can reveal an interest. Uses the idle curiosity budget.
          She can keep up to 12 listings locally. Turning this off stops new searches.</span>
      </span>
    </label>
  );
}
