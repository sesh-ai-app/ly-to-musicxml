\version "2.27.6"
% A cantata texture: soprano and continuo in a StaffGroup, figures written after
% the continuo staff and before nothing; and figures inside a staff.
\score { <<
  \new Staff \with { instrumentName = "Soprano" } { r4 c''8 d'' e''2 }
  \new Staff \with { instrumentName = "Continuo" } { \clef bass c4 e g c }
  \new FiguredBass \figuremode { s4 <6>4 <6 4>8 <5 3>8 s4 }
>> }
\score { \new Staff << \new Voice { \clef bass c2 d } \new FiguredBass \figuremode { <5>2 <6>2 } >> }
