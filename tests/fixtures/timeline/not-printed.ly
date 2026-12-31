\version "2.27.6"
% A NullVoice that carries lyrics, a grace note, a percent repeat, and a
% verse with one more syllable than its melody has notes.
\score {
  <<
    \new Staff <<
      \new Voice = "v" { c'4 \grace d'8 e'4 \repeat percent 2 { f'4 } }
      \new NullVoice = "n" { c'2 c'2 }
    >>
    \new Lyrics \lyricsto "n" { one two three }
  >>
}
