\version "2.27.6"
% A voice that moves to the lower staff.
\score {
  \new PianoStaff <<
    \new Staff = "up" { c''4 b' \change Staff = "down" a g }
    \new Staff = "down" { \clef bass s1 }
  >>
}
