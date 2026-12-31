\version "2.27.6"
% A voice that moves to the lower staff and back, and \autoChange.
\score {
  \new PianoStaff <<
    \new Staff = "up" { c''4 b' \change Staff = "down" a g | \change Staff = "up" c''1 }
    \new Staff = "down" { \clef bass s1 | c1 }
  >>
}
\score {
  \new PianoStaff \autoChange { c'4 g a' e | c''1 }
}
