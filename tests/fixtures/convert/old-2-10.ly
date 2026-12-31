\version "2.10.0"
% Written for this test in LilyPond 2.10 syntax: set-octavation (removed in 2.12),
% beatGrouping (which convert-ly can't convert), and an included file in the same
% old syntax with no \version of its own.
\include "parts/old-melody.ily"
\score {
  \new Staff { \set Score.beatGrouping = #'(2 2) \melody }
}
