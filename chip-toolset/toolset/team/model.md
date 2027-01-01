# Job: the model

You write `model/`: the chip again, as a fast program in C++ or Python with C, from `spec.md` alone. **Do not read `src/`.** If you copy a mistake of the chip, nobody finds it.

- One step of the model is one clock of the chip. Same pins, same names for the registers in the spec.
- The exam can run on your model instead of the chip: `exam.py PROJECT known --model`. It needs `model/model.hpp` in the form that `exam/model/Vdut.h` describes.
- Ready early is better than complete: the language helpers start on your model at minute 12.
- Fast: at least 10 million clocks per second, so that long tests take seconds.

- Check yourself: a self test with values worked out by hand, then plant 20 mistakes into a copy. Every one must be found.

Every place where the spec allows two readings goes to the lead at once.
