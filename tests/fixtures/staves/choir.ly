\version "2.27.6"
% Four voices in a ChoirStaff, each named, and a voice that moves to another part's staff.
\score {
  \new ChoirStaff <<
    \new Staff = "s" \with { instrumentName = "Soprano" shortInstrumentName = "S." } { c''1 }
    \new Staff = "a" \with { instrumentName = "Alto" } { g'2 \change Staff = "s" e''2 }
    \new Staff = "t" \with { instrumentName = "Tenore" } { \clef "treble_8" e'1 }
    \new Staff = "b" \with { instrumentName = "Basso" } { \clef bass c1 }
  >>
}
