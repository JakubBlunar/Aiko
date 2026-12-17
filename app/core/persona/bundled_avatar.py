"""Runtime assets and behavior profile for installs without Cubism files."""

from pathlib import Path

from app.core.persona.avatar_profile import (
    AvatarProfile,
    ExpressionRef,
    MotionRef,
    _build_reaction_affect_targets,
    _build_reaction_mapping,
)

ASSETS = Path(__file__).parent / "models" / "aiko"
RIG = ASSETS / "aiko.json.gz"
LICENSE = ASSETS / "LICENSE.md"
# Digest of the decompressed bytes. Change together with the reviewed model.
REVISION = "887962063bcf9db783fe194bd785338c0b228e94de1241490b05e558e1722b65"


def available() -> bool:
    return RIG.is_file() and LICENSE.is_file()


def supports_native(profile: AvatarProfile | None) -> bool:
    # No Cubism entry on a standalone Aiko install. A missing profile
    # or a different Cubism character cannot use Aiko's action vocabulary.
    return getattr(profile, "entry_filename", None) in ("", "Alexia.model3.json")


def native_profile() -> AvatarProfile:
    # Preserve the event names used by reaction previews and the session's
    # gesture dispatcher. Native actions and outfits need no Cubism files.
    names = "bbt dyj h k lh lzx mj sq wh xxy y yf yfmz yjys1 yjys2 zs1"
    features = (
        "pajamas pajamas_hooded day_clothes blush sweat dizzy stars question cry "
        "angry_marks grin lollipop eyeglasses head_sunglasses eye_color_a eye_color_b "
        "crossed_arms cat_tail cat_ears body_angle_y body_angle_z breath wink tail_wag ear_wiggle"
    )
    expressions = [ExpressionRef(name, "") for name in names.split()]
    capabilities = {"has_" + name: True for name in features.split()}
    return AvatarProfile(
        display_name="Aiko",
        entry_filename="",
        cubism_version=0,
        expressions=expressions,
        motions={
            "default": [MotionRef("dh", "")],
            "Tap": [MotionRef(name, "") for name in ("nod", "shake", "bow")],
        },
        capabilities=capabilities,
        reaction_mapping=_build_reaction_mapping(
            expressions=expressions, capabilities=capabilities,
        ),
        reaction_affect_targets=_build_reaction_affect_targets(),
    )
