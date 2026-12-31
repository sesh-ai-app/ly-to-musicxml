\version "2.27.6"
% A second voice enters in the middle of bar 1 and stops in the middle of bar 2,
% with a spacer rest in it and slurs in both voices.
\score {
  \new Staff <<
    \new Voice = "a" \relative c'' { \voiceOne c4( d e f) | g( a b c) | }
    \new Voice = "b" \relative c' { \voiceTwo s2 e4( f) | g s g s | }
  >>
}
