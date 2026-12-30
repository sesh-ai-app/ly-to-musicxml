\version "2.27.6"
% Grace kinds in one voice, while a second staff changes clef at the same moment.
\score {
  <<
    \new Staff \relative c'' {
      c4 \grace { d16 } c4 \acciaccatura e8 d4 \appoggiatura f8 e4 |
      \slashedGrace g8 f1
    }
    \new Staff \relative c {
      \clef bass c2 \clef tenor c'2 | c1
    }
  >>
}
