\version "2.27.6"
% A single line, then two voices with << \\ >>, then the single line again.
\score {
  \new Staff \relative c'' {
    c1 |
    << { e4 d c2 } \\ { g2 a } >> |
    b1 |
  }
}
