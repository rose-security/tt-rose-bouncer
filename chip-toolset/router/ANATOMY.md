# Anatomy of the detailed router (OpenROAD "drt", also called TritonRoute)

Source read: The-OpenROAD-Project/OpenROAD, branch master, commit `9851bd08a81c` (29 December 2026), folder `openroad/drt`.
The rule checker moved in December 2026. It is now in `openroad/drc/src/gc`, no longer in `drt/src/gc`.
Nothing was built or run. **Your installed program may be older** (A1 has a table of ages).

**Contents**
- Steps 1 to 19: what the router does, in the order it runs
- A. Telemetry that is already built in
- B. Where the time can go
- C. The ten strongest "why?" questions
- D. Sources, and what I could not find out

**Where a statement comes from**
- **[code]** = I read it in the code.
- **[log]** = I saw it in one old log of our own chip: 4 processors, 9 router runs, 5 hours 3 minutes together.
- **[paper]** = a paper says it. **[PR]** = a change proposal in the project says it, with numbers from its author.
- **[guess]** = my own conclusion. Not tested.

**Why a step exists**
- **PHYSICS** = physics or a factory rule forces it.
- **ALGORITHM** = this way of solving it needs it. Another way might not.
- **HABIT** = a tuning number or a custom.

**Words**

| Word | Meaning |
|---|---|
| wire (in the code: net) | one electrical connection between 2 or more pins |
| pin | the metal spot on a cell where a wire must arrive |
| layer | one floor of metal. Wires on one floor mostly run in one direction |
| via | a small metal plug between two floors. Like stairs |
| track | a painted lane on a floor, where a wire may run |
| grid cell (gcell) | a square of about 15 tracks. The unit of the plan |
| plan (guide) | the rough path from the global router: "this wire goes through these cells, on these floors" |
| tile (worker, clip) | the piece of chip that one processor works on alone, usually 7x7 grid cells |
| mistake (marker, DRV) | a place where a factory rule is broken |
| round (iteration) | one pass over the chip |
| rule checker (GC) | the part that finds mistakes |

---

## The whole thing on one page

| Step | Name | Runs how often | Share of the first run in our log |
|---|---|---|---|
| 1 | choose via shapes | once | under 1 % |
| 2 | pin access | once per program run | 2 % (275 s) |
| 3 | read the plan | once | 0 % |
| 4 | rule tables | once | 0 % |
| 5 | track assignment | once | 0.1 % (16 s) |
| 6-7 | round 0: draw every wire | once | 20 % |
| 8 | rounds 1 and 2: draw again | 2 times | 33 % |
| 9 | repair rounds, method "optimization" | 9 times here | 23 % |
| 10 | method "guides tiles" | 5 times here | 2 % |
| 10 | method "stubborn tiles" | 3 times here | **19 %** |
| 11-17 | what happens inside every tile | in every round | (inside the numbers above) |
| 18-19 | connection check, end | after every round | under 1 % |

The first run took 11,482 s and 20 rounds.

---

## Step 1. Choose the via shapes

1. **What:** The factory offers many shapes of stairs between two floors. The router sorts them and picks **one** per floor pair. It uses this one almost everywhere. *Like a builder who orders one type of door for the whole house.*
2. **Why:**
   - PHYSICS: a via needs a metal rim around it, so the shape matters.
   - ALGORITHM: one fixed shape keeps the search simple. The search never asks "which stairs?".
   - HABIT: the sort order.
3. **Without it:** the search would have to try many shapes at every point.
4. **Numbers:** Only shapes with 1 plug are used. Order: default shapes first, then narrow rim, then rim along the lane, then small area. The paper lists a similar order. It calls it something to replace "in a future work" [paper]. No measured reason given.
5. **Where:** `io/io_parser_helper.cpp`: `initDefaultVias`, `getViaRawPriority`. By hand: `detailed_route_set_default_via`.
6. **How often:** once. Very fast.

## Step 2. Pin access

1. **What:** For every pin it looks for good landing spots. It tries a spot, puts a via there, and asks the rule checker "is this legal?". Then it picks a set of spots per cell that do not disturb each other, and then a set per row of cells. *Like deciding where the plug fits before you pull the cable.*
2. **Why:**
   - PHYSICS: pins are tiny. Many spots break a rule. Neighbour pins are very close.
   - ALGORITHM: the later search needs fixed end points.
   - HABIT: the number of spots, the order of trying.
3. **Without it:** the search would find out about bad landings only at the end, again and again.
4. **Numbers:**

| Number | Meaning | Reason |
|---|---|---|
| 3 | spots wanted per pin (`-min_access_points`) | [paper]: too few leaves no choice, too many gives bad choices. The exact 3 is not explained |
| 0, 1, 2, 3 | price of a spot: on the lane, between lanes, middle of the pin, edge of the pin | [paper]: prefers lanes |
| 10 | tries to find sets of spots per cell | no reason given |
| 5 lanes | size of the area that is checked around a spot | no reason given |

   A student project went from 3 to 2 spots. Pin access fell from 136 s to 51 s, and the chip could still be finished [paper, one chip].
5. **Where:** `pa/FlexPA.cpp` (`main`, `prep`), `pa/FlexPA_acc_point.cpp` (`genPinAccess`, `isViaViolationFree`), `pa/FlexPA_acc_pattern.cpp`, `pa/FlexPA_row_pattern.cpp`, `pa/FlexPA_unique.cpp`.
6. **How often:** once per program run. Work = number of **different** cells x pins x spots x one rule check. The same cell type with the same position to the lanes is done only once. Parallel: yes, cell by cell, then row by row. In our log: 188 different cells, 1,386 pins, 275 s on 4 busy processors.

## Step 3. Read the plan from the global router

1. **What:** It reads the rough path of every wire. It cuts and joins the pieces until they form one clean chain from pin to pin, and removes loops. *Like cleaning up the directions of a navigation app before you drive.*
2. **Why:** ALGORITHM. Nothing in physics needs a plan. It splits a huge problem: first "which streets", then "which lane".
3. **Without it:** each tile would not know which wires must pass through it. So tiles could not work alone.
4. **Numbers:** The size of a grid cell is not chosen here. It is the most common width in the plan. About 15 lanes [paper]. Up to 4 attempts to join a broken plan; no reason given.
5. **Where:** `io/GuideProcessor.cpp`: `readGuides`, `buildGCellPatterns`, `genGuides`.
6. **How often:** once, wire by wire, in parallel. Under a second in our log.

## Step 4. Rule tables and safety borders

1. **What:** It asks before the start: "how close may two vias be, on the same wire?" and "how soon may a wire turn after a via?". The answers go into small tables. It also calculates how wide the border around a tile must be. *Like a cheat sheet next to the exam.*
2. **Why:**
   - PHYSICS: the distances come from the factory rules.
   - ALGORITHM: asking the full rule checker at each search step would be far too slow.
3. **Without it:** a wire could break a rule with itself, and the search would not notice.
4. **Numbers:** all from the factory file. Since December 2026 the border is calculated for each layer from its rules. The default numbers in the code are 2,000 and 500 database units.
5. **Where:** `rp/FlexRP_prep.cpp` (`prep`), `io/io_parser_helper.cpp` (`initSafeDists`).
6. **How often:** once. Tiny.

## Step 5. Track assignment

1. **What:** Each long straight piece of the plan gets one lane. Nothing is really drawn yet. *Like giving each car a lane number before the highway starts.*
2. **Why:** ALGORITHM. In round 0 all tiles work at the same time, and neighbours cannot talk. So somebody must fix **where a wire crosses the border between two tiles**. That is the main use. In round 0 the tile throws the pieces inside away and keeps only the crossing points [code].
3. **Without it:** the pieces of neighbour tiles would not meet.
4. **Numbers:**

| Number | Meaning | Reason |
|---|---|---|
| 50 cells | width of a strip | [paper]: "to reduce the problem size" |
| 2 passes | assign, then improve once | [paper]: follows an older paper |
| 0.05, then 32 | price of a conflict in pass 1 and pass 2 | no reason given |
| 1 | tries per piece and pass | no reason given |
| 8 | most processors it uses | no reason given |

5. **Where:** `ta/FlexTA.cpp` (`main`, `initTA_helper`), `ta/FlexTA_assign.cpp` (`assign`, `assignIroute_bestTrack`).
6. **How often:** once. Strips run in parallel. Our chip has only 5 upright and 2 flat strips, so more processors do not help. 16 s, so it does not matter.

---

## Step 6. The timetable of the rounds

1. **What:** A fixed table with 65 lines. Line N says how round N works: tile size, shift, tries per wire, prices, and which wires are redrawn. *Like a school timetable. It does not ask how the pupils are doing.*
2. **Why:** HABIT. The table has no comment that explains it.
3. **Without it:** something else would have to decide what to do next. The code only reacts a little (step 10).
4. **Numbers** (function `strategy`):

| Rounds | Tile | Tries per wire | Price near other wires | Price at a mistake | What is redrawn |
|---|---|---|---|---|---|
| 0 | 7x7 | 3 | 8 | 0 | all |
| 1-2 | 7x7 | 3 | 8 | 8 | all |
| 3-9 | 7x7 | 8 | 8 | 32 | wires with mistakes |
| 10-16 | 7x7 | 8 | 16 | 32 | wires with mistakes |
| 18-24 | 7x7 | 8 | 32 | 32 | wires with mistakes |
| 26-32 | 7x7 | 8 | 64 | 64 | wires with mistakes |
| 34-40 | 7x7 | 8 | 128 | 128 | wires with mistakes |
| 42-48 | 7x7 | 16 | 128 | 128 | wires with mistakes |
| 50-56 | 7x7 | 32 | 256 | 256 | wires with mistakes |
| 58-64 | 7x7 | 64 | 512 | 512 | wires with mistakes |
| 17, 25, 33, 41, 49, 57 | 7, 5, 3, 3, 3, 3 | 8 | 8 | 32 | **all** wires in tiles with mistakes ("shake it up") |
| 23, 30, 37, 44, 51, 58 | 7x7 | as around it | 8 | 32 | wires with mistakes and their neighbours |

   Where the numbers come from:
   - 7x7: tested in the first paper, from 3x3 to 11x11, **on one test chip only**. Bigger tiles left fewer mistakes, but the search took longer. 7x7 was "a decent tradeoff" [paper].
   - The first paper used 7 rounds, with tries 1, 4, 4, 4, 4, 4, 4. Today: 65 rounds, with 3 / 8 / 16 / 32 / 64. I found no reason for the change.
   - 8 and 32 (`ROUTESHAPECOST`, `MARKERCOST`): no reason given.
5. **Where:** `dr/FlexDR.cpp` (`strategy`, `main`), `drt-global.h`.
6. **How often:** one line per round. The rounds run strictly one after the other. Each needs the result of the one before.

## Step 7. Round 0: draw everything

1. **What:** Every tile starts empty. It knows the pins inside it and the crossing points on its border. It draws all its wires, one after the other, and repairs what it can. *Like a crossword team: everybody fills one square of the puzzle alone.*
2. **Why:** ALGORITHM. Somebody has to make a first version. Doing it in tiles makes it parallel.
3. **Without it:** nothing to repair.
4. **Numbers:** 3 tries per wire. Price for mistakes 0, because no mistake is known yet. In our log it took 2,325 s and left 47,538 real mistakes. The log says 55,524. The difference of 7,986 are notes "please look here again" (step 18), not broken rules.
   A student project used 1 try instead of 3: round 0 fell from 263 s to 128 s, mistakes rose from 38,294 to 56,646. The whole job was still faster together with its other changes [paper, one chip].
5. **Where:** `FlexDR::optimizationFlow`, `FlexDRWorker::main`.
6. **How often:** once per router run, over **all** tiles. Parallel: a quarter of the tiles at a time (step 11).

## Step 8. Rounds 1 and 2: draw again

1. **What:** The tile borders move. Then each tile throws away **all** its wires and draws them again. *Like repainting the whole room because the corner is ugly.*
2. **Why:** ALGORITHM: mistakes at tile borders can only be fixed when the border moves. But redrawing the **good** wires too is HABIT.
3. **Without it:** mistakes at the borders of round 0 stay. But the repair rounds move the borders too. An open proposal in the project replaces these two rounds with one targeted round. Its author calls this "the main speedup source". Price: +0.4 % wire length, +1.5 % vias [PR 11868].
4. **Numbers and surprises:**
   - Round 1 visits **every** tile, also the perfect ones. The code writes "1 mistake" where there are 0, so that no tile is skipped [code].
   - A perfect tile may then be replaced by a version with up to 5 mistakes [code, step 17]. This is only so when the whole chip is drawn new, not in a repair of an existing one.
   - Round 2 skips tiles without mistakes. So "3 full redraws" is not exact: it is 2 full ones and 1 partial one.
   - Our log: 3,739 s for both. Mistakes: 47,538 -> 34,445 -> 33,018. Round 2 cost 30 minutes and removed 4 %.
   - The first **repair** round after them took 1,173 s and went from 33,018 to 4,233.
5. **Where:** `FlexDRWorker::initMarkers`, `shouldEnd`.
6. **How often:** 2 times. When wires exist already (repair after a small change), only new wires are redrawn. But the tiles are still visited.

## Step 9. The repair rounds

1. **What:** From round 3 on, only wires that touch a mistake are pulled out and drawn again. Tiles without mistakes are skipped. The plan of the global router no longer counts: leaving it is free. *Like a teacher who only gives back the wrong exercises.*
2. **Why:** ALGORITHM. A repair in one place can break something nearby. So it needs several rounds.
3. **Without it:** the chip cannot be made.
4. **Numbers:** 8 to 64 tries per wire. The prices rise, so that breaking a rule gets more and more expensive. No reason for the exact steps.
5. **Where:** `FlexDR::searchRepair`, `FlexDRWorker::route_queue`.
6. **How often:** until 0 mistakes, or until round 64. Work depends on the number of tiles **with** mistakes. With few such tiles most processors wait. In our log the busy processors fell from 3.9 to 1.1.

## Step 10. The three methods, and the "stubborn tiles"

1. **What:** Before each repair round the router picks a method.
   - **optimization:** the normal checkerboard. Always used with more than 100 mistakes.
   - **guides tiles:** long thin tiles that follow the plan of the wire with the mistake. For mistakes that sit exactly on tile borders.
   - **stubborn tiles:** each place with a mistake gets **up to 45 workers** at the same time. 5 positions of the tile x 3 prices for wires x 3 prices for mistakes. The best result wins. *Like giving the same hard puzzle to 45 people.*
   - **skip:** nothing changed and nothing helped, so do nothing.
2. **Why:** ALGORITHM: the search is greedy, it can get stuck. Other prices give other results. HABIT: 45, 100, and the factors.
3. **Without it:** the last few mistakes may never go away.
4. **Numbers:**

| Number | Meaning | Reason |
|---|---|---|
| 100 mistakes | below this: guides or stubborn | no reason given |
| x1, x0.5, x2 | the prices that are tried | no reason given |
| 5 positions | mistake in the middle, or at one of the 4 sides | a comment explains the balance, not the 5 |
| 10 x start + 20 | a worker with more mistakes than this stops early (since 18 December 2026) | a real case: a worker ran 30 to 49 minutes, and its result was thrown away [PR 12138] |

5. **Where:** `dr/FlexDRFlow.cpp` (`determineNextFlow`), `FlexDR::stubbornTilesFlow`, `guideTilesFlow`, text in `doc/RoutingFlow.md`.
6. **How often:** Our log: 4 stubborn rounds in the first two runs took 4,131 s. That is 23 % of **all** router time, for fewer than 100 mistakes. Parallel: yes, all 45. But all must finish, also when one has already solved it [code].

---

# Inside a tile

## Step 11. Cutting into tiles, and moving the borders

1. **What:** The chip is cut into squares of 7x7 grid cells. The tiles get 4 colours, like a checkerboard with 4 colours. All tiles of one colour work at the same time. Next round, the cut is shifted by 1 to 6 cells. *Like tiles on a floor: you never work on two tiles that touch.*
2. **Why:**
   - ALGORITHM: two neighbours may not change the same place at the same time. With 4 colours this can never happen.
   - ALGORITHM: inside a tile, the points where wires cross the border are frozen. A mistake there cannot be fixed. So the border has to move.
   - PHYSICS: rules reach a small distance. So each tile also loads a border strip around it. It may look at the strip but not change it.
   - HABIT: the size 7 and the order of the shifts.
3. **Without it:** no parallel work, or workers that destroy each other's work.
4. **Numbers:**

| Number | Meaning | Reason |
|---|---|---|
| 7 | cells per side | one test chip [paper] |
| 0, -1 ... -6 | shifts | all 7 possible shifts of a 7-wide tile [guess] |
| 4 colours | groups | needed, so that neighbours never run together |
| 1,024 | most tiles per group | no reason given |
| +2, at most +18, then -0.2 per round | tiles grow in crowded areas | no reason given |
| 40 % | "crowded" = this share of lanes is used by wires that pass straight through | no reason given |

   **The growth can never happen on our chip** [code + guess]: it only looks at the 5th metal layer and higher. Our signal wires use Metal2 to Metal4.
5. **Where:** `FlexDR::optimizationFlow`, `createWorker`, `getBatchInfo`, `FlexDRWorker::identifyCongestionLevel`.
6. **How often:** every round. Our chip: 239 x 98 grid cells = 490 tiles, so about 122 per colour. **What stops parallel work:** 4 times per round everybody waits for the slowest tile. An open proposal starts the heavy tiles first. On a big chip with 64 processors it saves 23 % [PR 12791].

## Step 12. Which wire first, and pulling wires out

1. **What:** Each tile has a waiting line. The first wire is drawn and checked at once. If it hits another wire, the **other** wire goes to the end of the line to be drawn again. The new wire is only checked again [paper]. *Like people in a narrow corridor: the one who stood there first has to step aside.*
2. **Why:** ALGORITHM. Only one wire is drawn at a time, so the order matters. The line replaced an older way with fixed passes. The paper measured 33.5 % less time on average [paper].
3. **Without it:** two wires could push each other out forever. The limit of tries per wire stops that.
4. **Numbers and surprises:**
   - Tries per wire: 3 / 8 / 16 / 32 / 64 (step 6).
   - Clock wires resist being pulled out: 100 times (trunk) and 10 times (branch). Special wide wires: 3 times. No reason given.
   - **The start order is the alphabet** [code]. The router first sorts the wires with care: few pins inside and small area first. Then a second function sorts them again **by name** and throws the first order away. This came on 25 April 2026, in a change called "get all tests working in bazel". I think the goal was the same result on every computer [guess]. The first paper used "distance to the nearest mistake".
   - So the options `-or_seed` and `-or_k` do nothing now. Our flow passes `-or_seed 42`. That never did anything, because `-or_k` is 0 by default.
5. **Where:** `dr/FlexDR_maze.cpp`: `route_queue_main`, `mazeIterInit_sortRerouteNets`. `dr/FlexDR_init.cpp`: `route_queue_init_queue`, `route_queue_update_queue`, `getBlockObjectSortKey`, `canRipup`.
6. **How often:** wires in the tile x tries. Not parallel inside a tile: wire 2 must see wire 1.

## Step 13. The search for a path (A*)

1. **What:** The tile is a 3D grid: lanes in both directions, and floors. The search starts at one pin. It always continues at the most promising point: price so far + a guess of the rest. It stops when it reaches the next pin. A wire with 5 pins needs 4 searches. *Like finding the way in a city with a map that shows tolls.*
2. **Why:** ALGORITHM. PHYSICS gives the grid: floors, lanes, directions. That it is a step-by-step search is a choice.
3. **Without it:** no wires.
4. **Numbers:** Price of one step = length x (1 + extras). See step 14. One via costs as much as 4 lanes of distance (`VIACOST`); no reason given.
   **The guess of the rest knows only distance** [code]. It knows nothing of tolls. In a crowded area each step costs at least 9 times more than the guess. Then the search spreads out in all directions, like water [guess].
   One measurement from the student project: 750 searches needed 6.04 million steps, so about 8,000 steps per search. One quarter of the steps was double work: 4.54 million were enough for exactly the same result [paper, one tile].
5. **Where:** `dr/FlexGridGraph_maze.cpp` (`search`, `expandWavefront`, `getEstCost`, `getNextPathCost`), `dr/FlexWavefront.h` (the sorted list), `dr/FlexGridGraph.cpp` (building the grid), `FlexDRWorker::routeNet`.
6. **How often:** wires x tries x (pins - 1). **This is the biggest part of all time:** 71 % in the paper of the authors, 67 to 77 % in the student project. Not parallel inside one search: the next step depends on the sorted list.

## Step 14. The prices, and how they fade

1. **What:** Every step in the grid has tolls. Near another wire: +8. Where a mistake was: +32. Near fixed metal: +8 and more. Outside the plan: +1. Against the direction of the floor: +2. *Like toll roads: nothing is forbidden, but it gets expensive.*
2. **Why:**
   - PHYSICS: distance rules between metal say **where** tolls are needed.
   - ALGORITHM: tolls instead of walls. A wire may cross another one. Then the other one must move. With walls the search could find no path at all.
   - HABIT: all the values.
3. **Without it:** wires would run into each other, and the same mistake would come back each time.
4. **Numbers and surprises:**

| Toll | Rounds 0-2 | Later | Reason |
|---|---|---|---|
| near another wire | 8 | up to 512 | no reason given |
| where a mistake was | 0, 8, 8 | 32 up to 512 | no reason given |
| near fixed metal | 8 | 16 up to 800 | no reason given |
| outside the plan | 1 | 0 | no reason given |
| wrong direction, or off the lane | 2 | 2 | no reason given |
| through a blocked place | one high fixed sum | the same | no reason given |

   - **The fading does not work as the table suggests** [code, recalculated]. The timetable has 0.95, later 0.99 and 0.999. It looks as if later rounds remember longer. But the memory is a whole number that starts at 10, and each step cuts off the decimals. So 10 -> 9 -> 8 ... -> 0, with all three values. **A mistake is forgotten after exactly 10 drawn wires.** Until then the toll is full, because only "is it above 0?" counts. The three values only differ when a place was hit 3 times or more.
   - In a tile with 50 wires in the line, the memory is gone before the same wire gets its next turn.
   - **Two tolls look swapped** [code + guess]. "Two vias too close" costs 2 x wire toll in rounds 0-2, and 2 x mistake toll later. "Turn too soon after a via" is the other way round. In round 0 the mistake toll is 0. So in round 0 a bad turn costs nothing.
5. **Where:** `drt-global.h`, `FlexGridGraph::getNodeEdgeCost`, `getNextPathCostImpl`, `FlexDRWorker::modPathCost`, `route_queue_markerCostDecay`, `FlexGridGraph.h` (`decayMarkerCostPlanarByIdx`).
6. **How often:** tolls are updated at every wire that is pulled out or drawn. The fading runs after every drawn wire.

## Step 15. The rule checker

1. **What:** After each drawn wire it checks this wire against everything near it: too close, touching, too thin, too small, line ends, via distances. At the end of the tile it checks **all** wires of the tile once more. *Like a spell checker that runs after each word, and once over the whole page at the end.*
2. **Why:** PHYSICS. Light and etching cannot make every shape. ALGORITHM: the tolls are only a quick guess, on purpose too careful. So a precise check is needed.
3. **Without it:** the router would think that it is finished, and the factory would refuse the chip.
4. **Numbers:** all distances come from the factory file.
5. **Where:** `openroad/drc/src/gc/FlexGC_main.cpp` (`main`, `checkMetalSpacing`, `checkMetalShape`, `checkCutSpacing`), `FlexGC_eol.cpp` (line ends), `FlexGC_init.cpp` (`updateGCWorker`).
6. **How often:** once per drawn wire, once per wire "to be checked again", and once per tile at the end. About 14 % of the time [paper], 13 to 22 % in the student project. It checks the **whole** wire in the tile, also the parts that did not change. The shape check runs twice each time: once to repair, once to report [code].

## Step 16. Patches

1. **What:** Some rules say "a piece of metal must have a minimum size". When a piece is too small, the router glues a little metal to it. *Like a coin under a table leg.*
2. **Why:** PHYSICS: very small pieces of metal may fall off or not print. ALGORITHM: the search does not know sizes. So it is repaired after the search.
3. **Without it:** many "minimum area" mistakes.
4. **Numbers:** the size comes from the factory file. Of two possible sides it takes the cheaper one.
5. **Where:** `routeNet_postAstarPatchMinAreaVio`, `FlexGCWorker::Impl::checkMetalShape_addPatch`, `patchMetalShape`, `writeGCPatchesToDRWorker`. Option `-clean_patches` removes patches that are no longer needed.
6. **How often:** after every search, and in every rule check. Small work.

## Step 17. Keep it or throw it away, and writing back

1. **What:** The tile compares: mistakes now against mistakes before. Then its result goes into the big database, or into the bin. *Like a new version of a text: you only save it if it is not worse.*
2. **Why:** ALGORITHM. A greedy search can make things worse. Writing back must happen one tile at a time, because the database is shared.
3. **Without it:** one bad tile could destroy the progress of a round.
4. **Numbers and surprises:**
   - Repair rounds: more mistakes than before = bin.
   - Rounds that redraw all wires: accepted with **up to 5 times** as many mistakes. No reason given. Perhaps on purpose, to shake things up [guess].
   - The router calls the result "best". But it saves only once, at the end. So it is the **last** result, not the best one on the way [code].
5. **Where:** `dr/FlexDR_end.cpp` (`shouldEnd`, `prepareEnd`, `endCommitSerial`), `FlexDR::endWorkersBatch`.
6. **How often:** once per tile. Preparing is parallel. The writing itself is not. On a big chip with 64 processors, a better version of this step saved 12 % of the time [PR 12880].

---

# After every round

## Step 18. Connection check

1. **What:** It follows every changed wire from pin to pin. It removes loops and dead ends, and joins pieces that lie on each other. Where it changed something, it leaves a note "please check here again". *Like pulling on every cable to see if it is plugged in.*
2. **Why:** PHYSICS: an open wire = a dead chip. ALGORITHM: tiles work alone, so loops and double pieces happen at their borders.
3. **Without it:** open or double wires would stay unnoticed.
4. **Numbers:** none that matter. The notes are counted as "violations" in the log (type "Recheck"). In our round 0 they were 7,986 of 55,524.
5. **Where:** `dr/FlexDR_conn.cpp`: `check`, `astar`, `finish`, `addMarker`.
6. **How often:** after each round, only for changed wires. Finding is parallel, changing is not. If a wire is really open, the program stops with error DRT-0206.

## Step 19. When does it stop?

1. **What:** It stops at 0 mistakes, or after round 64. `-droute_end_iter` sets an earlier end. Then it writes the wires and the report. *Like a kitchen timer with 65 minutes, and a bell when the cake is done.*
2. **Why:** 0 mistakes = PHYSICS. 65 rounds = HABIT.
3. **Without it:** it could run forever.
4. **Numbers:** 64 is the highest allowed. The code also has an `END_ITERATION` of 80, but the table ends at 64.
   There is **no** stop for "no progress since 10 rounds", and no time limit. It only skips a round when nothing changed.
   If the chip already has mistakes in the database, it starts at round 3 (since July 2026).
5. **Where:** `FlexDR::main`, `FlexDR::end`, `TritonRoute::endFR`.
6. **How often:** once per round.

---

## A. TELEMETRY THAT IS ALREADY BUILT IN

Telemetry = numbers that a program prints about itself while it works.

### A1. The short answer

This is the best set for "time and mistakes per tile and per round". It needs no rebuild [code]:

```tcl
set_debug_level DRT autotuner 1   ;# one line per tile: place, seconds, mistakes before, mistakes after
set_debug_level DRT workers 1     ;# one line per round: how many tiles were written back
detailed_route -output_drc drc.rpt -verbose 1   ;# plus all your usual flags
```

Start the program like this, to get the per-round numbers as a JSON file and a full log:

```sh
openroad -threads 8 -log route.log -metrics route.json -exit route.tcl
```

**Check the age of your program first** (`openroad -version`). When each thing was added to the code [code history]:

| Telemetry or behaviour | In the code since |
|---|---|
| groups `autotuner` (line per tile), `workers`, `snapshot`, `report`; `-single_step_dr`, `step_dr`; saving and replaying a tile; `drt::check_drc` | 2022 |
| `-drc_report_iter_step`, `-dump_last_worker` | 2023 |
| the "stubborn tiles" method | November 2024 |
| the "guides tiles" method, and the limit of 100 mistakes | December 2025 / January 2026 |
| start order of wires in a tile = by name | 25 April 2026 |
| resuming at round 3 when the chip already has mistakes in the database | July 2026 |
| stubborn tiles stop early when their mistakes explode | 18 December 2026 |
| three big speed-ups of the search and of writing back (see B3) | 19 to 28 December 2026 |

**What is NOT built in** [code]. No switch gives these. They need a small code change and a rebuild:
- how many steps one search takes;
- how long one wire takes;
- how many tries one wire needed;
- how much time goes to the search and how much to the rule checker;
- how long processors wait for the last tile of a group.

A7 says where to add them.

### A2. Debug groups

Switch on: `set_debug_level DRT <group> 1`. Switch off: the same with `0`. Level 1 is the only level in use.
A line looks like `[DEBUG DRT-<group>] ...`.
These are all the groups in the router. The rule checker (`openroad/drc`) has none.

| Group | When it prints | What it prints | File |
|---|---|---|---|
| `autotuner` | after every tile | `worker (x1 y1) (x2 y2) time T prev_#DRVs A curr_#DRVs B`. Place in micrometres, T in seconds with fractions, A and B are mistakes before and after | `dr/FlexDR.cpp`, `FlexDRWorker::main` |
| `autotuner` | only in "stubborn tiles" rounds, at some multiples of 50 routed wires | `Worker (...) drc cost C marker cost M: N markers after W routed nets (limit L)` | `dr/FlexDR_maze.cpp`, `route_queue_markersGrew` |
| `autotuner` | only when you replay one tile (A5) | `Init number of markers N` and `End number of markers N. Updated=true/false` | `FlexDR.cpp`, `TritonRoute.cpp` |
| `autotuner` | after every round | also **writes a file** with all mistakes: `<output_drc name>-<round>.rpt` | `FlexDR::reportIterationViolations` |
| `report` | after every round | only that same file, without the lines per tile | same |
| `workers` | after every round | `Number of work units = N.` = tiles written back | `FlexDR::searchRepair` |
| `snapshot` | after every round that leaves mistakes | writes the whole chip: `<snapshot_dir>/drt_iter<round>.odb`. Folder: `detailed_route_debug -snapshot_dir DIR` (default: current folder) | `FlexDR::main` |
| `pin_access` | during pin access | `Access point generation for <pin> did not meet: ...` | `pa/FlexPA_acc_point.cpp` |
| `io` | while reading the plan | `gcell2pin.size() = N` | `io/GuideProcessor.cpp` |
| `via_selection` | at start | why a via shape was ranked as it was | `io/io_parser_helper.cpp` |
| `safe_dist` | at start | how wide the border around a tile is, per layer | `io/io_parser_helper.cpp` |
| `widthViaMap` | at start | smallest distance between two via shapes | `rp/FlexRP_prep.cpp` |

**Traps in these numbers** [code]:
1. In rounds 0 and 1, `prev_#DRVs` is never 0. The code writes 1 when there are none (`FlexDRWorker::initMarkers`). It does that so that no tile is skipped. So a "1" there can mean "0".
2. Skipped tiles print a line too, with a time close to 0. This is useful: count them, and you know how many tiles had no work.
3. In a "stubborn tiles" round, 9 workers do the same box with different costs. So the same box comes 9 times or more. The `worker` line does not say which costs it had.
4. `Number of work units` is only counted in "optimization" rounds. In "guides tiles" and "stubborn tiles" rounds it shows an old number.
5. Lines come in the order in which tiles finish, not in the order of their place.

### A3. What the normal log already gives (`-verbose 1`, the default)

| Line | What it tells |
|---|---|
| `[INFO DRT-0195] Start 14th stubborn tiles iteration.` | round number and which of the three methods: `optimization`, `guides tiles`, `stubborn tiles` |
| `[INFO DRT-0200] Skipping iteration N` | this round did nothing |
| `Completing 30% with 11686 violations.` + `elapsed time = ...` | share of tiles done, and time since the start of the round |
| `[INFO DRT-0199] Number of violations = N.` + table | mistakes left, by rule and by layer |
| `[INFO DRT-0267] cpu time = .., elapsed time = .., memory = ..` | after pin access, plan reading, track assignment, preparation, and every round |
| `Total wire length`, `Total number of vias`, `Up-via summary` | after every round |
| `#stdCellGenAp`, `#stdCellValidViaAp`, `#unique instances`, ... | counts of pin access |
| `[INFO DRT-0184]` / `[INFO DRT-0186]` | wires placed in track assignment, and number of strips |
| `[INFO DRT-0501] Runtime: 123.45s` | everything together |

**How to read it:**
- cpu time divided by elapsed time = processors that were really busy. Example from an old log [log]: round 0 had 3.9, round 12 had 1.1.
- "Completing X% with N violations": N is **not live**. It is the count from before the current group of tiles started [code]. That is why the same number comes several times.
- These clocks show whole seconds only.

Other levels:
- `detailed_route -verbose 0`: almost silent.
- `detailed_route -verbose 2`: adds, for every tile, `start DR worker (BOX) (...)` and `time (INIT/ROUTE/POST) a b c`. This is the only built-in split inside a tile: preparing, routing, cleaning up. **Trap:** the time line has no place in it. With more than one thread you cannot say which tile it belongs to. Use one thread, or use the `autotuner` line. Track assignment prints the same kind of line: `time (INIT/ASSIGN/POST)`.

### A4. Files with numbers

| How to switch on | What you get |
|---|---|
| `openroad -metrics file.json` (when starting the program) | per round `route__drc_errors__iter:N` and `route__wirelength__iter:N`. At the end `route__drc_errors`, `route__wirelength`, `route__vias`, and the number of nets. **No times.** |
| `detailed_route -output_drc F` | all mistakes at the end: rule, layer, place, wires. Per round: use the next line |
| `detailed_route -output_drc F -drc_report_iter_step K` | the same file after every K-th round: `F-<round>.rpt`. Never for round 0. For round 0 use `set_debug_level DRT report 1` |
| `detailed_route -output_guide_coverage F.csv` | one line per wire, one column per layer: how many percent of the wire lie inside the plan of the global router. Last line: total. **No times.** |
| `detailed_route -output_maze F` | written only when the search finds no path at all. Then: all edges of the grid of that tile |
| `detailed_route_num_drvs` | returns the number of mistakes left. Good for scripts |

### A5. The best tools for experiments

**(1) Run the rounds by hand, with a stopwatch.** Then you choose every number of a round yourself.

```tcl
detailed_route -output_drc drc.rpt -single_step_dr      ;# pin access + track assignment, then stops
proc round {args} {
  set us [lindex [time {drt::step_dr {*}$args} 1] 0]
  puts "ROUND $args seconds [expr {$us/1e6}] mistakes [detailed_route_num_drvs]"
}
#      size offset tries shape marker fixed decay mode followGuide
round  7    0      3     8     0      8     0.95  1    true    ;# = round 0
round  7   -2      3     8     8      8     0.95  1    true    ;# = round 1
round  7   -5      3     8     8      8     0.95  1    true    ;# = round 2
round  7    0      8     8     32     16    0.95  0    false   ;# = round 3
drt::step_end                                                ;# writes the result back. Do not forget it
```

mode: 0 = only wires with mistakes, 1 = all wires, 2 = wires near mistakes, any other = only new wires.
The project's own test (`test/single_step.tcl`) says that this gives the same result as a normal run.
Differences to a normal run [code]: the tile does not grow in crowded areas, and wires that already exist are not protected in rounds 0 to 2.

**(2) Save one tile and replay it as often as you like.** This is the cheapest way to compare two versions of the search.

```tcl
# first program run: save the tiles of round 2 that touch this box (unit: database units, not micrometres)
detailed_route_debug -dump_dr -dump_dir /path/dump -iter 2 -box {67200 37800 117600 88200}
detailed_route ...
```

```tcl
# second, fresh program run (do NOT load a design before)
set_debug_level DRT autotuner 1
detailed_route_worker_debug -maze_end_iter 3 -drc_cost 8 -marker_cost 8 -follow_guide 1 -ripup_mode 1   ;# optional: other numbers
puts [time {detailed_route_run_worker -dump_dir /path/dump -worker_dir workerx67200_y37800 -drc_rpt w.rpt} 1]
```

- The first run writes `design.odb` and `init_router_cfg.bin` once. It also writes one folder `workerx<X>_y<Y>` per tile, with `worker.bin`, `viadata.bin`, `updates.bin` and `worker_router_cfg.bin`.
- Without `-box` it saves **every** tile of that round. `updates.bin` holds the wires of the whole chip, so each folder is big.
- Without `-iter` it saves round 0. Skipped tiles are not saved.
- The program stops with an error when a tile folder exists already. Use an empty folder.
- The time you measure around `detailed_route_run_worker` contains loading the chip. The replay prints mistakes, but no time of its own.
- Replays of the project itself: `test/gcd_nangate45_dump_worker.tcl` and `test/gcd_nangate45_test_worker.tcl`.

**(3) Time only the rule checker, on the whole chip.**

```tcl
puts [time {drt::check_drc -output_file full.rpt} 1]
drt::check_drc -output_file part.rpt -box {x1 y1 x2 y2}
```

**(4) Changing the order of the wires: `-or_seed` and `-or_k` do nothing in this version.** They swap wires in the waiting line of a tile. But since 25 April 2026 the line is sorted once more afterwards, by name (step 12). So the swaps are lost [code]. In a program from before that date they work, but only with both options: `detailed_route -or_seed 42 -or_k 1.0` makes as many swaps as there are wires in the tile. `-or_seed` alone makes 0 swaps, because `-or_k` is 0 by default.

### A6. All flags of `detailed_route_debug`

Command: `detailed_route_debug <flags>`, before `detailed_route`.
Most of them **draw pictures**. They need the graphical window (`openroad -gui` or `-web`). Without a window they do nothing [code]. With a window the router uses 1 thread.

| Flag | Needs the window? | What it does |
|---|---|---|
| `-dr` | yes | stops at every tile and every wire, and draws it. Also logs each wire, its pins and access points (DRT-0249, 0250, 0275) |
| `-maze` | yes | with `-dr`: also stops when the search changes the layer |
| `-net NAME` | yes | only this wire. The status line then says `Mid net: NAME searched N points` = **the only built-in count of search steps** |
| `-iter N` | for `-dr` yes, for `-dump_dr` no | start at round N, or save round N |
| `-box {x1 y1 x2 y2}` | no | only tiles that touch this box |
| `-pa`, `-pa_markers`, `-pa_edge`, `-pa_commit`, `-pin INST:PIN` | yes | pictures of pin access |
| `-ta` | yes | pictures of track assignment |
| `-write_net_tracks` | no | stores the result of track assignment in the database |
| `-dump_dr`, `-dump_dir DIR` | no | saves tiles (A5) |
| `-dump_last_worker` | no | saves tiles in every round, into one folder with a fixed name. I expect it to fail at the second tile, because the folder exists then [guess] |
| `-snapshot_dir DIR` | no | folder for the group `snapshot` |

Flags of `detailed_route` that change the work (not telemetry, but useful for experiments):
`-droute_end_iter N` (last round, 1 to 64), `-min_access_points N`, `-no_pin_access`, `-clean_patches`, `-disable_via_gen`, `-via_access_layer`, `-via_in_pin_bottom_layer`, `-via_in_pin_top_layer`, `-repair_pdn_vias LAYER`, `-save_guide_updates`, `-db_process_node`, and the flags for many computers (`-distributed`, `-remote_host`, `-remote_port`, `-shared_volume`, `-cloud_size`).

### A7. Telemetry that is in the code but needs a rebuild

| What | How | What you get |
|---|---|---|
| `ProfileTask` | compile with `HAS_VTUNE` and use the Intel VTune program. Nothing in the project switches it on | time per named part: `PA:point`, `PA:pattern`, `TA:batch`, `DR:searchRepair<N>`, `DR:checkerboard`, `DR:batch<n>`, `DRW:main` (one tile), `DR:end_batch` (writing back), `checkConnectivity` with 4 parts |
| `beginDebugIter` in `dr/FlexDR_maze.cpp` | change the number from "never" to a round | text per wire: `Routing net`, its pins, `Ending net ... with markers` |
| `debugMazeIter` in `dr/FlexGridGraph_maze.cpp` | the same | one text line per search step. Huge |
| `debug_` in `dr/FlexGridGraph.h` | set to true | file `expansions.dump`: each step of the search with all its costs. It is overwritten for every search |

**Where to add the missing counters** [guess, from reading]:
- *search steps:* count the passes of the `while` loop in `FlexGridGraph::search` (`dr/FlexGridGraph_maze.cpp`).
- *search time against checker time:* put clocks around `routeNet(...)` and around `gcWorker_->main()`, both in `FlexDRWorker::route_queue_main` (`dr/FlexDR_maze.cpp`).
- *tries per wire:* print `net->getNumReroutes()` at the end of `FlexDRWorker::route_queue`.
- *waiting time:* in `FlexDR::processWorkersBatch` (`dr/FlexDR.cpp`), compare the end time of each tile with the end of the group.
- *write-back time:* a clock around `FlexDR::endWorkersBatch`.
- All of these can go into the existing `autotuner` line at the end of `FlexDRWorker::main`. Then every tile gives one complete line.

---

## B. WHERE THE TIME CAN GO

### B1. The formulas in words

**All of it:**
> time = pin access + track assignment + (for each round: 4 colours x **slowest processor of that colour** + writing back + connection check)

**One tile:**
> tile = load everything + build the grid + build the checker + (for each entry in the waiting line: undo tolls + searches + add tolls + check) + one full check at the end

**One wire:**
> wire = tries x ((pins - 1) x steps per search x up to 5 directions x (look up the price + sort into the list) + 1 rule check)

**One rule check:**
> check = all shapes of this wire in the tile x neighbours of each shape x number of rules

**Stubborn tiles:**
> places with mistakes x up to 5 positions x 9 price pairs x one tile

**Pin access:**
> different cells x pins x spots tried x several checks per spot + pairs of spots x one check

### B2. What grows with what

| Loop | Grows with | Parallel? | What stops it |
|---|---|---|---|
| rounds | difficulty, not size | no | each round needs the last one |
| tiles in a round | chip area (rounds 0, 1), later: places with mistakes | yes, a quarter at a time | waiting for the slowest tile, 4 times per round |
| wires in a tile | how full the tile is, x tries | no | wire 2 must see wire 1 |
| steps in a search | size of the tile x floors, x how crowded | no | one sorted list |
| rule check | length of the wire, x neighbours | no | runs between two wires |
| writing back | changed wires | partly | one shared database |
| pin access | number of **different** cells | yes | the slowest cell |

### B3. Numbers that exist

**Inside the tiles:**

| Source | Search | Rule check | Prepare |
|---|---|---|---|
| paper of the authors (2021), 20 chips | 71 % | 14 % | 15 % |
| student project, start of round 0 | 74 % | 17 % | - |
| student project, middle of round 0 | 77 % | 13 % | - |
| student project, start of the repairs | 67 % | 22 % | - |

**Our own old log** (9 router runs, 18,190 s together):

| Part | Time | Share | Busy processors (of 4) |
|---|---|---|---|
| run 1: rounds 0 to 2 | 6,064 s | 33 % | 3.9 |
| run 1: optimization rounds after that | 2,687 s | 15 % | 3.1 |
| stubborn tiles, runs 1 and 2 | 4,131 s | 23 % | 3.8 |
| pin access, all 9 runs | 2,510 s | 14 % | 3.9 |
| **six runs that had nothing to fix** (pin access is inside) | **2,862 s** | **16 %** | 3.9 |
| guides tiles, all runs | 487 s | 3 % | 1.3 to 2.0 |

(The parts overlap and do not add up to 100 %.)

**What others have already won.** Numbers come from the authors of the changes:

| Change | Result | State |
|---|---|---|
| smaller grid points + faster sorted list | router time -41 % over 66 chips, same wires | in the code since 23 December 2026 [PR 12790 and 12844] |
| search jumps over empty grid points, faster line-end check | -6 % / -27 % / -46 % on 3 chips | in the code since 19 December 2026 [PR 12774] |
| stubborn workers stop early | 45 min -> 9.5 min on one hard chip, same wires | in the code since 18 December 2026 [PR 12138] |
| writing back faster | -12 % on a big chip with 64 processors, no change with 16 | in the code since 28 December 2026 [PR 12880] |
| heavy tiles first, skip empty tiles early | -23 % with 64 processors, -1 % on normal chips | open proposal [PR 12791] |
| timetable that reacts, found with an AI | rounds after round 0: 2.9 times faster. Whole router: 1.7 times faster. +0.4 % wire, +1.5 % vias | open proposal [PR 11868] |
| faster track assignment | that step -69 % | open proposal [PR 12835] |

So a new program may already be much faster than an older one. **Compare the ages before you rewrite anything.**

---

## C. THE TEN STRONGEST "WHY?" QUESTIONS

Sorted by how much I think they can bring [guess].

**1. Why do we run the whole router again when nothing changed?**
In our log, the antenna repair loop found **0 problems** and still started the router. Six times in a row, 8 minutes each: **48 minutes, 16 % of all router time.** Each time: new pin access for the whole chip, then a full check of all tiles. The loop is in the flow around the router, not in the router itself. I did not read that script.
*Test:* stop the loop at "Found 0 antenna violations".

**2. Why does the timetable not look at the chip?**
65 fixed lines. The router does not ask "did the last round help?". Only below 100 mistakes it reacts a little. An open proposal reacts, and is 2.9 times faster after round 0 [PR 11868].
*Test:* run the rounds by hand with `drt::step_dr` (A5).

**3. Why redraw tiles that are already perfect?**
Round 1 draws every tile again. The code even writes "1 mistake" where there are 0. Then it accepts up to 5 new mistakes in a tile that had none. Rounds 1 and 2 took 3,739 s in our log. The repair round after them did more in a third of the time.
*Test:* go from round 0 directly to the settings of round 3.

**4. Why do 45 workers finish when one has already solved it?**
In stubborn tiles all variants run to the end, and only the best one counts. 4,131 s in our log. A stop at the first result with 0 mistakes would not leave more mistakes. The wires could look a little different.
*Test:* count in the `autotuner` lines how early the first 0 comes.

**5. Why does each round forget everything?**
After each tile the grid, the checker and the memory of mistakes are thrown away. The next round builds all of it again, also where nothing changed. The memory of mistakes never goes from one round to the next. The first paper says so, but gives no reason.

**6. Why does the search not know where it is crowded?**
Its guess of the rest is only the distance. In crowded places the real price is at least 9 times higher. So it looks everywhere. This hits the biggest part of all time (about 70 %).
*Test:* count steps per search, and compare empty and full tiles.

**7. Why is a mistake forgotten after exactly 10 wires?**
The table says 0.95, 0.99, 0.999. Because of rounding all three do the same. So one of the few tuning numbers for hard cases does nothing in most cases. A full tile has many more than 10 wires in its line [guess].
*Test:* replay one tile, with a memory that keeps decimals.

**8. Why the alphabet?**
The wires in a tile start in the order of their names. The careful order by size is thrown away since April 2026. The project's own paper says that the order matters a lot.
*Test:* replay one tile with both orders. Needs a small code change.

**9. Why 7x7, on every chip, in every round?**
It was tested on one test chip in 2020. The growth for crowded areas only looks at metal 5 and higher, so it never happens on our chip. The student project got faster with 5x5 in the first repair round (473 s -> 448 s).
*Test:* `drt::step_dr 5 ...` against `drt::step_dr 7 ...`.

**10. Why wait 4 times per round?**
Each colour waits for its slowest tile. Near the end only a few tiles have work, and only 1 to 2 of 4 processors were busy. Two tiles that are far apart could run at any time, no matter which colour.
*Test:* list the seconds per tile from the `autotuner` lines, and calculate the best possible order.

**Smaller ones:**
- Why is the last result of a tile kept, and not the best one on the way?
- Why are two via tolls the opposite of each other (step 14)? Is one of them a mistake?
- Why is the whole wire checked when only a piece of it changed?
- Why does the "number of violations" include notes that are not mistakes (14 % in our round 0)?
- Why does pin access start from zero in each run, when only 57 small cells were added? It took 42 minutes over all 9 runs. The option `-no_pin_access` exists, but the new cells need landing spots.
- Why exactly 3 landing spots?
- Why is there no stop when nothing gets better?

---

## D. SOURCES, AND WHAT I COULD NOT FIND OUT

**Sources**
- Code: https://github.com/The-OpenROAD-Project/OpenROAD, folders `openroad/drt` and `openroad/drc`, commit `9851bd08a81c`.
- First router paper (2020): https://vlsicad.ucsd.edu/Publications/Journals/j133.pdf
- Second router paper (2021), with the waiting line and the rule checker: https://vlsicad.ucsd.edu/Publications/Journals/j136.pdf
- Pin access paper (2020): https://vlsicad.ucsd.edu/Publications/Conferences/377/c377.pdf
- Student project: https://github.com/WendyCui1/nutshellgpu-tritonroute (ideas only, no licence). One chip.
- Change proposals: https://github.com/The-OpenROAD-Project/OpenROAD/pull/ + number: 11868, 12138, 12774, 12790, 12791, 12835, 12844, 12880.
- Log: `log_52339235766_gds.txt`, an old layout run of our own chip.

**Not found out**
- **Why** most tuning numbers have their value: 8, 32, 100, 40 %, 18, the tries 3 / 8 / 16 / 32 / 64, and the 65 lines. Neither the code nor the three papers say it.
- How the time is split in **our** chip between search, checker and preparing. The log does not contain it.
- Which exact version made the old log. It knows "guides tiles" and the limit of 100. So it is from January 2026 or later. I think it does not have the speed-ups of December [guess].
- Whether the alphabet order makes results better or worse. Nobody seems to have published a measurement.
- Whether the swapped tolls are a mistake or on purpose.
- Not everything was read line by line. I read the main loops completely. I only skimmed the single rules in the checker, the reading and writing of files, the pictures, and the part for many computers.
