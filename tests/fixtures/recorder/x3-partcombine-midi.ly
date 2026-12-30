\version "2.27.6"
% Part-combined voices, a NullVoice carrying lyrics, and a \midi-only score.
\score {
  \new Staff \partCombine \relative c'' { c4 d e f } \relative c'' { a4 b c c }
}
\score {
  <<
    \new NullVoice = "a" { c'4 c' c'2 }
    \new Staff { c'2 c'2 }
    \new Lyrics \lyricsto "a" { one two three }
  >>
}
\score {
  \new Staff { d'1 }
  \midi { }
}
