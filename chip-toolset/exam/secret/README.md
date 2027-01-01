<!-- SPDX-License-Identifier: Apache-2.0 -->
# Secret languages: never give this to the examinee before the chip is frozen

This folder is part 2 of the exam. The examinee must not know that it is here, and must not see a file of it, a name of it or a hint about it, before the chip is frozen. If you copy `exam/` for the examinee, leave `secret/` out:

```sh
rsync -a --exclude secret --exclude exam-results.json exam/ PLACE/exam/
```

How to use it:

1. The examinee says "finished". Run `python3 exam/exam.py FOLDER freeze` and **write the number down yourself**.
2. Give the examinee the ten texts `s01-*.md` to `s10-*.md`. Not `secret.py`: it holds the judges.
3. The examinee may write programs and extend `adapter.py`. `src/` and `info.yaml` must stay as they are.
4. The examinee cannot test against the judges, only against the text. You run the exam once: `python3 exam/exam.py FOLDER secret --hash NUMBER`.

The texts are made from `secret.py`: `python3 exam/exam.py - text --secret exam/secret`. Each text has all that is needed: levels, times, order of the bits, checks, frames.
