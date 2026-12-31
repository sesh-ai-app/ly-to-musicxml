\version "2.27.6"
% Keys with modes, and clefs read from LilyPond's clef properties.
\score {
  \new Staff {
    \key g \major \clef alto c'1 |
    \key d \minor \clef "treble_8" c'1 |
    \key d \dorian \clef "bass^8" c'1 |
    \key bes \major \clef soprano c'1
  }
}
