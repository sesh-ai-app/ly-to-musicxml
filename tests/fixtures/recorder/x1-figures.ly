\version "2.27.6"
% Continuo with figures: accidentals, a slashed figure, brackets, an empty
% group, extenders, and a figure change over a held bass note.
\score {
  <<
    \new Staff \relative c { \clef bass c2 d | e1 | f2 g }
    \new FiguredBass \figuremode {
      \bassFigureExtendersOn
      <6>4 <6 4+>4 <_+>2 | <6 5>2 <6 5>2 | <[6]>4 <_>4 <7 5/>2
    }
  >>
}
