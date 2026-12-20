"""Fastest run-length encoder for one line of lowercase letters.

The input shape is known from the brief: 1..900,000 letters a-z and a
line feed, in the only file under the input directory.  The answer is
each maximal run written as the letter plus its decimal length.

No single Python method wins on every shape of line, so the encoder
samples the line first and then picks one of four paths, all of them
plain standard-library work with no imports beyond os:

* periodic lines (one long run, alternating letters, a repeating
  alphabet) reuse cached 256-byte chunk fragments;
* lines with very long runs skip those runs with a big-integer
  boundary mask and encode only the short stretches between them;
* two-letter lines reuse cached 8-byte chunk fragments, keyed by
  the chunk read as one 64-bit integer so the hot loop allocates
  no per-chunk slice;
* everything else takes a tight byte loop with a piece table.

Every path is exact for every input; the sampling only chooses speed,
and the chunk paths give up to the byte loop if their cache misses
more than a small budget, so a misleading sample costs little.
"""

import os
import sys

# PIECES[letter][count] is the finished output piece for a run, for
# counts under 16 (the overwhelming majority).  Index 0 is a sentinel
# whose piece is empty, so the byte loop can flush its initial
# zero-length "run" without a special case.  Longer counts fall out
# of the table with IndexError and are formatted directly.
PIECES = [[b""] * 16] * 97 + [
    [bytes([letter]) + str(count).encode() for count in range(16)]
    for letter in range(97, 123)
]

# Translation table collapsing any nonzero byte to 1, for turning a
# bytewise difference into a run-boundary mask.
TO_BIT = bytes([0] + [1] * 255)


def encode_plain(data):
    """Byte loop: one pass, one table piece appended per run."""
    out = []
    append = out.append
    pieces = PIECES
    previous = 0
    count = 0
    for letter in data:
        if letter == previous:
            count += 1
        else:
            try:
                append(pieces[previous][count])
            except IndexError:
                append(bytes([previous]) + str(count).encode())
            previous = letter
            count = 1
    try:
        append(pieces[previous][count])
    except IndexError:
        append(bytes([previous]) + str(count).encode())
    return b"".join(out)


def chunk_fragment(chunk):
    """Summarise one chunk for the cached-chunk paths.

    Returns (first letter, first run length, middle, last letter,
    last run length), where middle is the finished encoding of the
    runs strictly inside the chunk.  The first and last runs stay
    open so they can merge with the neighbouring chunks; a chunk
    holding a single run has middle None.
    """
    pieces = PIECES
    runs = []
    previous = 0
    count = 0
    for letter in chunk:
        if letter == previous:
            count += 1
        else:
            if count:
                runs.append((previous, count))
            previous = letter
            count = 1
    runs.append((previous, count))
    if len(runs) == 1:
        only = chunk[0]
        return (only, len(chunk), None, only, len(chunk))
    middle = b"".join(
        pieces[letter][run] if run < 16
        else bytes([letter]) + str(run).encode()
        for letter, run in runs[1:-1]
    )
    return (runs[0][0], runs[0][1], middle, runs[-1][0], runs[-1][1])


def encode_chunked(data, size, miss_budget):
    """Encode through a cache of chunk fragments.

    Returns None when the cache misses more than miss_budget times,
    which means the line is not repetitive enough for this path and
    the caller should fall back to the byte loop.
    """
    cache = {}
    out = []
    append = out.append
    pieces = PIECES
    pending_letter = 0
    pending_count = 0
    misses = 0
    for start in range(0, len(data), size):
        chunk = data[start:start + size]
        try:
            first, first_count, middle, last, last_count = cache[chunk]
        except KeyError:
            misses += 1
            if misses > miss_budget:
                return None
            fragment = chunk_fragment(chunk)
            cache[chunk] = fragment
            first, first_count, middle, last, last_count = fragment
        if first == pending_letter:
            pending_count += first_count
        else:
            if pending_count:
                try:
                    append(pieces[pending_letter][pending_count])
                except IndexError:
                    append(bytes([pending_letter])
                           + str(pending_count).encode())
            pending_letter = first
            pending_count = first_count
        if middle is not None:
            try:
                append(pieces[pending_letter][pending_count])
            except IndexError:
                append(bytes([pending_letter])
                       + str(pending_count).encode())
            if middle:
                append(middle)
            pending_letter = last
            pending_count = last_count
    if pending_count:
        try:
            append(pieces[pending_letter][pending_count])
        except IndexError:
            append(bytes([pending_letter]) + str(pending_count).encode())
    return b"".join(out)


def encode_chunked8(data, miss_budget):
    """encode_chunked specialised to 8-byte chunks.

    The line is viewed as an array of 64-bit integers, so each
    chunk is already a hashable cache key: the hot loop allocates
    no slice per chunk and hashes an int instead of 8 bytes.  The
    chunk's bytes are materialised only on a cache miss, where the
    fragment is computed.  A trailing partial chunk (under 8
    letters) is merged through the same fragment logic once.
    Returns None past the miss budget, like encode_chunked.
    """
    cache = {}
    out = []
    append = out.append
    pieces = PIECES
    pending_letter = 0
    pending_count = 0
    misses = 0
    full = len(data) // 8 * 8
    for key in memoryview(data)[:full].cast("Q"):
        try:
            first, first_count, middle, last, last_count = cache[key]
        except KeyError:
            misses += 1
            if misses > miss_budget:
                return None
            fragment = chunk_fragment(key.to_bytes(8, sys.byteorder))
            cache[key] = fragment
            first, first_count, middle, last, last_count = fragment
        if first == pending_letter:
            pending_count += first_count
        else:
            if pending_count:
                try:
                    append(pieces[pending_letter][pending_count])
                except IndexError:
                    append(bytes([pending_letter])
                           + str(pending_count).encode())
            pending_letter = first
            pending_count = first_count
        if middle is not None:
            try:
                append(pieces[pending_letter][pending_count])
            except IndexError:
                append(bytes([pending_letter])
                       + str(pending_count).encode())
            if middle:
                append(middle)
            pending_letter = last
            pending_count = last_count
    if full < len(data):
        first, first_count, middle, last, last_count = \
            chunk_fragment(data[full:])
        if first == pending_letter:
            pending_count += first_count
        else:
            if pending_count:
                try:
                    append(pieces[pending_letter][pending_count])
                except IndexError:
                    append(bytes([pending_letter])
                           + str(pending_count).encode())
            pending_letter = first
            pending_count = first_count
        if middle is not None:
            try:
                append(pieces[pending_letter][pending_count])
            except IndexError:
                append(bytes([pending_letter])
                       + str(pending_count).encode())
            if middle:
                append(middle)
            pending_letter = last
            pending_count = last_count
    if pending_count:
        try:
            append(pieces[pending_letter][pending_count])
        except IndexError:
            append(bytes([pending_letter]) + str(pending_count).encode())
    return b"".join(out)


def boundary_mask(data):
    """One byte per input byte: 1 where a run ends, else 0.

    Reading the line as a little-endian integer and xoring it with
    itself shifted by one byte leaves a nonzero byte at each
    position whose letter differs from the next one (and at the
    last position, whose shifted partner is zero); translating
    those to 1 marks every run end.  The big-integer work runs in
    C over the whole line at once, and the mask is used as-is: no
    shifted copy of it is built.
    """
    number = int.from_bytes(data, "little")
    difference = (number ^ (number >> 8)).to_bytes(len(data), "little")
    return difference.translate(TO_BIT)


def encode_segmented(data):
    """Skip very long runs instead of counting them byte by byte.

    A run of at least 32 letters shows in the mask as at least 31
    consecutive zeros, and the first such window starts exactly at
    the run's first letter: zero stretches in the mask are the
    interiors of runs, separated by ones, so no earlier window can
    straddle a boundary and the earliest window inside a stretch
    begins where the stretch does.  The run then ends just after
    the next 1 in the mask, which always exists because the mask's
    last byte is 1.  Only the short stretches between long runs go
    through the byte loop.
    """
    size = len(data)
    mask = boundary_mask(data)
    needle = b"\x00" * 31
    found = mask.find(needle)
    if found == -1:
        return encode_plain(data)
    pieces = []
    append = pieces.append
    segment_start = 0
    while found != -1:
        run_start = found
        run_end = mask.find(b"\x01", found + 31) + 1
        if run_start > segment_start:
            append(encode_plain(data[segment_start:run_start]))
        append(bytes([data[run_start]])
               + str(run_end - run_start).encode())
        segment_start = run_end
        found = mask.find(needle, run_end)
    if segment_start < size:
        append(encode_plain(data[segment_start:]))
    return b"".join(pieces)


def encode(data):
    """Pick the fastest path for this line's shape, then encode."""
    size = len(data)
    if size < 16384:
        return encode_plain(data)
    # Periodic lines repeat their 256-byte chunks: 64 chunks spread
    # over the whole line show at most a couple of dozen distinct
    # values there, while a random line shows nearly all 64.
    step = size // 64
    sample = [data[i * step:i * step + 256] for i in range(64)]
    if len(set(sample)) <= 32:
        result = encode_chunked(data, 256, 256)
        if result is not None:
            return result
    # Probe the start, middle and end for long runs and alphabet.
    probe = data[:4096] + data[size // 2:size // 2 + 4096] + data[-4096:]
    if b"\x00" * 31 in boundary_mask(probe):
        return encode_segmented(data)
    if len(set(probe)) <= 2:
        result = encode_chunked8(data, 512)
        if result is not None:
            return result
    return encode_plain(data)


def main():
    input_dir = os.environ.get("MAKEFUN_INPUT_DIR", "/input")
    output_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
    name = os.listdir(input_dir)[0]
    with open(os.path.join(input_dir, name), "rb") as handle:
        data = handle.read()
    if data.endswith(b"\n"):
        data = data[:-1]
    if data.endswith(b"\r"):
        data = data[:-1]
    answer = encode(data)
    stem = name[:-3] if name.endswith(".in") else name
    with open(os.path.join(output_dir, stem + ".out"), "wb") as handle:
        handle.write(answer)
        handle.write(b"\n")


if __name__ == "__main__":
    main()
