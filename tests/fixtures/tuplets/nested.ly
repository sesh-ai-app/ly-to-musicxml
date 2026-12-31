\version "2.27.6"
% A quintuplet inside a triplet, a plain triplet, and triplets in two voices at once.
\score { \new Staff \relative c'' {
  \tuplet 3/2 { c8 \tuplet 5/4 { d32 e f g a } b8 } c2. |
  \tuplet 3/2 { c8 d e } d4 c2 |
  << { \tuplet 3/2 { e8 f g } a4 b2 } \\ { \tuplet 3/2 { c,4 d e } f2 } >> |
} }
