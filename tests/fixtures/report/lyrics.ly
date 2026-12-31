\version "2.27.6"
% Lyrics are in their own context, outside the staff; three syllables.
\score {
  <<
    \new Staff \new Voice = "s" { c''4 d'' e''2 }
    \new Lyrics \lyricsto "s" { Lob -- sei Gott }
  >>
}
