\version "2.27.6"
% A repeat written once, shared by two staves; a segno repeat.
global = { \repeat volta 2 { s1 } \alternative { { s1 } { s1 } } }
\score { \new PianoStaff << \new Staff << \global { c''1 d'' e'' } >> \new Staff << \global { \clef bass c1 d e } >> >> }
\score { \new Staff { \repeat segno 2 { c'1 } d'1 } }
