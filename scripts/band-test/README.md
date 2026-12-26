# Band tests: tempo and beat on real guitar

Scores band tempo engines on labelled guitar takes (docs/BAND-PLAN.md, step 1). The recordings are not in the
repository: GuitarSet (zenodo.org/records/3371780: audio_mono-pickup_mix and annotation, CC BY 4.0) and
IDMT-SMT-Guitar V2 (zenodo.org/records/7544110, CC BY-NC-ND 4.0, evaluation only).

- `eval_tempo.py ENGINE --gset DIR --idmt DIR`: tempo Acc1/Acc2, beat F-measure of the beats the band would play,
  time until it plays, per source, part and genre. Engines read mono float32 at 48 kHz on stdin and print
  `lock <t> <bpm>`, `beat <t>` and `tempo <bpm>`.
- `old_eval.c`: today's band (jam/analysis.h). `new_eval.c`: the new tracker (jam/beat.h).
- `odf_dump.c` + `tempo_lab.py`: note-start features per take, and tempo decisions scored with leave one dataset,
  player or genre out (a decision learned from some people's takes is only counted on others').

Results so far (610 takes: 360 GuitarSet, 250 IDMT electric), Acc1 = the marked tempo within 4 %:

| | Acc1 | Acc2 | beat F |
|---|---|---|---|
| today's band | 54.6 % | 67.7 % | 0.454 |
| new tracker, first try (online) | 48.4 % | 74.8 % | 0.448 |
| comb + tempo preference, whole take | 69.7 % | | |
| + learned level choice, leave one dataset out | 50.8 % | | |
| + learned level choice, leave one player out | 72.8 % | | |

The right tempo is among the comb's candidates on 99.2 % of takes; what goes wrong is the level: half time (79),
two thirds (35, swing and shuffle), double (26), four thirds (16). Target: 95 % on unseen players, guitars and genres.
