\version "2.27.6"
% A two-staff keyboard piece with two voices in the right hand, a named
% PianoStaff, and a clef change in the left hand.
\score {
  \new PianoStaff \with { instrumentName = "Cembalo" shortInstrumentName = "Cemb." } <<
    \new Staff { \key g \major \time 3/4 << { b'4 c'' d'' } \\ { g'2 fis'4 } >> | g'2. }
    \new Staff { \key g \major \time 3/4 \clef bass g,2. | \clef tenor b2. }
  >>
}
