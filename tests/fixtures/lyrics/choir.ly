\version "2.27.6"
% A chorale texture: each part with its own lyrics, alto and tenor sharing a NullVoice aligner.
\score { <<
  \new ChoirStaff <<
    \new Staff \with { instrumentName = "Soprano" } \new Voice = "s" { c''4 d'' e''2 }
    \new Lyrics \lyricsto "s" { A -- men, A }
    \new Staff \with { instrumentName = "Alto" } <<
      \new NullVoice = "align" { c'4 c' c'2 }
      \new Voice { g'4 g' g'2 }
    >>
    \new Lyrics \lyricsto "align" { Lob, Ehr und }
  >>
>> }
