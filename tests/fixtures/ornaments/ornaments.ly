\version "2.27.6"
% Ornaments, articulations, a fermata shape, trill lines (one with a sharp trill
% pitch), the four kinds of grace notes, and an \afterGrace.
\score { \new Staff {
  c''4\trill c''\prall c''\mordent c''\turn | c''\reverseturn c''\prallprall c''\upprall c''\prallmordent |
  c''\staccatissimo c''\marcato c''\espressivo c''\shortfermata |
  c''2\startTrillSpan d''2\stopTrillSpan | \pitchedTrill e''2\startTrillSpan fis'' g''2\stopTrillSpan |
  \grace { d''16 e'' } c''4 \acciaccatura e''8 d''4 \appoggiatura f''8 e''4 \slashedGrace g''8 f''4 |
  \afterGrace c''2 { d''16 e'' } c''2
} }
