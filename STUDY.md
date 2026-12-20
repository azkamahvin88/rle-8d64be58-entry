# Study notes

## What the kit specifies

From the competition kit (`RULES.txt`, examples, manifest):

- Entrypoint is `main.py` at the repository root, run as
  `python3 -P -s main.py` on Python 3.13, standard library only, no
  network, 1 CPU, 1024 MB, repository at most 1 MiB.
- Each test is one file `/input/<id>.in` (the only file there) holding
  one line of 1 to 900,000 lowercase letters a-z plus a line feed;
  the answer goes to `/output/<id>.out` as one line: every maximal
  run as the letter plus its decimal length, count 1 written out, no
  separators, no leading zeros. Under grade-local's process driver
  the directories arrive as `MAKEFUN_INPUT_DIR` / `MAKEFUN_OUTPUT_DIR`
  instead, so the program reads those and falls back to `/input` and
  `/output`. A trailing CR LF or a missing line feed should still be
  stripped rather than encoded.
- Scoring is fastest: pass every hidden test, then least CPU time
  over repeated timed runs, net of a do-nothing null entry, trimmed
  mean. Import cost and interpreter work count; wall-clock tricks do
  not help. Time caps are 0.75 s on the two small tests, 1.3 s on the
  eight large ones, 1 s on the public examples.
- The hidden tests are described in the rules: f01 one letter; f02
  one run of 900,000; f03 two letters alternating for 205,000; f04
  the alphabet repeating for 200,000; f05 378,000 random a/b; f06
  212,000 random a-z; f07 900,000 letters of 197,000 short runs
  (1-4) plus 60 long runs (100 to 54,068); f08 900,000 letters with
  runs on both sides of each new digit (9/10 up to 99,999/100,000)
  among 186,000 short runs; f09 704,791 letters over a/b/c in
  188,000 runs of 1-10; f10 393,000 letters over x/y/z with halving
  run lengths up to 17. The large tests each hold roughly
  187,000-205,000 runs.
- The reference is `itertools.groupby` with `len(list(group))` per
  run; the rules report its slowest run at 0.082 s on a grader-like
  machine, a do-nothing program at about 0.012 s, and trial slowest
  runs of 0.11 s for a plain loop, 0.11 s for groupby with `sum()`,
  0.13 s for `re.sub` with a callback, 0.18 s for `re.finditer`
  (importing `re` and compiling alone about 0.035 s there), and
  0.12 s for joining with "1" and fixing longer runs by regex.
- Public examples: `aaabbc` -> `a3b2c1`, `abcd` -> `a1b1c1d1`,
  `zzzzzzzzzz` -> `z10`.

## Candidates benchmarked

Synthetic lines were generated to match each hidden test's shape
(sizes, alphabets, run counts and length distributions above), and
every candidate was checked byte-exact against an independent
reference encoder before timing. Timings below are best-of-7 on the
build machine (Python 3.12; the grader runs 3.13, so only relative
order matters), milliseconds per line, excluding interpreter start.

Single-method candidates, on the shapes where each was strongest and
weakest:

- Plain byte loop appending a precomputed piece per run from a
  26x16 table (sentinel start, zero-cost try/except for counts of 16
  or more): 11.3-12.6 ms on the 200k alternating/alphabet/random-26
  lines, 20-21 ms on random a/b and x/y/z, 25.5-26.5 ms on a/b/c,
  29.9-31 ms on 836k short runs, 34.8-35.7 ms on the 900k mixed
  line, 31 ms on the single 900k run. This was the best general
  method and the baseline everything else had to beat.
- `itertools.groupby` variants: reference form 94-113 ms; with the
  piece table 50-60 ms; over `str` instead of bytes 66-99 ms. The
  per-group Python work plus list building loses to the byte loop.
- Regex methods (before adding the `re` import, measured locally at
  5.7 ms per process and reported far higher on the grader):
  `findall` of `a+|b+|...|z+` plus a dict lookup per run via `map`
  41-92 ms; `re.sub` with a callback per run 89-126 ms; multi-pass
  template substitution for run lengths 9 down to 2 plus a singleton
  pass 105-325 ms; interleaving letters with "1" by slice assignment
  and fixing duplicates by regex was likewise slower. Backreference
  scanning and per-run callbacks both lose, and the import cost is
  charged on every one of the ten tests.
- Big-integer boundary mask plus `itertools.compress` / split /
  `map` assembly of letters and lengths: the mask itself is cheap
  (0.6 ms at 205k letters, 2.6-2.8 ms at 900k), but assembling the
  answer through lists of Python ints cost 15-72 ms overall, worse
  than the byte loop on every shape. The mask is still useful where
  only a few positions are needed (see long runs below).
- `bytes.replace` passes per letter and run length, finished with a
  `str.translate` sentinel pass to insert the singleton 1s:
  33-210 ms. Replace scans whose pattern starts with a frequent
  letter are expensive, and `str.translate` over hundreds of
  thousands of characters is slow. `binascii.rlecode_hqx`, the one
  C run-length codec in older standard libraries, no longer exists
  in Python 3.12/3.13.
- Cached chunk fragments (chunk encoded once, first/last runs left
  open to merge across boundaries): at 256-byte chunks this is
  0.4-1.0 ms on the periodic lines (single run, alternating,
  repeating alphabet) against 11-31 ms for the byte loop, but
  34-66 ms on random lines where almost every chunk is a cache miss
  whose fragment costs a byte loop over the chunk plus overhead.
  At 8-byte chunks it wins on random two-letter lines (16.2-17.1 ms
  vs 20.2-20.9 ms; only 256 chunks exist) and loses on three-letter
  lines (35.8-37.7 ms vs 20.8-26.5 ms).
- Long-run skipping via the boundary mask: locate runs of 32 or
  more with `find` on the mask, byte-loop only the stretches
  between them. The mask marks run ends and is used as-is (no
  shifted copy): the first 31-zero window starts exactly at the
  long run's first letter, so no backward search is needed. On the 900k mixed line 20.2-20.8 ms vs 34.8-35.7 ms
  plain; on a digit-boundary line built like f08, 26.7-27.1 ms vs
  31.9-32.1 ms; on the single 900k run about 2.6 ms (the periodic
  chunk path is still faster there). On lines with no long runs it
  costs the mask construction (up to about 2.8 ms) for nothing, so
  it must be gated by a probe.

Micro-variants of the byte loop that were measured and rejected:
flat piece table indexed by `letter * 16 + count` (arithmetic per
run), two appends per run (letter piece and digit piece), appending
into a `bytearray` (extend and `+=`), iterating an `array('b')` or a
`memoryview`, decoding to `str` and looping over characters, and
`enumerate` for position tracking (much slower). List append plus
one `join` with a nested piece table was fastest. Building the
26x16 table costs about 0.17 ms; importing `os` is free (already
loaded), `itertools` likewise, `re` is not.

## Chosen design

Sample first, then dispatch; every path is exact on every input and
the sample only chooses speed:

1. Under 16,384 letters: byte loop directly (covers the examples
   and the one-letter test with no sampling overhead).
2. Sixty-four 256-byte chunks spread over the line: at most 32
   distinct means periodic (a repeating alphabet shows at most 26,
   alternating letters 2, one run 1, a random line nearly 64), so
   use the 256-byte chunk cache with a 256-miss budget; on budget
   exhaustion fall through instead of paying miss costs.
3. Probe start/middle/end (12,288 letters) for a run of 32 or more
   via the boundary mask: if present, use long-run skipping.
4. If the probe shows at most two distinct letters, use the 8-byte
   chunk cache with a 512-miss budget, again falling back on
   exhaustion. Chunks are keyed by the 64-bit integer read from
   the line (`memoryview` cast), so the hot loop allocates no
   per-chunk slice and hashes an int; chunk bytes are materialised
   only on a cache miss. Measured against slice keys on 900k
   two-letter lines: about 15% faster (38.5 -> 32.9 ms random a/b,
   36.5 -> 30.8 ms a/b runs, best of 9). The unshifted mask above
   measured about 4% faster on the long-run shapes (11.8 -> 11.3 ms
   short/long mix, 10.1 -> 9.7 ms digit-boundary); other shapes
   were neutral, suite total 177.2 -> 164.2 ms.
5. Otherwise the byte loop.

Measured on the synthetic suite (ten shapes including an f08-like
digit-boundary line), the adaptive encoder totals about 157 ms
against about 233 ms for the byte loop alone and roughly 950 ms for
the groupby reference form, and it is never meaningfully slower than
the byte loop on any single shape (sampling overhead about
0.2-0.3 ms where the byte loop is chosen). Per shape: single run
1.0 ms, alternating 0.4 ms, repeating alphabet 0.9 ms, random a/b
16.5 ms, random a-z 12.3 ms, mixed long/short 20.8 ms, short runs
1-8 31.0 ms, a/b/c 26.5 ms, x/y/z halving 21.2 ms, digit-boundary
26.7 ms.

Correctness was checked against an independent reference encoder on
the public examples, edge cases (empty after stripping, one letter,
counts crossing 9/10, 99/100, 15/16 table boundary, 900,000 single
run, CR LF and missing line feed, runs returning to an earlier
letter), and randomized lines across alphabets and length
distributions, exercising every dispatch path.
