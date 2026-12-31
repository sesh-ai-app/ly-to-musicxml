\version "2.27.6"
% Melismas by slur, tie, \melisma and "_" placeholders; hyphens; an extender over a tied note.
\score { <<
  \new Voice = "v" \relative c'' { c4( d) e~ e | f \melisma g a \melismaEnd b | c2 b4 a | g1 }
  \new Lyrics \lyricsto "v" { Ky -- ri -- e __ e -- lei _ son }
>> }
