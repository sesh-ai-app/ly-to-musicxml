\version "2.27.6"
% Two endings, then a repeat played three times with three endings, the first shared.
\score {
  \new Staff {
    \repeat volta 2 { c'1 } \alternative { { d'1 } { e'1 } }
    \repeat volta 3 { f'1 } \alternative { \volta 1,2 { g'1 } \volta 3 { a'1 } }
    b'1 \bar "|."
  }
}
