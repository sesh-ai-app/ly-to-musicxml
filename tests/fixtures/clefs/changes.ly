\version "2.27.6"
% A clef change inside a bar, and one on the lower staff of a keyboard part
% while the upper staff holds a note.
\score { \new PianoStaff <<
  \new Staff { c''2 \clef alto c'2 | c'1 }
  \new Staff { \clef bass c4 d \clef tenor e f | c'1 }
>> }
