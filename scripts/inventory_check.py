"""Throwaway trial check for task F1: read record_events.py JSON output on stdin and
list every source item in each score's inventory that was never translated.

    python scripts/record_events.py tests/fixtures/recorder/q3-lyricsto.ly | python scripts/inventory_check.py
"""
import json, sys, collections
recs=[json.loads(l) for l in sys.stdin if l.startswith('{')]
kinds={'NoteEvent':'note-event','RestEvent':'rest-event','MultiMeasureRestEvent':'multi-measure-rest-event','LyricEvent':'lyric-event','BassFigureEvent':'bass-figure-event'}
for tree in [r for r in recs if r['rec']=='tree']:
    s=tree['score']
    seen=set(); inscore=False
    for r in recs:
        if r['rec']=='score-start': inscore = r['score']==s
        elif inscore and r['rec']=='event' and r.get('origin'):
            o=r['origin']; seen.add((r['kind'],o['file'],o['line'],o['column']))
    missing=[i for i in tree['items'] if (kinds[i['kind']],i['origin']['file'],i['origin']['line'],i['origin']['column']) not in seen]
    print(f"score {s}: {len(tree['items'])} source items, {len(missing)} never translated", [ (m['kind'], m['origin']['line'], m['origin']['column']) for m in missing])
