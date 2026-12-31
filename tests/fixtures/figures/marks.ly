\version "2.27.6"
% Figures placed above the staff (before it), with brackets, slashes, plus signs
% and naturals, and an empty group.
\score { <<
  \new FiguredBass \figuremode { <[6]>4 <7! 5/>4 <6\+ 4\\>4 <_>4 | <5- [3]>1 }
  \new Staff { \clef bass a4 b c' d' | e1 }
>> }
