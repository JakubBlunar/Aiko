import type { AppState } from "../stores/types";

type PlaybackState = Pick<AppState, "audioMuted" | "audioOwnerId" | "clientId">;

export function playsAudioHere(state: PlaybackState): boolean {
  return !state.audioMuted && (!state.audioOwnerId || state.audioOwnerId === state.clientId);
}

export function usesPlaybackMeter(state: PlaybackState, hasMeter: boolean): boolean {
  return hasMeter && playsAudioHere(state);
}
