import { create } from "zustand";
import type { WeatherSettingsSnapshot, WeatherSnapshot } from "@/types";

/**
 * H11 weather sync store. Holds the latest real-world weather snapshot
 * (drives the persona-window backdrop overlay) plus the masked settings
 * snapshot (location / units / sync toggle for the Settings drawer).
 * Kept standalone so a ``weather_updated`` frame only re-runs the
 * overlay + the Weather settings section, not the whole app.
 */
export interface WeatherSlice {
  weather: WeatherSnapshot | null;
  weatherSettings: WeatherSettingsSnapshot | null;
  setWeather: (snapshot: WeatherSnapshot | null) => void;
  setWeatherSettings: (settings: WeatherSettingsSnapshot | null) => void;
}

export const useWeatherStore = create<WeatherSlice>()((set) => ({
  weather: null,
  weatherSettings: null,
  setWeather: (snapshot) => set({ weather: snapshot }),
  setWeatherSettings: (settings) =>
    set({
      weatherSettings: settings,
      weather: settings?.sync_enabled ? settings.current ?? null : null,
    }),
}));
