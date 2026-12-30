\version "2.27.6"
% A score that defines its own Voice-like and Staff-like contexts.
\layout {
  \context { \Voice \name "Upper" \alias "Voice" }
  \context { \Staff \accepts "Upper" }
}
\score {
  \new Staff <<
    \new Upper = "u" \relative c'' { c4 d e f }
    \new Voice = "l" \relative c' { c2 g }
  >>
  \layout { }
}
