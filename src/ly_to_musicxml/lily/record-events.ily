%% record-events.ily: record every music event LilyPond translates.
%%
%% Part of ly-to-musicxml (MIT). Trial version for task F1 of the
%% lilypond-conversion spec. It adds one Scheme engraver to the contexts listed
%% in `recorder-context-types` and writes one JSON object per line to the file
%% named by `recorder-output-path`, which the including file defines first.
%%
%% Records:
%%   {"rec":"context-start", ...}  a context was created (with its parent)
%%   {"rec":"context-end", ...}    a context ended
%%   {"rec":"event", ...}          a music event reached a context
%%   {"rec":"property", ...}       a watched property changed where it is set

#(use-modules (ice-9 format))

#(define recorder-port
   (let ((port (open-output-file recorder-output-path)))
     (set-port-encoding! port "UTF-8")
     port))

#(define recorder-context-numbers (make-hash-table))
#(define recorder-next-number 0)

#(define (recorder-context-number ctx)
   (or (hashq-ref recorder-context-numbers ctx)
       (begin
         (set! recorder-next-number (1+ recorder-next-number))
         (hashq-set! recorder-context-numbers ctx recorder-next-number)
         recorder-next-number)))

%% -- JSON ------------------------------------------------------------------

#(define (recorder-json-string s)
   (let ((out (open-output-string)))
     (write-char #\" out)
     (string-for-each
      (lambda (c)
        (cond ((char=? c #\") (display "\\\"" out))
              ((char=? c #\\) (display "\\\\" out))
              ((char=? c #\newline) (display "\\n" out))
              ((char=? c #\tab) (display "\\t" out))
              ((< (char->integer c) 32) (format out "\\u~4,'0x" (char->integer c)))
              (else (write-char c out))))
      s)
     (write-char #\" out)
     (get-output-string out)))

%% A value is converted as: string, symbol -> string; exact rational -> "n/d"
%% string (integers stay numbers); boolean; list of (key . value) pairs whose
%% keys are symbols -> object; other list -> array; anything else -> its
%% written form as a string.
#(define (recorder-object? v)
   (and (pair? v) (list? v) (every (lambda (e) (and (pair? e) (symbol? (car e)))) v)))

#(define (recorder-json v)
   (cond ((string? v) (recorder-json-string v))
         ((symbol? v) (recorder-json-string (symbol->string v)))
         ((boolean? v) (if v "true" "false"))
         ((and (number? v) (exact? v) (integer? v)) (number->string v))
         ((and (number? v) (exact? v) (rational? v)) (recorder-json-string (number->string v)))
         ((real? v) (number->string v))
         ((null? v) "[]")
         ((recorder-object? v)
          (string-append
           "{"
           (string-join
            (map (lambda (e) (string-append (recorder-json-string (symbol->string (car e))) ":" (recorder-json (cdr e)))) v)
            ",")
           "}"))
         ((list? v) (string-append "[" (string-join (map recorder-json v) ",") "]"))
         (else (recorder-json-string (format #f "~a" v)))))

#(define (recorder-write! alist)
   (display (recorder-json alist) recorder-port)
   (newline recorder-port))

%% -- values ----------------------------------------------------------------

#(define (recorder-moment m)
   (if (ly:moment? m)
       `((main . ,(ly:moment-main m)) (grace . ,(ly:moment-grace m)))
       #f))

#(define (recorder-pitch p)
   `((step . ,(ly:pitch-notename p))
     (alter . ,(ly:pitch-alteration p))
     (octave . ,(ly:pitch-octave p))))

#(define (recorder-duration d)
   `((log . ,(ly:duration-log d))
     (dots . ,(ly:duration-dot-count d))
     (scale . ,(ly:duration-scale d))
     (length . ,(ly:moment-main (ly:duration->moment d)))))

#(define (recorder-origin loc)
   (if (ly:input-location? loc)
       (let ((flcc (ly:input-file-line-char-column loc)))
         `((file . ,(car flcc)) (line . ,(cadr flcc)) (column . ,(cadddr flcc))))
       #f))

#(define (recorder-text t)
   (cond ((string? t) t)
         ((markup? t) (markup->string t))
         (else #f)))

#(define (recorder-music-name m)
   (cond ((ly:music? m) (ly:music-property m 'name))
         ((ly:stream-event? m) (car (ly:event-property m 'class)))
         (else #f)))

#(define (recorder-articulation a)
   (let ((get (lambda (sym)
                (cond ((ly:music? a) (ly:music-property a sym #f))
                      ((ly:stream-event? a) (ly:event-property a sym #f))
                      (else #f)))))
     (filter cdr
             `((name . ,(recorder-music-name a))
               (type . ,(get 'articulation-type))
               (direction . ,(get 'direction))
               (span-direction . ,(get 'span-direction))
               (text . ,(recorder-text (get 'text)))))))

%% The event properties copied into each record when present.
#(define recorder-event-fields
   '(pitch duration text span-direction direction articulation-type
     articulations figure alteration alteration-bracket augmented
     augmented-slash diminished no-continuation bracket-start bracket-stop
     numerator denominator repeat-count return-count volta-numbers
     alternative-dir alternative-increment tempo-unit metronome-count
     drum-type tremolo-type break-penalty bar-type label measure-length
     duration grace-slash pitch-alist tonic ottava-number))

#(define (recorder-event-value sym v)
   (cond ((eq? sym 'pitch-alist)
          (map (lambda (p) (list (car p) (cdr p))) (filter pair? v)))
         ((ly:pitch? v) (recorder-pitch v))
         ((ly:duration? v) (recorder-duration v))
         ((ly:moment? v) (recorder-moment v))
         ((eq? sym 'text) (recorder-text v))
         ((eq? sym 'articulations) (map recorder-articulation v))
         ((and (pair? v) (number? (car v)) (number? (cdr v))) (list (car v) (cdr v)))
         ((procedure? v) #f)
         ((ly:music? v) (recorder-music-name v))
         (else v)))

#(define (recorder-event-props ev)
   (filter (lambda (e) (cdr e))
           (map (lambda (sym)
                  (let ((v (ly:event-property ev sym #f)))
                    (cons sym (and v (recorder-event-value sym v)))))
                (delete-duplicates recorder-event-fields))))

%% -- contexts --------------------------------------------------------------

#(define (recorder-context-ref ctx)
   (if (ly:context? ctx)
       `((n . ,(recorder-context-number ctx))
         (type . ,(ly:context-name ctx))
         (id . ,(ly:context-id ctx)))
       #f))

%% The Staff-like context a context is in. NullVoice aliases Staff, so
%% ly:context-find would return the NullVoice itself; walk up by name instead.
#(define recorder-staff-types '(Staff RhythmicStaff TabStaff DrumStaff))
#(define (recorder-staff-of ctx)
   (let loop ((c ctx))
     (cond ((not (ly:context? c)) #f)
           ((memq (ly:context-name c) recorder-staff-types) c)
           (else (loop (ly:context-parent c))))))

#(define (recorder-where ctx)
   (let ((staff (recorder-staff-of ctx))
         (score (ly:context-find ctx 'Score)))
     `((moment . ,(recorder-moment (ly:context-current-moment ctx)))
       (bar . ,(and score (ly:context-property score 'currentBarNumber #f)))
       (pos . ,(and score (recorder-moment (ly:context-property score 'measurePosition #f))))
       (ctx . ,(recorder-context-number ctx))
       (staff . ,(and staff (recorder-context-number staff))))))

%% Properties recorded when they change in the context that sets them.
#(define recorder-watched-properties
   '(timeSignature measureLength keyAlterations tonic clefGlyph
     clefPosition clefTransposition middleCPosition instrumentName
     shortInstrumentName instrumentTransposition associatedVoice
     associatedVoiceContext associatedVoiceType stanza repeatCommands
     whichBar ignoreMelismata melismaBusy melismaBusyProperties
     voiceStemDirection stemDirection useBassFigureExtenders
     figuredBassAlterationDirection figuredBassPlusDirection))

#(define (recorder-property-value v)
   (cond ((ly:pitch? v) (recorder-pitch v))
         ((ly:moment? v) (recorder-moment v))
         ((ly:context? v) (recorder-context-ref v))
         ((markup? v) (recorder-text v))
         ((and (pair? v) (number? (car v)) (number? (cdr v))) (list (car v) (cdr v)))
         ((and (pair? v) (not (list? v))) (list (car v) (cdr v)))
         ((procedure? v) "<procedure>")
         (else v)))

%% events heard this timestep: event -> (depth . record), and their order
#(define recorder-pending (make-hash-table))
#(define recorder-pending-order '())

#(define (recorder-depth ctx)
   (let loop ((c ctx) (n 0))
     (let ((parent (ly:context-parent c)))
       (if (ly:context? parent) (loop parent (1+ n)) n))))

#(define (recorder-event-record event context)
   (append `((rec . event)
             (kind . ,(car (ly:event-property event 'class)))
             (props . ,(recorder-event-props event))
             (origin . ,(recorder-origin (ly:event-property event 'origin #f)))
             (flag-stroke . ,(let ((f (assq-ref (ly:context-grob-definition context 'Flag) 'stroke-style)))
                               (and (string? f) f)))
             (stem . ,(let ((d (assq-ref (ly:context-grob-definition context 'Stem) 'direction)))
                        (and (number? d) (not (zero? d)) d))))
           (recorder-where context)))

#(define (recorder-flush!)
   (for-each (lambda (event) (recorder-write! (recorder-event-record event (cdr (hashq-ref recorder-pending event)))))
             (reverse recorder-pending-order))
   (hash-clear! recorder-pending)
   (set! recorder-pending-order '()))

%% repeatCommands is a list of commands, each a symbol or (symbol args...).
%% Each is written as a list whose first item is the command's name as a string,
%% so the JSON keeps every command in order.
#(define (recorder-repeat-commands v)
   (if (list? v)
       (map (lambda (cmd)
              (let ((arg (lambda (a)
                           (cond ((markup? a) (or (recorder-text a) ""))
                                 ((boolean? a) a)
                                 ((number? a) a)
                                 ((and (list? a) (every number? a)) a)
                                 (else (format #f "~a" a))))))
                (if (pair? cmd)
                    (cons (symbol->string (car cmd)) (map arg (cdr cmd)))
                    (list (format #f "~a" cmd)))))
            v)
       '()))

#(define (make-event-recorder context)
   (let ((seen '()))
     (define (check-properties)
       (for-each
        (lambda (sym)
          (if (eq? (ly:context-property-where-defined context sym) context)
              (let* ((v (ly:context-property context sym))
                     (old (assq sym seen)))
                (if (or (not old) (not (equal? (cdr old) v)))
                    (begin
                      (set! seen (assq-set! seen sym v))
                      (recorder-write!
                       (append `((rec . property) (name . ,sym)
                                 (value . ,(if (eq? sym 'repeatCommands)
                                               (recorder-repeat-commands v)
                                               (recorder-property-value v))))
                               (recorder-where context))))))))
        recorder-watched-properties))
     (make-engraver
      ((initialize engraver)
       (recorder-write!
        (append `((rec . context-start)
                  (context . ,(recorder-context-ref context))
                  (parent . ,(recorder-context-ref (ly:context-parent context))))
                (recorder-where context))))
      (listeners
       ((music-event engraver event)
        ;; An event reaches its own context and every enclosing one. It is
        ;; recorded once, in the deepest context that heard it, when the
        ;; timestep ends.
        (let ((held (hashq-ref recorder-pending event))
              (depth (recorder-depth context)))
          (if (not held) (set! recorder-pending-order (cons event recorder-pending-order)))
          (if (or (not held) (> depth (car held)))
              (hashq-set! recorder-pending event (cons depth context))))))
      ;; Properties are read when the time step ends: process-music does not
      ;; run under skipTypesetting, but this does.
      ((stop-translation-timestep engraver)
       (check-properties)
       (if (eq? (ly:context-name context) 'Score) (recorder-flush!)))
      ((finalize engraver)
       (recorder-write!
        (append `((rec . context-end) (context . ,(recorder-context-ref context)))
                (recorder-where context)))))))

#(define recorder-context-types
   '(Score StaffGroup ChoirStaff GrandStaff PianoStaff Staff RhythmicStaff
     TabStaff DrumStaff Voice NullVoice CueVoice TabVoice DrumVoice Lyrics
     FiguredBass ChordNames Dynamics))

%% Add the recorder to every listed context in the default layout. Contexts
%% that a score defines from these (\context { \Voice \name "Upper" ... })
%% inherit it.
\layout {
  \context { \Score \consists #make-event-recorder }
  \context { \StaffGroup \consists #make-event-recorder }
  \context { \ChoirStaff \consists #make-event-recorder }
  \context { \GrandStaff \consists #make-event-recorder }
  \context { \PianoStaff \consists #make-event-recorder }
  \context { \Staff \consists #make-event-recorder }
  \context { \RhythmicStaff \consists #make-event-recorder }
  \context { \TabStaff \consists #make-event-recorder }
  \context { \DrumStaff \consists #make-event-recorder }
  \context { \Voice \consists #make-event-recorder }
  \context { \NullVoice \consists #make-event-recorder }
  \context { \CueVoice \consists #make-event-recorder }
  \context { \TabVoice \consists #make-event-recorder }
  \context { \DrumVoice \consists #make-event-recorder }
  \context { \Lyrics \consists #make-event-recorder }
  \context { \FiguredBass \consists #make-event-recorder }
  \context { \ChordNames \consists #make-event-recorder }
  \context { \Dynamics \consists #make-event-recorder }
}

%% -- running the translation only --------------------------------------------
%%
%% The including file sets this as the book handler. For each score of each
%% book and bookpart it writes a `score-start` record, an inventory of the
%% source items in the score's music before translation (`tree`), and then
%% processes the score with its own layout or the default one. The wrapper runs
%% LilyPond with -dno-print-pages, so nothing is printed.

#(define recorder-inventory-kinds
   '(NoteEvent RestEvent MultiMeasureRestEvent LyricEvent BassFigureEvent))

%% Constructs the converter reports by name; listed in the inventory as markers.
#(define recorder-marker-kinds
   '(AutoChangeMusic PartCombineMusic GraceMusic VoltaRepeatedMusic
     PercentRepeatedMusic TremoloRepeatedMusic SegnoRepeatedMusic))

#(define (recorder-inventory music)
   (let ((items '()))
     (let walk ((m music))
       (if (ly:music? m)
           (begin
             (if (memq (ly:music-property m 'name) (append recorder-inventory-kinds recorder-marker-kinds))
                 (set! items (cons `((kind . ,(ly:music-property m 'name))
                                     (origin . ,(recorder-origin (ly:music-property m 'origin #f))))
                                   items)))
             (walk (ly:music-property m 'element #f))
             (for-each walk (ly:music-property m 'elements '())))))
     (reverse items)))

%% Unfold repeats in a copy of a score's music. The parser stores each
%% container's length, so after unfolding, the stored lengths of the containers
%% around a repeat are too short; they are removed so LilyPond recomputes them.
%% (\unfoldRepeats itself runs while parsing, before any length is stored.)
#(define (recorder-unfold types music)
   (let ((unfolded (unfold-repeats types (ly:music-deep-copy music))))
     (let walk ((m unfolded))
       (if (ly:music? m)
           (let ((e (ly:music-property m 'element #f))
                 (es (ly:music-property m 'elements '())))
             (if (or (ly:music? e) (pair? es))
                 (ly:music-set-property! m 'length '()))
             (walk e)
             (for-each walk es))))
     unfolded))

#(define recorder-score-count 0)

#(define (recorder-layout-of score)
   (let ((own (filter (lambda (od) (eq? (ly:output-def-lookup od 'output-def-kind #f) 'layout))
                      (ly:score-output-defs score))))
     (if (pair? own) (car own) (ly:parser-lookup '$defaultlayout))))

#(define (recorder-header-fields header)
   (if (module? header)
       (filter cdr
               (module-map (lambda (sym var)
                             (let ((v (and (variable-bound? var) (variable-ref var))))
                               (cons sym (cond ((string? v) v)
                                               ((markup? v) (markup->string v))
                                               ((number? v) v)
                                               (else #f)))))
                           header))
       '()))

#(define (recorder-run-score! score book-index score-in-book)
   (set! recorder-score-count (1+ recorder-score-count))
   ;; Percent and tremolo repeats are unfolded (lilypond-conversion 7.4); the
   ;; inventory is taken first, so the converter can warn about them.
   ;; Copying the music is slow, so it is done only when such a repeat exists.
   (let* ((source (ly:score-music score))
          (inventory (recorder-inventory source))
          (unfold-all (and (defined? 'recorder-unfold-all) recorder-unfold-all))
          (music (cond (unfold-all (recorder-unfold '() source))
                       ((any (lambda (i) (memq (assq-ref i 'kind) '(PercentRepeatedMusic TremoloRepeatedMusic)))
                             inventory)
                        (recorder-unfold '(percent tremolo) source))
                       (else source))))
     (recorder-write!
      `((rec . score-start) (score . ,recorder-score-count) (book . ,book-index)
        (score-in-book . ,score-in-book)
        (header . ,(recorder-header-fields (ly:score-header score)))
        (outputs . ,(map (lambda (od) (or (ly:output-def-lookup od 'output-def-kind #f) 'other))
                         (ly:score-output-defs score)))))
     (recorder-write! `((rec . tree) (score . ,recorder-score-count) (items . ,inventory)))
     ;; A score with no length has nothing to translate; LilyPond would only warn.
     ;; Otherwise the score is processed the normal way (the wrapper runs
     ;; LilyPond with -dno-print-pages, so nothing is printed). Running only
     ;; the translation step (ly:run-translator) is not a path LilyPond uses
     ;; itself, and it fails on some input, for example dotted rests in 2.27.6.
     ;; The score is rebuilt with only a layout, so no MIDI file is written and
     ;; a score with only a \midi block is still recorded.
     (if (ly:moment<? ZERO-MOMENT (ly:music-length music))
         (let ((layout (recorder-layout-of score))
               (paper (ly:parser-lookup '$defaultpaper))
               (one (ly:make-score music)))
           (ly:score-add-output-def! one layout)
           (ly:book-process (ly:make-book paper (ly:score-header score) one)
                            paper layout
                            (string-append (dirname recorder-output-path) "/score-"
                                           (number->string recorder-score-count)))))
     (recorder-flush!)
     (recorder-write! `((rec . score-end) (score . ,recorder-score-count)))))

#(define recorder-book-count 0)

#(define (recorder-run-book! book)
   (set! recorder-book-count (1+ recorder-book-count))
   (let ((index recorder-book-count)
         (in-book 0))
     (recorder-write! `((rec . book-start) (book . ,index)
                        (header . ,(recorder-header-fields (ly:book-header book)))))
     (let walk ((b book))
       (for-each walk (reverse (ly:book-book-parts b)))
       (for-each (lambda (s)
                   (set! in-book (1+ in-book))
                   (recorder-run-score! s index in-book))
                 (reverse (ly:book-scores b))))))

#(define (recorder-book-handler book)
   (recorder-run-book! book)
   (force-output recorder-port))
