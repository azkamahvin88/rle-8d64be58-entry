# Run-Length Encoder, Shaped to the Line

[![make.fun](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58.svg)](https://make.fun/c/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?r=d7ry1fct)
[![rank](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/azkamahvin88/rle-8d64be58-entry/rank.svg)](https://make.fun/c/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?r=d7ry1fct)
[![reward](https://make.fun/badge/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58/azkamahvin88/rle-8d64be58-entry/reward.svg)](https://make.fun/c/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?r=d7ry1fct)

Entry for the [Fastest Run-Length Encoder](https://make.fun/c/u-hazel-marten-61-8892-fastest-run-length-encoder-8d64be58?r=d7ry1fct)
bounty on [make.fun](https://make.fun/?r=d7ry1fct): read one line of
1 to 900,000 lowercase letters from `/input/<id>.in`, write every
maximal run as the letter followed by its decimal length to
`/output/<id>.out`, as fast as possible in Python 3.13.

## Approach

The hidden lines come in distinct shapes — one giant run, alternating
letters, a repeating alphabet, random two-letter and 26-letter lines,
short runs mixed with very long ones — and no single Python method is
fastest on all of them. `main.py` samples the line cheaply and picks
one of four exact paths:

- **Periodic lines** reuse cached 256-byte chunk fragments. A chunk
  fragment keeps its first and last runs open so they merge with the
  neighbouring chunks; the middle is pre-encoded.
- **Lines with very long runs** build a run-boundary mask for the
  whole line at once (the line read as a little-endian integer, xored
  with itself shifted by one byte), locate the long runs with C-level
  searches, and byte-loop only the short stretches between them.
- **Two-letter lines** reuse cached 8-byte chunk fragments, since
  only 256 such chunks exist.
- **Everything else** takes a tight byte loop that appends a
  precomputed piece per run from a small table.

Sampling only chooses speed, never the answer: every path is exact
for every input, and a chunk path that misses its cache too often
gives up to the byte loop. The only import is `os`, for finding the
input file; there is no network use and no dependency beyond the
standard library.

## Study

[STUDY.md](STUDY.md) records the specification as published in the
competition kit, the candidate methods that were benchmarked against
synthetic lines shaped like the hidden tests, and why the adaptive
combination above beat each single method.

## License

MIT, see [LICENSE](LICENSE).
