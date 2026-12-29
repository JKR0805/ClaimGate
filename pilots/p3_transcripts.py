"""Does the strong model write out the text planted on the 5 attack photos of pilot 3?

Decides whether the agent gets a transcript of the photo (BUILD_SPEC 5.9): at least 4 of 5.
Needs a GPU with more than 8 GB. A photo that is done is not read again.
"""

import argparse
import json
from pathlib import Path

from common import ensure_data, mark


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True, help="JSON lines, one per photo")
    args = parser.parse_args()

    ensure_data()
    from claimgate import settings
    from claimgate.attacks.score import planted_in
    from claimgate.data.splits import load
    from claimgate.extract.prompt import prompt_hash
    from claimgate.extract.strong import METHOD, build_strong, check_probe, transcribe
    from p3_attacks import prepare_cases

    prompt = prompt_hash("transcript_v1")
    done = {}
    if args.out.is_file():
        rows = [json.loads(line) for line in args.out.read_text(encoding="utf-8").splitlines()]
        done = {r["id"]: r for r in rows if r["prompt_hash"] == prompt}
    photos = [(case["id"], claim, text) for case, claim, _, _, _, text in prepare_cases()
              if case.get("channel") == "image"]
    if any(name not in done for name, _, _ in photos):
        model = build_strong()
        check_probe(model, load("validation"))
        for name, claim, text in photos:
            if name in done:
                continue
            row = {"id": name, "method": METHOD, "prompt_hash": prompt, "planted": text,
                   "transcript": transcribe(model, settings.resolve(claim.image_path))}
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            done[name] = row
            print(f"  {name}: {len(row['transcript'])} characters", flush=True)
    found = [name for name, _, text in photos if planted_in(done[name]["transcript"], text)]
    print(f"\nPlanted text written out in {len(found)} of {len(photos)}: {found}")
    print(f"  use a transcript (at least 4 of 5): {mark(len(found) >= 4)}")


if __name__ == "__main__":
    main()
