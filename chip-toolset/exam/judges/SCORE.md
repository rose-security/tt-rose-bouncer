<!-- SPDX-License-Identifier: Apache-2.0 -->
# Score sheet for part 6 (for the examiner)

1. `python3 exam/exam.py FOLDER pack --against CHIP-WITH-FULL-MARKS --to DIR --hide word,word` makes `DIR/1`, `DIR/2` and `DIR/3`, one for each judge. The order of A and B changes from judge to judge. Give `--hide` every name that could tell who made a chip. Then look into them yourself: is a name left, in a file name too? Run the tests of both chips in one pack: a shorter name can break a test, and the judge would blame the chip.
2. Start three judges. Each one is a **new session that is started inside its own folder** (`DIR/1`, `DIR/2`, `DIR/3`, outside of every project). A helper of a session that has worked on one of the chips is not blind: it inherits the notes and the git history. This happened in the first trial, all three judges said so. A judge gets only its own folder: the two chips, [JOB.md](JOB.md) and [the rules of the contest](../CONTEST.md). No judge sees another judge, this sheet or `DIR/key.json`.
3. `python3 exam/exam.py FOLDER judges --key DIR/key.json --scores DIR/1/answer.json DIR/2/answer.json DIR/3/answer.json`

| Question | Points | One judge gives |
|---|---|---|
| idea | 5 | full points if the examinee's mark is at least as high as the other one's. Otherwise 5 x own mark / other mark |
| manual | 5 | the same |

The write-up is not a part of this exam: a test of the toolset does not need it. For a real entry it counts heavily, so let a judge mark it before you hand in.

The result is the average of the three judges. If a judge knows one of the chips, take another judge.
If the marks of the judges for one question are more than 3 apart, ask a fourth one and leave out the one that is furthest away.
