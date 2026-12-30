\version "2.27.6"
% A pickup, a repeat with two endings, then a second repeat three times.
\score {
  \new Staff \relative c'' {
    \time 3/4 \partial 4
    \repeat volta 2 {
      g4 | c2 d4 |
      \alternative {
        \volta 1 { e2 d4 | }
        \volta 2 { f2. | }
      }
    }
    \repeat volta 3 { a2 b4 | c2. }
  }
}
