\version "2.27.6"
% \addlyrics, a Lyrics context with its own durations, and \set associatedVoice
% (which takes effect one syllable later, as LilyPond documents).
\score { << \new Staff { c'4 d' e'2 } \addlyrics { Lob -- sei Gott } >> }
\score { << \new Staff { c'4 d' e'2 } \new Lyrics \lyricmode { Ein2 fe4 } >> }
\score { <<
  \new Staff << \new Voice = "a" { \voiceOne c''2 d'' } \new Voice = "b" { \voiceTwo a'4 b' c'' d'' } >>
  \new Lyrics \lyricsto "a" { Al \set associatedVoice = "b" le -- lu }
>> }
