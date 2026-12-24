"""A message about danger to life takes away the character and the jokes, for that message and for the ones after it. characters.py of the Mac app does this
(upstream/characters.py, since 0.17.1). Here are its names for the service, and how many of the earlier messages of a chat count."""
import pathlib, runpy

_CAST = runpy.run_path(str(pathlib.Path(__file__).resolve().parent.parent / 'upstream/characters.py'))
SERIOUS, danger = _CAST['SERIOUS'], _CAST['danger']
# The sentence that characters.prompt() ends with when it sees danger. It has no name of its own there.
GRAVE = 'Someone may be in danger. Drop the character and the jokes. Be warm and direct, encourage contacting local emergency services or a crisis line now and a trusted person nearby, and do not give any method.'
RECENT = 6   # as on the Mac


def prompt(cast, who, prefs, text, before=()):
    """What a character adds to one request. before: what the person wrote in the last messages."""
    return cast.prompt(who, prefs, text, before=before)
