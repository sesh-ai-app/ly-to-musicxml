\version "2.27.6"
% A dynamic in the lower voice while the upper voice holds a whole note,
% and a clef change while both voices hold notes.
\score {
  \new Staff <<
    \new Voice { \voiceOne c''1 | c''1 | }
    \new Voice { \voiceTwo e'2 g'\p | e'2 \clef alto g'2 | }
  >>
}
