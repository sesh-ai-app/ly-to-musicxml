\version "2.27.6"
% Two parts with different rhythms: the part combiner writes them as two voices.
\score {
  \new Staff \partCombine { c''2 d''4 e'' } { a'4 b' c''2 }
}
