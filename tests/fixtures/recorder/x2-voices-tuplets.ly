\version "2.27.6"
% Two voices by \\, a voice entering mid-bar, spacer rests, nested tuplets.
\score {
  \new Staff \relative c'' {
    << { c4 d e f | g1 } \\ { s2 c,4 d | e1 } >> |
    \tuplet 3/2 { c8 \tuplet 5/4 { d32 e f g a } b8 } c2. |
  }
}
