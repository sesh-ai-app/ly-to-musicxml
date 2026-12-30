\version "2.27.6"
% Melismas by slur, tie, \melisma and "_", a hyphenated word, an extender,
% two verses, a stanza number, an elision and non-ASCII text.
\score {
  <<
    \new Voice = "s" \relative c'' {
      \time 4/4
      c4( d) e e~ | e f \melisma g a \melismaEnd | b2 c
    }
    \new Lyrics \lyricsto "s" {
      \stanza "1." Grü -- ße __ dich _ Je~ich lieb
    }
    \new Lyrics \lyricsto "s" {
      \stanza "2." O Haupt voll Blut und Wun -- den
    }
  >>
}
