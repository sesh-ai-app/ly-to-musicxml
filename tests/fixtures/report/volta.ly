\version "2.27.6"
% Line 5 holds a volta repeat, which this version of the converter cannot write.
\score {
  \new Staff \relative c'' {
    c4 d \repeat volta 2 { e f } |
    g1 |
  }
}
