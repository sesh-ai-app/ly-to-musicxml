\version "2.27.6"
% Spacer rests, a multi-measure rest, and music in two voices one after another.
\score {
  \new Staff {
    \new Voice { c'4 s2 d'4 | R1*2 | }
    \new Voice { e'1 }
  }
}
