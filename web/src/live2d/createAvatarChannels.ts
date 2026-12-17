import { AmbientBodyChannel } from "./channels/AmbientBodyChannel";
import { AccessoryChannel } from "./channels/AccessoryChannel";
import { ExpressionChannel } from "./channels/ExpressionChannel";
import { GazeChannel } from "./channels/GazeChannel";
import { IdleLifeChannel } from "./channels/IdleLifeChannel";
import { GestureChannel } from "./channels/GestureChannel";
import { LipsyncChannel } from "./channels/LipsyncChannel";
import { MotionChannel } from "./channels/MotionChannel";
import { OutfitChannel } from "./channels/OutfitChannel";
import { OverlayChannel } from "./channels/OverlayChannel";
import { ReachChannel } from "./channels/ReachChannel";
import { SleepChannel } from "./channels/SleepChannel";

/** Keep the same layer order on every renderer. Channels own per-engine state. */
export function createAvatarChannels() {
  return [
    new MotionChannel(),
    new OutfitChannel(),
    new AccessoryChannel(),
    new OverlayChannel(),
    new LipsyncChannel(),
    new ExpressionChannel(),
    new GestureChannel(),
    new GazeChannel(),
    new AmbientBodyChannel(),
    // K31 soft physicality: registered AFTER AmbientBody so
    // its read-modify-write on ParamBodyAngleY layers on top
    // of the always-on body-language drivers rather than
    // clobbering them.
    new ReachChannel(),
    new IdleLifeChannel(),
    // Last writer for eye-open, breath, and body angles while sleep is
    // active. It never touches lip-sync parameters.
    new SleepChannel(),
  ];
}
