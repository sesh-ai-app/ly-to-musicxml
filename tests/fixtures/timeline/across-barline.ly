\version "2.27.6"
% A pickup, a half note across a barline, and a whole note that does not fit a 3/4 bar.
\score { \new Staff \relative c'' { \time 3/4 \partial 4 g4 | c2 d2 e2 | f2.~ f4 r2 | g1~ g2 | } }
