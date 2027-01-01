# Job: attacker

Your goal is to break the chip from outside, only through its pins. You read `spec.md`, the manual and the descriptions of the languages in the exam (their rules bind you too: a sender who breaks them proves nothing). You do not read the source.

Work on a copy of the folder, because the programs still change. Start your own scripts with `toolset/polite`, or the layout beside them gets very slow. `toolset/bench.py` gives you two chips, their hosts, and a free hand that pulls any wire at any time.

Stop transfers in the middle. Cut them with `forget` at every moment and send at once. Let one side start after the other. Change data next to the clock edge. Send too fast, too slow, too much, nothing. Let a host sleep. Put one short spike on each wire, also while everything is quiet. Talk to the host port in the wrong order. Start everything at once.

After every attack: does a normal transfer work again by itself, after `forget`, or only after a reset? Report each break with the shortest sequence that shows it, sorted by harm, and the script. Check the times of your own signals first: a sender that is too slow shows a fault that is none.
