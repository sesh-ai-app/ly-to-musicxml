\version "2.27.6"
% A continuo line with figures below it: extenders, a figure change over a held
% bass note, accidentals alone and with numbers, a rest in the figures.
\score { <<
  \new Staff { \clef bass \time 4/4 c2 d | e1 | f2 g, | c1 }
  \new FiguredBass \figuremode {
    \bassFigureExtendersOn
    <_>2 <6>2 | <6 4>2 <5 3>2 | <6 5>2 <_+>2 | r1
  }
>> }
