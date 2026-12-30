\version "2.27.6"
% A voice that moves to the lower staff and back.
\score {
  \new PianoStaff <<
    \new Staff = "up" \relative c'' {
      c8 b a g \change Staff = "down" f e d c |
      \change Staff = "up" c'1
    }
    \new Staff = "down" { \clef bass s1 | c1 }
  >>
}
