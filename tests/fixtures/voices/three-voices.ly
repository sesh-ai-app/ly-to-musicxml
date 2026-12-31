\version "2.27.6"
% Three voices, with a chord in the top voice against a moving middle line.
\score {
  \new Staff <<
    \new Voice { \voiceOne <e'' g''>2 f''2 }
    \new Voice { \voiceThree c''4 d'' e'' f'' }
    \new Voice { \voiceTwo g'1 }
  >>
}
