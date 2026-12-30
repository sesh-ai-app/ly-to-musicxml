\version "2.27.6"
% Tempo, dynamics, hairpins, text, a tuplet and a final barline.
\score {
  \new Staff \relative c'' {
    \tempo "Adagio" 4. = 40
    \time 6/8
    c4.\p\< \tuplet 3/2 { d8 e f } d8 |
    g2.\f\!^"dolce" \bar "|."
  }
}
