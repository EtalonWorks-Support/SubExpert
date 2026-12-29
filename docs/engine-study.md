# An engine that other programs can use: a design study

> **A study, not a plan.** Nothing here is built or scheduled. It was written from a reading of the code at commit
> `bfb3349` (2026-12-27). No code was changed, run or measured for it, so every cost below is an expectation.

The question: how should SubExpert be refactored so that another program can use its stacking engine? Such a program
might be a graphical front end, one that works on frames as they arrive, or one that has to work within tighter limits
than the command line assumes.

## Recommendation

1. **Keep one package.** Grow a `subexpert.engine` module inside it, with the command line as its first caller. Do not
   publish a second package until a real second user needs one.
2. **The engine takes what it needs from its caller:** the frames, the working storage, the worker pool, and somewhere
   to send messages. The command line supplies what it does today, so its results do not change.
3. **Move in small steps**, each leaving the tool working and each proved to give the same bytes as before.
4. **Do not refactor before the first release.** Say instead that the command line, and the files it writes, are the
   only interface; the Python modules are internal. That keeps every later step free to change them.

The arithmetic is in better shape for this than the file layout suggests. Most of it already works on arrays. What
ties it to one way of running is the code around it, mainly [`pipeline.py`](../src/subexpert/pipeline.py).

## 1. How the code is organized today

About 8,600 lines in `src/subexpert/`, in four layers that are not marked as such.

| Layer | Modules | Depends on |
| :-- | :-- | :-- |
| Arithmetic on arrays | `stars`, `register`, `patterns`, `combine`, `trails`, `outliers`, `localnorm`, `starsize`, `psfmatch`, `crop`, `drizzle` | NumPy, SciPy, `drizzle`, each other, and `memory` for strip sizes |
| Reading and matching | `frames`, `xisf`, `nights`, `flatsets`, `catalogue`, `astrometry`, `calibrate`, `cache`, `settings` | Astropy and the file system |
| Driving a run | `pipeline` (1,578 lines) | nearly everything above |
| Commands | `cli`, `masters`, `match`, `luminance`, `region`, `stretch`, `fetch`, `history` | `pipeline` and the rest |

`pipeline.run` ([line 945](../src/subexpert/pipeline.py)) and `pipeline.plan` (line 903) are already the two calls the
command makes. They are not yet an engine, for the reasons below.

### Where files, processes, messages, settings and arithmetic are mixed

**Files in.** `_inputs` (`pipeline.py` line 508) scans folders and matches calibration frames to lights in one pass.
The matching only needs each frame's header and name, but it is reached only through paths. Names matter: flat sets are
told apart by folder and file name ([`flatsets.py`](../src/subexpert/flatsets.py)).

**Working files.** Every intermediate is a file in a temporary folder inside `--out` (line 959): calibration masters
(969 to 979), calibrated lights and their saturation masks (183, 199), the registered stack and its flags (1436,
1440), the rejection masks (1483, 1493), and the median, sky and count arrays of the trail search (240 to 256). Most
are memory maps. [`calibrate.load_stack`](../src/subexpert/calibrate.py) maps the raw frames of a calibration set,
[`catalogue.read_cone`](../src/subexpert/catalogue.py) maps a star table, and
[`disk.reserve_frame`](../src/subexpert/disk.py) reserves blocks in a mapped file.

**Writes through views.** Several steps change the stack in place: trail masking (1467), removal of listed items (1229)
and local normalisation (`localnorm.py` line 131). The same pattern writes the flags (1468), the mask of items rejection is to leave
in (1212), the rejection masks (1504, 1528) and, a strip of every frame at once, `combine`'s `rejected_out`
(`combine.py` line 146). This works because these arrays are memory maps. Storage that hands out copies would drop such
writes without an error.

**Files out.** `run` writes FITS, XISF and JSON and publishes them (1095 to 1196) between the calls that compute them.

**Processes.** `run` creates a `ProcessPoolExecutor` with a fixed 4 workers (48, 960). The workers `_calibrate_one`,
`_warp_one` and `_find_trails` (175 to 233) receive paths, load their own arrays and write their own results. Passing
explicit jobs like this is a good base: it is already close to what a caller-supplied pool needs.

**Messages.** `pipeline.py` prints progress to standard output and warnings to standard error from about twenty places
(for example 673, 782, 993, 1156). `cli` gets clean `--json` output by redirecting standard output (`cli.py` line
204). Warnings carry no code, and some are only printed, not put in the report.

**Cancelling.** [`stopping.py`](../src/subexpert/stopping.py) turns signals into `SystemExit`, which unwinds and
removes temporary files. It works only on the main thread. A program that embeds the run has no other way to stop it.

**Errors.** There are good exception classes (`StackError`, `HeaderError`, `AstrometryError`, `SettingsError`,
`PixelError`, `DiskFull` and others), but the stable codes that callers act on live only in `cli` (`_EXITS`, `_code`).
Several messages name command line flags (`pipeline.py` 52, 456, 534, 549) or a command to run (`catalogue.py` 116).

**Settings.** [`Settings`](../src/subexpert/settings.py) is a frozen dataclass, which suits an engine. Its values are
checked only in `settings.load`, so a `Settings(...)` built directly is not checked. Some things that shape a run are
constants instead: the worker count (`pipeline.py` 48) and the memory budget for strips
([`memory.py`](../src/subexpert/memory.py) line 19).

**Shared state.** `frames` keeps a module-wide set of warnings already passed on, and `frames` and `xisf` use
`warnings.catch_warnings`, which is not safe across threads. Two runs in one process on two threads are not supported.

**Private names across modules.** `masters`, `luminance` and `match` call underscore functions of `pipeline`
(`_safe`, `_value`, `_exposures`, `_check_writable`, `_CAMERA_KEYS`). These are shared helpers in the wrong module.

### What is already usable

`calibrate.calibrate_light` and `correct_hot_pixels`, `stars.detect`, `register.match`, `warp` and `warp_nearest`,
`astrometry.solve` and `combine.combine` take arrays and objects, not paths. `combine.combine` uses little of its
stack (its shape and length, `stack[i]`, `stack[:, rows]` and iteration), so another object that answers those can
stand in for the memory map. A program can call
these today. What it cannot get is the logic between them: which calibration goes with which light, the reference
choice, flux scaling and weights, the order of masking and rejection, and the report.

## 2. The boundary

### What goes where

| In the engine | Stays with the command line |
| :-- | :-- |
| Matching calibration to lights, from names and headers | Finding files in folders |
| Calibration, stars, registration, plate solving, grading | Arguments, `--config`, `--describe`, exit statuses |
| Trails, listed differences, local normalisation, combine, drizzle, crop | Writing FITS, XISF and JSON, and publishing them safely |
| The report and the outlier list, as data | Project history |
| Estimates of memory and disk | Signals, printing, checks on the output folder |

Matching belongs in the engine: any other program would otherwise write it again, and get it slightly differently.

### The interface

A sketch, not a specification. Names are placeholders.

```python
plan = engine.plan(frames, obj, catalogue, settings, resources)   # reads headers only
report = engine.run(plan, host, sink)
```

| Part | What it is |
| :-- | :-- |
| `frames` | Four lists, by role: lights, darks, bias, flats. Each record has a full path-like `name` (used in the report and to tell flat sets apart), the `header` as `frames` fills it with where each filled value came from, whether it is raw or a ready master and in which format, `read()` (16-bit counts for a raw frame, floating point for a master), and size and time of change for the master cache. Records must be usable from a worker |
| `catalogue` | A star table, or a reader with three calls: check that it covers the regions of all lights (before any work), return the stars of one region, and state its version |
| `resources.cache` | The master cache of `--cache`, or none. The report records what was built and reused |
| `resources.names` | What the report calls the outputs and the catalogue. Today the report holds their paths |
| `settings` | Today's `Settings`, checked when built |
| `host.store` | Working storage, for single images (masters, calibrated lights, medians) and for stacks. Stack operations: create, shape, read one frame, read some rows of all frames, write one frame, write some rows of all frames, set or OR some pixels of one frame, delete. Must be usable from a worker (picklable) |
| `host.pool` | Anything with `map(function, jobs)` that keeps order. A serial one needs no processes |
| `host.workers`, `host.memory` | Today's 4 workers and 2 GB strip budget, as defaults |
| `host.report(event)` | Each event has a level, a stable code, the message and its data. Progress counts frames and steps |
| `host.cancelled()` | Checked between frames, filters and strips. The run then raises `Cancelled` and cleans up its store. `pool.map` queues every job at once, so the pool also needs a way to drop queued jobs, or the engine must submit them in small batches |
| `sink` | Receives each filter's arrays and headers as they are ready, then the crop rectangle (known only after every filter), then the report. The command line's sink writes to the temporary folder, reads masters back for `--autocrop` and `--xisf` as now, and publishes everything at the end. The check that no output exists stays before any work |
| Errors | One base class with a `code` equal to today's `--json` codes. The command prints the same messages as now; it adds the parts that name flags or look at folders (for example what a folder does hold) |

Below `run`, the engine should also expose the **per-frame steps**: calibrate one light and find its stars, register
it, warp it. A program that works as frames arrive needs these, and they are what the workers would call, so they are
tested by every run.

**What this does not give.** A stack that updates with each new frame needs running sums. That is new arithmetic,
with no rejection across the whole set at first, so its pixels would differ from a normal run. It can be added beside
the engine later; no refactoring produces it.

### Alternatives

| Option | For | Against |
| :-- | :-- | :-- |
| **Leave the code as it is** and let programs run the command (`--json`, `--dry-run`, `--describe`, exit statuses) | No work and no risk. It is a real interface already, and enough for a front end on a desktop | No results as each frame is done, no progress a program can parse, needs processes, files and memory maps |
| Leave it as it is and let programs import the array functions | No work | They copy the logic between the functions, which then drifts. Any internal change breaks them |
| **`subexpert.engine` in the same package (recommended)** | One copy of the logic, one version, results proved unchanged step by step | Work, and a risk of changing results by accident while moving code |
| Design a new API first and rewrite the driver to it | Cleanest interface | The driver holds many tested rules that are easy to lose. No second user yet to say whether the design is right |

If the only other program will run on an ordinary desktop and only needs finished masters, the first row is the right
answer and no engine is needed.

## 3. One package or two

**One package, a module inside it.**

- One version number, one place for fixes, and the engine cannot fall out of step with the command.
- Users see no change: the same install and the same commands.
- A program that wants the engine installs `subexpert` and pins an exact version. The engine is **provisional** until
  a second program has used it for a while; only the command line is promised.
- The cost: such a program also installs the commands, and `drizzle`, `lz4` and `zstandard`. `xisf` already imports
  the last two only when needed. `drizzle` is different: every run needs it, asked for or not, because the drizzle
  advice in the report tests coverage with it (`drizzle.advise`, called at `pipeline.py` line 1518, for undersampled,
  dithered sets of 15 frames or more). Doing without it would mean rewriting that test or dropping the advice.

Split into two packages when one of these happens: a user cannot install what the command line needs; the engine needs
releases on its own schedule; or a second program needs a stable interface while the command line keeps changing. With
the boundary in place, the split is a packaging change.

## 4. Small steps, with proof

### Proof that results do not change

Before step 1, write a script that runs a fixed set of inputs through every command that imports `pipeline`
(`subexpert`, `-masters`, `-match`, `-luminance`) and records, for every output:

- the SHA-256 of each FITS and XISF **data** block, with headers compared card by card;
- the report and outlier JSON;
- the exit status, standard output and standard error.

Before comparing, replace folder paths, and drop only what differs between two runs of the same code: versions, times,
history ids and the working folder, the free disk space a dry run states, and the creation time in XISF headers.

The inputs are small synthetic sets and at least one real set of full-size frames. Cover, alone and in the pairs that
reach different code:

- the defaults and `--dry-run`;
- `--mask-trails`; `--drizzle 2` alone, with `--mask-trails` (a write that only that pair reaches, line 1528) and with
  local normalisation; `--drizzle auto` on a set that it does drizzle;
- `--local-normalization plane` and `quadratic`; each `--rejection` method;
- `--scale-darks` on inputs whose darks do not match; `--cache` once to build and once to reuse; ready masters as inputs;
- `--nightly-flats`, `--flats-for`, `--match-star-sizes` with and without `--filter-sharpness`;
- `--keep-outlier`, `--remove-outlier`, `--keep-flagged`, `--no-flag-outliers`;
- `--max-fwhm`, `--reference-filter`, `--egain`, `--autocrop`, `--xisf`;
- one case for each exit status that can be provoked.

**First run the unchanged code twice and confirm it agrees with itself.** That has not been checked.

The pass mark for every refactoring step is **identical**, with the same machine, library versions and thread counts.
A change that moves any pixel is not refactoring: make it separately and say so. Where an outside caller later uses
another processor or another build of the libraries, identical results are not to be expected, and that caller needs a
stated tolerance, for example every master pixel within 0.01 of its own noise, the same frames used, and identical
masks.

Also record wall time, peak memory and peak temporary disk. Pass mark, set now: with the command line's own store and
pool, each within 5% of before.

The existing tests stay as the second check. Those that call private functions would move with the code.

### The steps

| # | Step | Size | Expected cost in speed and memory |
| --: | :-- | :-- | :-- |
| 0 | The comparison script and the baseline | Small | None |
| 1 | Replace `print` in `pipeline.py` with events; the command prints the same lines | Small | None |
| 2 | Give errors their codes; move the shared private helpers out of `pipeline.py` | Small | None |
| 3 | Split `pipeline.py` into planning, one filter's stacking, the driver, and output writing. Moves only | Medium | None |
| 4 | Take the pool, worker count and memory budget as arguments. Add a serial pool | Small | None with defaults. Serial: per-frame steps up to about 4 times slower |
| 5 | Put the working files behind the store. Replace writes through views with explicit writes. Add a second store that uses plain reads and writes | Large | None with the memory-mapped store. The plain store holds extra copies (a 26 megapixel frame is 104 MB as floats) and may be slower; measure it |
| 6 | Take frames and the catalogue as records and readers, including master building (`calibrate.master` takes paths today); send results to a sink | Medium | None expected |
| 7 | Expose the per-frame steps the workers use; add cancel checks | Small | None |
| 8 | Only when a second program has used it: promise the interface | | |

Two traps to watch:

- **The master cache keys on source files.** [`cache.py`](../src/subexpert/cache.py) line 29 hashes `calibrate`,
  `frames` and `xisf`. If calibration code moves to another module and that list is not updated, `--cache` could reuse
  a master built by older code.
- **Writes through views** (section 1). Step 5 must find all of them; the second store is what catches a missed one.

For scale, `memory.py` puts a run on 26 megapixel frames at about 2 GB of whole-frame arrays in the combine, plus up to
2 GB of strips. The strip budget can be lowered without changing results. Refactoring alone does not reduce the first
figure, so a caller with much less memory needs further work on `combine`.

## 5. Before the first release, and after

**Before**

- Say in the README that the command line and the files it writes are the interface, and that Python modules are
  internal and may change. Costs a sentence.
- Consider adding the tool version and a format number to the report. Today `_report.json` carries neither, though the
  project history and the FITS headers record the version. A report is what another program reads, and a format number
  is much easier to add before anyone depends on the file.
- Step 0 is safe at any time, because it changes nothing in the package.

**After:** everything else, in order, and only as far as a real second user needs. Steps 1 to 3 are worth doing for the
code's own sake. Steps 4 to 7 should wait for someone who will use them.

**The trade-off.** Refactoring first touches the longest and most intricate file just before people start to rely on
it, to serve a user that does not exist yet. Waiting risks little, because what people will depend on (flags, exit
statuses, file formats) does not change in any step above. The risk of waiting is a second program built on internal
functions in the meantime, which is what step 7 and the "internal" notice are there to limit.

## 6. Decisions for the maintainer

| # | Decision | Recommendation | Strongest case against |
| --: | :-- | :-- | :-- |
| 1 | Refactor before the first release? | No; declare the Python modules internal | With no users, now is the cheapest time to move code, and the first public version would already have the clean boundary |
| 2 | Add the version and a format number to the report now? | Yes | One more thing to keep right, and the history already records the version |
| 3 | A module or a separate package? | A module | Another program must take the commands and their dependencies with it |
| 4 | How firm is the engine interface at first? | Provisional until a second program has used it | Whoever builds on it cannot rely on it, and must pin exact versions |
| 5 | Must `drizzle` stay required? | Yes; every run uses it for its advice | A program that cannot build it cannot use the engine at all, for the sake of one line of advice and an option that is off by default |
| 6 | Pass mark for the refactoring steps | Identical output | It may rule out a faster or leaner way of reading that differs only in the last digits |
