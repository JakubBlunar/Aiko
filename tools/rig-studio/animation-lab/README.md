# Aiko motion lab

Open [Motion lab](http://127.0.0.1:5189/) after starting the container below. The lab runs the application's React avatar with a disposable in-memory store. It starts in 3D on a separate browser origin. No assistant server, chat history, user settings, microphone, TTS service or LLM is involved. **Talk** synthesizes an amplitude envelope.

## Try a performance

1. Choose **sit**, wait for the landing and choose **thinking**. Orbit with the camera slider to watch the fingertip meet the chin after a sideways glance. Select **awake** to release, or choose **rest chin** for the separate seated hand support.
2. Trigger **talk**, **nod** and **wink left**. Try **sit crossed** during speech. Switch to **Live2D** and back. The speech and reaction remain in the store. A new controller starts from the world or pinned pose. A partial 3D movement ends at handoff.
3. Choose **reading** under State. Aiko sits, raises an open book and scans each line. Choose **awake** to put it away. Use **hold_book** under Motion to keep her current pose for a brief reading gesture. During that gesture, try **listening** and **awake** to see her look up and resume. Choose **tired** and wait about four seconds for a spontaneous eye rub, or trigger **rub_eyes** under Motion.
4. **Pause** freezes the 3D clock. Advance one 24 fps frame or half a second at a time. **Reset** releases the cues. To inspect an unscaled expression, select its original file alias under Expression. Use neutral to release the preview. Switch to Live2D for a visual comparison. Camera orbit and seeking apply to 3D only.

For a gaze comparison, select **awake** and move slowly between the left and right edges of the stage. Pause at each edge, then return to the center. Watch the shoulders follow the head and the waistband move slightly the other way. Repeat while seated to see the upper body turn with the hips supported. The pointer is sampled in real time, so refresh its position if you pause for more than six seconds.

To inspect the standing idle, press **Reset** and let Aiko stand undisturbed. The lab uses a fixed random source, so the first hand lift starts around 13 seconds. Orbit during the hold or trigger a wave to check the release. In the application the first lift starts after 10–16 quiet seconds. During uninterrupted standing, subsequent rests alternate sides with 22–40 seconds between poses. **Reduce motion** keeps both arms by her sides during idle.

## Speech and hand gestures

Use **amused**, then **talk**, then **awake** to check the grin. The 3D mouth
reserves the jaw through the whole utterance and any remaining metered playback.
The mouth follows the meter with a 46 ms opening time constant and a 65 ms
closing time constant. Loud peaks have less gain than quiet syllables. This
softens short gaps without delaying playback or changing the Live2D channel.
The lip rim, lower teeth and tongue follow the full opening. The chin follows
18% of the rotation during speech. At upload, `bindChin` blends the face mesh
from the lip rim to a separate chin joint. Keep the third skinning slot
free for it when re-exporting the face. Check a loud vowel in profile and
compare with silent **awestruck**, which retains full jaw travel.
New grins wait 180 ms before fading in. After speech, a sustained expression can
return after 650 ms of quiet. One-shot grins interrupted by speech expire.

Use **Speech** to try a question, comparison, explanation, thanks, delight
or reassurance. Select **stop** to watch the hands settle. These controls
simulate a spoken chunk and its audio meter locally. They never synthesize audio.
[Speech gestures](../../../web/src/avatar/speechGestures.ts) interpret the
active TTS chunk and reaction, then wait for a voiced frame. A question lifts
one palm. Alternatives shift emphasis between palms. Aiko keeps a lead hand
through short pauses and ordinary chunk changes. Leave **explain** running
to see occasional smaller beats or a low palm roll on a new rise in volume.
A sustained level alone won't repeat a gesture. After 1.1 seconds of quiet
she can choose a fresh lead. This is phrase-level timing without
word timestamps. The frame inspector exposes movement values only. Explicit
arm motions, props, sleep, reduced motion and seat changes take priority.

Low vitality, a tired mood or reaction, drowsiness and winding down can trigger
an eye rub during quiet time. Both hands follow the head, with the right hand
leading. The eyelids close before contact. Glasses, speech, sleep and occupied
hands block the gesture. Reduced motion disables rubbing and page scanning.

[Activities](../../../web/src/avatar/activities.ts) controls the timing and gaze.
The [book](../../../web/src/avatar/book.ts) is a reusable 3D prop with decorative
text. Its transform follows the chest and drives both wrist targets. Looking up
pauses the page scan. The book stays open until Aiko leaves the reading activity
or another pose needs her hands. The optional `hold_book` motion lasts 16 seconds
and has no effect on reading progress in the world. The prop uses a separate
shader slot after the wave correction. It needs no change to the 79-bone asset.

## Start and stop

Run from the repository root with Node, Docker Compose, the web dependencies and the private model files installed.

```powershell
node tools/rig-studio/animation-lab/build.mjs
docker compose -f tools/rig-studio/animation-lab/compose.yaml up -d
docker compose -f tools/rig-studio/animation-lab/compose.yaml down
```

Use the last command when finished. Rebuild and reload after changing the viewer. Recreate the service after changing the server. The published address is loopback only. This is a private local viewer with no login. Keep it off shared networks and tunnels.

For a second checkout, set `AIKO_LAB_PORT` to an unused port such as `5190`
in the shell running Compose and the browser checks. Pass a separate project
name (for example `docker compose -p aiko-idles -f tools/rig-studio/animation-lab/compose.yaml`) to both Compose commands.
Use that port for the lab and settings links.

The build copies an allowlist of installed Alexia art, Cubism runtime scripts and the private `tools/rig-studio/private/aiko-flow/{profile,preview}.json` study into ignored `tools/rig-studio/private/animation-lab`. Docker serves that directory and the server script read-only. No application or data directory is mounted. Keep all generated bundles and captures private.

## Rebuild or check the wardrobe

The private `aiko-flow/pack.py` reads the original `aiko-trim` meshes and uses `wardrobe.py` with NumPy and SciPy. It transfers the two seated poses from a smooth fitting surface to the illustrated joggers and their pocket hardware. The fitting surface stays out of the viewer. Keep the original panel geometry, UVs and art together when updating the source. The packer checks the original meshes before replacing the motion file.

Run these from the repository root with the private inputs installed. The first two commands regenerate the private motion file and standalone viewer. The third runs the comparison independently. Rebuild the lab and refresh the browser after updating the file.

```powershell
.venv/Scripts/python.exe tools/rig-studio/private/aiko-flow/pack.py
.venv/Scripts/python.exe tools/rig-studio/private/aiko-flow/assemble.py
.venv/Scripts/python.exe tools/rig-studio/animation-lab/wardrobe.py
node tools/rig-studio/animation-lab/build.mjs
```

The Chrome check requires Pillow. It freezes the seated pose, compares the casual render before and after cycling through both pajama outfits, and saves the captures for inspection.

## Model and rig

The application loads [the Aiko 3D runtime](../../../app/core/persona/models/aiko/)
from the backend. A clean checkout needs WebGL2 and the normal application dependencies.
The Blender projects, Live2D package, studio captures and reference images stay in the
private workspace. The runtime alone is sufficient to play and test the rig. The
authoring steps below require the private inputs.

### Blender workflow

1. Save a separate copy before regenerating a scene. Under `tools/rig-studio/private`,
   `aiko-detail` supplies the character and `aiko` holds the reference art.
   In `aiko-trim`, run `build.py`, `export.py`, then `verify.py` with Blender 5.3.
   For each Blender script use `blender --background --factory-startup --python-exit-code 1 -P <script>`.
   Keep the reusable body in collection 02, casual outfit in 07 and pajamas in 09.
   Use 10 for the raised hood, 11 for the folded hood. Check the hair and ear masks.
2. In `aiko-flow`, run `audit.py` with the project Python environment. Run
   `motion.py`, `stage.py`, `cloth.py`, then `extras.py` with Blender.
   Inspect **Aiko - Transitions.blend** at 24 fps. Sitting starts at frame 1,
   tucking at 55, unfolding at 129 and standing up at 195. Frame 243 repeats
   the opening pose. Keep that key for interpolation and loop through 242.
   **Aiko - Accessories.blend** contains the arm and prop study.
3. Run `clearance.py`, `pack.py` and `assemble.py` in order with the project Python.
   The clearance check samples the tail against a cushion. Inspect the final
   skinned meshes in motion for contact with the stool, clothing and hands.
   Refitting a seated leg requires both garment corrections, including pocket trim.
   Check the printed joggers from front, side and back after changing outfits.
4. Test `aiko-flow/preview.json` in the lab. Check the jaw while talking, blink
   with gaze, ear movement, shoulder clearance, thumb direction, elbow volume
   and wrist contact during a wave and hip rest. Inspect knee bends, planted
   ankles and the seat at each endpoint and halfway through each transition.
   Run the checks below before replacing the packaged model.

### Runtime contract

- [Renderer](../../../web/src/avatar/renderer.ts) validates the export. Keep the 79
  bones in parent-first order with consistent joint indices, pivots and bind space.
  Each vertex has 17 floats for position, normal, UV, four joint indices, four
  normalized weights and shading. Preserve vertex order for face deltas, wave
  corrections and the two indexed seated fits. Each fit updates positions and normals.
  WebGL2 requests multisample antialiasing (MSAA). The browser chooses the sample
  count and can decline it. Keep the canvas premultiplied to match the blend
  function at transparent edges. The iris highlights use shader smoothing.
  `check.py` reports the actual sample count and checks for lost MSAA support.
- [Mixer](../../../web/src/avatar/mixer.ts) combines authored tracks with gaze,
  counterbalance, hair motion and hand targets. Preserve knee and elbow helpers,
  bend directions and the arm lengths. The shader uses dual quaternions and
  an elbow correction. Inspect deformed results after changing either weights or IK.
  Transition samples include both endpoints (55, 75, 67, 49). Each idle loop has
  288 frames. Check Resting, Listening and Drowsy in all three poses.
  The crossed-leg fit drives the shin, knee helper and ankle rotations.
  The vertex shader restores hip volume after skinning and transforms the
  normals with the surface. Keep this correction shared across clothing and
  body meshes. Check the hip contact area from the side and rear, the front
  cushion edge against the heel and both cuffs at the shin crossing.
  `bundle_check.py` saves three crossed-seat views of the packaged rig.
  The casual trousers have separate illustrated panels. At upload,
  [crossedFit](../../../web/src/avatar/crossedFit.ts) anchors each upper
  leg panel to its own thigh and the center panel to the hips, fading
  into the original cut before the waistband and knee. The jacket hem
  and pocket details lift with each knee. Inspect the drawcord, front
  seam and rivets during both transitions. These corrections apply only
  to the casual outfit and leave the bundled artwork and file hash intact.
- [Director](../../../web/src/avatar/director.ts) blends store events, speech,
  expressions, movement and posture. Add native gestures to the catalogue and
  director, gate them by pose and test cancellation. Match the server's
  [action registry](../../../app/core/persona/avatar_actions.py). Only a ready
  3D canvas reports available actions. Keep standalone capabilities in
  [bundled_avatar.py](../../../app/core/persona/bundled_avatar.py) in sync with
  supported reactions, accessories and outfits. Live2D has its own channel engine.

### Finger bends and closed grips

Use the mixer's `shapeHand` for new grips. Fists and pointing share a curl
that gathers each digit from its spread in the rest pose. The index can
stay extended independently. The thumb folds across the closed fingers.
[Finger skinning](../../../web/src/avatar/fingerSkin.ts) adjusts the palm,
glove and finger weights once on mesh upload, before the GPU buffers are
created. Keep the webbing shared and the free finger rings independent.
The packed model and Blender source retain their original weights.

After a re-export, run `fingerSkin.test.ts` against the bundle and inspect
**Cheer on**, **Aha**, **Rub eyes** and **Stretch** from the front and sides.
Check the first finger segment for a second bend, the glove openings for
clipping and the book and cup for grip contact.

### Package a reviewed change

Run `.venv/Scripts/python.exe tools/rig-studio/animation-lab/package_model.py`
from the repository root. It checks the source wardrobe, shirt print and both
trouser panels, then verifies a byte-identical gzip round trip. Set `REVISION`
in `bundled_avatar.py` to the printed **JSON SHA-256**. The revision is the
browser cache key. Re-run the route tests, rig tests and `bundle_check.py`.
The only model files for Git are `aiko.json.gz` and the [model license](../../../app/core/persona/models/aiko/LICENSE.md).
Keep the original creator's watermark and attribution intact. The print checks
protect visible artwork. They cannot identify the required watermark or prove
redistribution rights. Verify the creator's terms and mark before public release.
Build distribution images from a clean checkout to exclude separately installed Live2D files.

## Application settings

**Settings → Avatar → Appearance** switches renderers per browser origin.
Aiko 3D is the default. An explicit Live2D selection is honored when the Alexia
files are installed. Other Cubism characters keep their own renderer. The backend
serves `/api/avatar/rig` and `/api/avatar/rig/license` with normal API access controls.
If WebGL2 fails, the app falls back to installed Live2D or shows a retry message.

**Choose 3D file** saves an optional private `preview.json` in IndexedDB.
**Use bundled 3D** returns to the packaged asset. The selected source persists
across reloads and can propagate to other windows of the same origin. Pose lock
is temporary. **3D motion** follows the system by default and shows its effective
setting. Choose **Full motion** or **Reduced motion** to remember an override on
this device. Reduced motion keeps facial idles and speech while holding the
body loop at its rest frame. Full motion adds gentle seated weight shifts even
without pointer input, including while the microphone is open.

### Hair and seated hand contact

Preview **nod** and **shake** in portrait view. The director feeds the combined
head, chest and spine angles into two damped followers. The mixer uses the
existing fringe and face locks and adds one temporary joint below the ponytail
tie at upload time. The prop stays last in the skinning palette. Keep those
indices in sync when changing the rig or vertex shader.

In **sit_crossed**, try **excited** and rotate the camera about 70 degrees.
Each wrist has its own resting target based on the fitted thigh surface.
The elbow solver follows the shoulder while the palm keeps its angle. This
runs before gestures and props so the hands can leave and return independently.
Check both casual clothes and pajamas if the garment fit changes.

Use the [sandbox settings view](http://127.0.0.1:5189/?settings) to exercise file import, reload, pose lock and rollback without opening the real application. This view uses the lab's own browser storage.

### Facial expressions

Use **Facial expressions** to try bashful, skeptical, pout, beam, awestruck,
smirk and relieved. Select **Face close-up** for a head-tracking camera in
any pose. In the inspector use `{"kind":"camera","value":"portrait"}` or
`{"kind":"camera","value":"full"}`. Pause and advance about 0.9 seconds.
Each runs once, blends into the next cue if interrupted and returns to the
underlying reaction. Try **Speech** while awestruck to check jaw ownership.
Reduced motion keeps the facial shapes and drops the extra gaze, head and ear movement.

These are native 3D choices. A ready display offers them through the same
menu as gestures. For example, chat can use `[[motion:bashful]]` and live
voice can use `react_affectively` with `movement` set to `bashful`.
In the inspector use `animation_trigger` with `{"kind":"motion","value":"bashful"}`.
The **Expression** section still previews the original expression files.

[Expressions](../../../web/src/avatar/expressions.ts) derives a one-sided smile,
lip and cheek shapes and curved lashes from the rest mesh at load time. Check
those offsets against the eyes, mouth and blush layer if the head changes.

### Everyday reactions

Try **Everyday reactions** in full view for the hand gestures. Each button
fires one optional chat or live voice action through the same menu as
the facial expressions. The expressions keep working when a wave or
chin rest has the hands occupied. Reduced motion keeps the face alone.

| Cue | What to look for |
| --- | --- |
| `playful_wink` | One curved eyelid, a crooked smile and an ear flick |
| `side_eye` | A sideways glance followed by a suppressed smile |
| `oops` | A brief wince, blush and sheepish glance |
| `all_ears` | A curious lean with one ear perking first |
| `sympathy` | Lowered ears and a slow nod that softens into a smile |
| `aha` | A quick blink and an index finger raised beside the face |
| `little_shrug` | Shoulders rise as the palms turn up |
| `cheer_on` | Two small fist pumps, the second softer |
| `grateful` | A hand over the heart, a short bow, then a smile as she looks up |
| `gentle_no` | One palm raised with a small head shake that settles into a tilt |
| `peace_sign` | A V beside her cheek with a wink as the hand reaches its peak |
| `pinky_promise` | A glance down at her little finger, a reach towards you and a nod |

For a new expression with a hand pose, register the cue and side in
[`handCues`](../../../web/src/avatar/expressions.ts). Use 1 for her left,
-1 for her right and 0 for both. The director reserves the arms through
the release, including a change to a face-only reaction. The mixer uses
the same entries to solve each wrist and the rig tests sample all three
seats with and without interruption.

Try starting **Speech** while a hand is raised. Speech controls the jaw
throughout. The speech gestures wait for the hands to settle. To check a
release mid-gesture, pause, trigger **aha**, step one second, then trigger
**side eye** and step through the drop.

### Ear and tail movement

In **Mood preview**, use **Arousal** (0 to 1) to vary the tempo and
**Valence** (-1 to 1) to shift the resting posture. **Reset** restores
0.4 and 0. The inspector accepts the same values through `animation_trigger`
with `kind` set to `arousal` or `valence`. These controls affect only the
lab. The app reads the existing mood updates, current reaction, activity,
energy and gaze. No new chat tags are needed.

Try **excited** at 0.95 arousal and 0.85 valence, then **frustrated**
at the same arousal and -0.85 valence. Watch the difference between a
lifted sweep and a short tip twitch. **Reading** and **thinking** quiet
the tail. **Hearing** perks the ears, with a slight delay at the tips.
Try **tail wag fast** followed immediately by **tail flick**. The wave
continues from the current pose. In both seats the arc stays low.

[The controller](../../../web/src/avatar/earTail.ts) returns per-ear
bend, tip bend and swivel in `frame.ears`, and six XYZ rotation offsets
in degrees in `frame.tail`. The mixer applies them over the authored poses.
When editing the rig, check all four joints per ear, the six tail joints,
and clearance from the legs and seat during interruptions.

### Quiet moments and stretching

After **Reset**, leave the cursor outside the stage. With the lab's fixed random
source, expect a slow blink and shoulder release around 9 seconds, an ear-led
glance around 29 seconds and a neck roll around 51 seconds. The application
varies the side, order and pauses. The idle layer yields to conversation,
directed attention, tiredness, gestures and reduced motion.

**Standing idles** lets you preview four movements after **Reset** with the
pointer off the stage. Try **brush hair** in portrait view to see a face lock
follow her fingers, **hold wrist** for a relaxed weight shift, **rub shoulder**
for two uneven passes over the opposite sleeve, and **tiptoe peek** from the
side to see her heels rise. The ankle follows an arc around the front of each
sole, with separate pivots for the shoes and slippers.

The lab inspector accepts `animation_trigger` with `{"kind":"idle","value":"brush_hair"}`,
`hold_wrist`, `rub_shoulder` or `tiptoe_peek` when standing. The same schedule
mixes these movements into ordinary quiet time and keeps them clear of the
hand-on-hip pose. Speech, a new activity or a change of seat releases the pose
from its current position. Reduced motion suppresses these habits.

When seated, Aiko mixes four more habits into the same quiet intervals.
She turns her wrist to check her nails, taps a little rhythm on her thigh,
rests her cheek on her knuckles or presses down on her legs to sit up and
settle again. In the chair she can swing a lower leg. On the cushion she
keeps her shins in place and flexes a foot instead. The seated wave blends
in as the arm rises so the hand can leave a cheek rest smoothly.

For a quick preview, choose **Reset**, then **sit** or **sit crossed**. Leave
the cursor outside the stage. Once she lands, use **Seated idles** or send
`animation_trigger` with `{"kind":"idle","value":"cheek_rest"}`. The other values
are `check_nails`, `lap_rhythm` and `settle_in`. The controls are available only
while she can start a quiet moment. Try **talk** during a hold to check the
release. These previews are local to the lab and use the same poses as automatic
idles. They do not add chat actions or change her world activity.

**Motion → stretch** raises both arms for 5.6 seconds in the current pose.
**State → stretching** simulates the world activity, standing up first.
The director performs one stretch per activity and lowers the arms when
conversation interrupts. It also offers `stretch` to chat and live voice
when the active 3D rig has free hands. These movements never change world state.

### Conversation

Under **State**, try **listening** for an open mic, then **hearing** for
active speech. After a second choose **pause in speech** to see a small
dip and blink. The lab supplies synthetic input. In the app, the 3D
controller reads a flag for partial speech recognition, the input meter
and the current listening posture. The meter alone cannot start a nod.
Try each **Backchannel** while listening. The same seven hints used by
voice chat drive small, silent reactions with a short cooldown.

Choose **thinking**. Her eyes move first. On a longer wait she may bring
a fingertip to her chin, lift it slightly and settle again. She lowers it
even if the wait continues. The gesture has a 15 to 25 second cooldown.
Choose **talk** or **hearing** mid-reach to check the release. **Reset**
starts a fresh sequence. The inspector exposes the offsets in `frame.turn`.
Reduced motion and the live `hold_still` and `give_space` postures suppress
the conversation layer. Speech retains control of the jaw.

### Tea, laughter and listening

Try **State → making tea** or **Motion → sip tea**. The first simulates one
tea activity. The second keeps the current seated or standing pose. Pause
around four seconds and orbit to see the cup tilt around the lips. Choose
**listening** mid-sip to bring her attention back and lower the cup. Look
for one ear to lift a fraction before the other when she starts listening.

**Reaction → amused** can prompt a brief giggle after a quiet pause. A
cooldown prevents repeated laughter. **Motion → giggle** lets you preview
the gesture directly. Speaking, reading, a lollipop or busy hands take
priority over both gestures. Chat and live voice can request `sip_tea`
or `giggle` while the 3D display offers them. The animation plays silently
and does not consume any tea in the world.

The cup and book share one prop joint. The mixer solves the grip in prop
space, keeping the cup upright until it reaches the mouth. The vertex
shader keeps the tea level during the tilt. Check the lip target and
wrist paths in `rig.test.ts` after changing the face or finger geometry.

## Inspect through MCP

Run `inspector.py` as a local stdio server from an MCP client. The project virtual environment needs Playwright and the MCP Python package. Chrome is the default browser. A sample client configuration follows.

```json
{
  "mcpServers": {
    "aiko-animation": {
      "command": "F:/Projects/assistant/.venv/Scripts/python.exe",
      "args": ["F:/Projects/assistant/tools/rig-studio/animation-lab/inspector.py"]
    }
  }
}
```

This process owns a fresh headless browser, separate from the visible lab and Aiko's debug server. Its requests are restricted to the lab origin. One session keeps its pose between calls. No MCP registration is required to use the page.

| Tool | Example arguments | Result |
| --- | --- | --- |
| `animation_status` | `{}` | Command vocabulary, renderer, currently available native actions, current layers and browser diagnostics |
| `animation_trigger` | `{"kind":"pause","value":"on"}` | Freeze the 3D clock |
| `animation_trigger` | `{"kind":"motion","value":"sit"}` | Start sitting |
| `animation_frame` | `{"angle":0,"advance_seconds":2.5}` | Hold the seated pose and return a PNG |
| `animation_trigger` | `{"kind":"motion","value":"rest_chin"}` | Start hand support |
| `animation_trigger` | `{"kind":"motion","value":"rub_eyes"}` | Trigger a two-handed eye rub |
| `animation_trigger` | `{"kind":"speech","value":"compare"}` | Present two alternatives with the hands |
| `animation_trigger` | `{"kind":"speech","value":"stop"}` | End simulated speech |
| `animation_trigger` | `{"kind":"state","value":"reading"}` | Start a seated reading activity |
| `animation_frame` | `{"angle":60,"advance_seconds":1.5}` | Inspect hand placement from the side |

Use `{"kind":"reset"}` to clear the study. A positive advance pauses playback. The tools do not accept paths, scripts, URLs or arbitrary model parameters. An unavailable native gesture raises an error. The status frame also includes the latest rejection reason.

## Repeat the checks

```powershell
web/node_modules/.bin/tsc -p tools/rig-studio/animation-lab
.venv/Scripts/python.exe tools/rig-studio/animation-lab/check.py
.venv/Scripts/python.exe tools/rig-studio/animation-lab/bundle_check.py
.venv/Scripts/python.exe tools/rig-studio/animation-lab/activity_check.py
.venv/Scripts/python.exe tools/rig-studio/animation-lab/gaze_check.py
.venv/Scripts/python.exe tools/rig-studio/animation-lab/arm_check.py
.venv/Scripts/python.exe tools/rig-studio/animation-lab/mcp_check.py
.venv/Scripts/python.exe scripts/run_tests.py tests/test_avatar_actions.py tests/test_bundled_avatar.py
npm --prefix web test -- src/avatar src/live2d
```

Pass `--film` to `activity_check.py` with FFmpeg on PATH to save a silent 24 fps
preview to `tools/rig-studio/private/animation-checks/Aiko-activities.mp4`.

The Docker checks use the container above. The intentional loss of the WebGL context
should log one fallback warning. The bundle check serves the built lab and actual
avatar routes on a temporary loopback port with a synthetic session. Captures go
to `tools/rig-studio/private/animation-checks`. Vitest reads the packaged model
directly and checks the illustrated outfit, both fits, leg contact, arm lengths
and elbow movement. No private study or running assistant is required for Vitest.
