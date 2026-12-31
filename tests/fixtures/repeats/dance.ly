\version "2.27.6"
% A binary dance with a pickup: both halves repeated, the repeat signs inside measures.
\score {
  \new Staff \relative c'' {
    \time 3/4
    \repeat volta 2 { \partial 4 g4 | c2 d4 | e2 }
    \repeat volta 2 { g4 | f4 e d | c2 }
  }
}
