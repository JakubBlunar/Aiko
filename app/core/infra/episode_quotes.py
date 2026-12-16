"""Source labels shared by episode answers and worker transcript projection."""

RECAP = "Here's the part I can confirm from TVmaze. "
SUBTITLES = 'The subtitles read "'


def quoted_answer(text: str) -> bool:
    return text.startswith(RECAP) or (text.startswith(SUBTITLES) and text.endswith('"'))
