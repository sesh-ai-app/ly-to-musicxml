\version "2.27.6"
% Two verses with stanza numbers, German text, an elision, ignoreMelismata.
\score { <<
  \new Voice = "s" \relative c'' { \time 3/4 g4 a( b) | c2. }
  \new Lyrics \lyricsto "s" { \stanza "1." Grü -- ße __ dich }
  \new Lyrics \lyricsto "s" { \stanza "2." \set ignoreMelismata = ##t Je~ich lie -- be }
>> }
