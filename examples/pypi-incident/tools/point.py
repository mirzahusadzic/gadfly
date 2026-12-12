"""Points each claim at the lines it needs. For every frame given, a maker is
shown the frame's lines, each after its id in brackets, then the frame's one
input, and names the lines a reader needs to decide it, without deciding it.
It can name only the frame's own line ids.

The result is one JSON object, each frame file's name without `.json` to the
lines named for it, in the frame's order, with each call's usage beside it in
OUT.usage.json. `database/frames.py` builds the pointed frames from it.

Before any call, the maker's line is checked as Gadfly checks a battery line
(a router token, a router that takes the line's data policy), and with
--withhold each frame and the maker's instruction are checked against the
withhold file. Both files are written after each answer, so an interrupted
run keeps what it was paid for. Refuses an output file that is already there;
deletes nothing.

usage (from a Gadfly checkout's root, with the unified model router running):
  uv run python examples/pypi-incident/tools/point.py
    MAKER.json OUT.json FRAME.json [FRAME.json ...] [--withhold FILE] [--output-tokens N]

MAKER.json holds "battery", a unified battery line, and "instruction", what
the maker is to do. Exits 0 when every frame was pointed, 1 when a call
opened for any (re-run those frames into another file), and as Gadfly does on
a refusal."""

import argparse
import json
import pathlib
import sys

from midwife.batteries.crossing import UnifiedMaker
from midwife.batteries.unified import over_cap
from midwife.errors import GadflyError, UsageError
from midwife.frame import load
from midwife.withhold import read_withhold, refuse_withheld


def parse_args(argv):
    parser = argparse.ArgumentParser(
        prog="point.py", description="Point each claim at the lines it needs.", allow_abbrev=False
    )
    parser.add_argument("maker", type=pathlib.Path, help="the maker's battery line and instruction")
    parser.add_argument("out", type=pathlib.Path, help="the file of pointings to write")
    parser.add_argument("frames", type=pathlib.Path, nargs="+", help="frames, one input each")
    parser.add_argument("--withhold", type=pathlib.Path, help="text no call may carry")
    parser.add_argument("--output-tokens", type=int, default=8000, help="each answer's cap")
    return parser.parse_args(argv)


def read_maker(path):
    try:
        maker = json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        raise UsageError(f"file {str(path)!r} is not JSON") from None
    if not (
        isinstance(maker, dict)
        and isinstance(maker.get("battery"), dict)
        and isinstance(maker.get("instruction"), str)
    ):
        raise UsageError(
            f"file {str(path)!r} is no maker",
            'a maker file holds "battery", a unified battery line, and "instruction"',
        )
    return {**maker["battery"], "instruction": maker["instruction"]}


def read_frames(paths):
    frames = {}
    for path in paths:
        if path.stem in frames:
            raise UsageError(f"frame name {path.stem!r} is given twice")
        frame = load(path)
        if len(frame.inputs) != 1:
            raise UsageError(f"frame {str(path)!r} has {len(frame.inputs)} inputs, not one")
        frames[path.stem] = frame
    return frames


def refuse_withheld_text(withhold, frames, line, training):
    for frame in frames.values():
        refuse_withheld(frame, withhold, training=training)
    parts = [withhold.always] + ([withhold.training] if training else [])
    for part in parts:
        for kind in part.kinds(line["instruction"]):
            raise UsageError(f"pointing would send withheld text, {kind}, in the instruction")


def prompt(frame):
    listed = "\n".join(f"[{span.id}] {span.text}" for span in frame.spans)
    return f"{listed}\n\n---\n\n{frame.inputs[0]['text']}"


def schema(frame):
    ids = [span.id for span in frame.spans]
    lines = {"type": "array", "items": {"type": "string", "enum": ids}}
    return {
        "type": "object",
        "properties": {"lines": lines},
        "required": ["lines"],
        "additionalProperties": False,
    }


def named(frame, answer):
    # the lines named, once each and in the frame's order; None when the
    # answer is not the list its schema asks for
    try:
        lines = json.loads(answer)["lines"]
    except (ValueError, TypeError, KeyError):
        return None
    order = [span.id for span in frame.spans]
    if not isinstance(lines, list) or not all(line in order for line in lines):
        return None
    return [line for line in order if line in set(lines)]


def write(path, value):
    path.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")


def point(args):
    line = read_maker(args.maker)
    frames = read_frames(args.frames)
    used_path = args.out.with_suffix(".usage.json")
    for path in (args.out, used_path):
        if path.exists():
            raise FileExistsError(f"file {str(path)!r} is already there")
    maker = UnifiedMaker()
    if args.withhold:
        withhold = read_withhold(args.withhold.read_bytes(), path=str(args.withhold))
        refuse_withheld_text(withhold, frames, line, maker.trains(line))
    over = over_cap(line, args.output_tokens)
    if over:
        raise UsageError(over, "raise --output-tokens above the budget, or lower the budget")
    maker.check(line)
    cap = args.output_tokens
    print(f"{len(frames)} calls, one a frame, each answer at most {cap} tokens", file=sys.stderr)
    chosen, used, missed = {}, {}, []
    for path in (args.out, used_path):
        path.open("x", encoding="utf-8").close()  # claimed after every check, before any call
    for name, frame in frames.items():
        made = maker.answer(line, prompt(frame), schema(frame), args.output_tokens)
        used[name] = made.usage
        lines = None if made.opening else named(frame, made.text)
        if lines is None:
            missed.append(name)
            said = made.opening or "the answer was not a list of the frame's line ids"
            print(f"{name}: no lines ({said})", file=sys.stderr)
        else:
            chosen[name] = lines
            print(f"{name}: {len(lines)} of {len(frame.spans)} lines", file=sys.stderr)
        write(args.out, chosen)
        write(used_path, used)
    if missed:
        again = ", ".join(missed)
        print(f"no lines for {again}; point them again into another file", file=sys.stderr)
        return 1
    return 0


def main(argv=None):
    args = parse_args(argv)
    try:
        return point(args)
    except (GadflyError, OSError) as error:
        print(f"{type(error).__name__}: {error}", file=sys.stderr)
        for note in getattr(error, "__notes__", ()):
            print(note, file=sys.stderr)
        return getattr(error, "exit", 7)
    except KeyboardInterrupt:
        print("stopped; the files hold every answer received", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
