\version "2.27.6"
% An organ piece: manuals in a PianoStaff and the pedal on its own staff, in a StaffGroup.
\score {
  \new StaffGroup <<
    \new PianoStaff \with { instrumentName = "Manual" } <<
      \new Staff { c''1 }
      \new Staff { \clef bass e1 }
    >>
    \new Staff \with { instrumentName = "Pedal" } { \clef bass c,1 }
  >>
}
