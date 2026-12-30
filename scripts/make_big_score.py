"""Throwaway trial helper for task F1: write the generated 400-bar, four-voice score
used for the runtime measurement (25,600 sixteenths, random pitches, seed 1).

    python scripts/make_big_score.py > /some/tmp/big.ly
"""

import random

random.seed(1)
NAMES = "cdefgab"


def line(octave: str, bars: int) -> str:
    out = []
    for _ in range(bars):
        out.append(" ".join(f"{random.choice(NAMES)}{octave}16" for _ in range(16)))
        out.append("|")
    return "\n".join(out)


BARS = 400
print(
    f"""\\version "2.27.6"
\\score {{
  \\new PianoStaff <<
    \\new Staff << {{ \\voiceOne {line("''", BARS)} }} \\\\ {{ \\voiceTwo {line("'", BARS)} }} >>
    \\new Staff {{ \\clef bass << {{ \\voiceOne {line("", BARS)} }} \\\\ {{ \\voiceTwo {line(",", BARS)} }} >> }}
  >>
  \\layout {{ }}
}}"""
)
