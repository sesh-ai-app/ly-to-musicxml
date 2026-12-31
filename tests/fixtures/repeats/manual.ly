\version "2.27.6"
% Repeats and endings set by hand with repeatCommands, as old Mutopia files do.
\score {
  \new Staff {
    c'1 \set Score.repeatCommands = #'(start-repeat) d'1
    \set Score.repeatCommands = #'((volta "1.")) e'1
    \set Score.repeatCommands = #'((volta #f) (volta "2.") end-repeat) f'1
    \set Score.repeatCommands = #'((volta #f)) g'1
  }
}
