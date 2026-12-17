"""Private within-reader comparisons. Generate local files or score exported votes silently."""
import argparse
import hashlib
import json
from pathlib import Path
import numpy as np
from acoustic import FS, OUT, resample
from listening import HERE, source, balanced, encoded
from external import probe
from trials import table
from vowels import linear_fit
from vowel_data import rows
from guard import train_guard
from compare_attempts import matched, frames, decide
from overlap import mismatch, comparable

KEY = OUT / "crossover-key.json"
DIMENSIONS = ["weight", "breath", "pitch", "size"]


def build():
    clips, pairs = {}, []

    def add(block, kind, a, b):
        # Keep the playback level constant for a given section across pairings.
        keys = []
        for x in [a, b]:
            z = balanced(x)
            level = min(.085, .9 / max(abs(z)))
            key = f"item{len(clips):02d}"
            clips[key] = np.round(z * level * 32768) / 32768
            keys.append(key)
        pairs.append(dict(keys=keys, block=block, kind=kind))

    # File labels define a sampling plan only. First side is consistent in the
    # private key so the UI can randomly reverse A/B and recover signed votes.
    for block, (a, b) in enumerate([(1, 0), (3, 2), (5, 4)]):
        a1, a2, b1, b2 = [source(i, "usb", offset) for i in [a, b] for offset in [0, 11]]
        for x, y in [(a1, b1), (a2, b2)]:
            add(block, "parallel", x, y)
        for x, y in [(a1, b2), (a2, b1)]:
            add(block, "crossed", x, y)
        for x, y in [(a1, a2), (b1, b2)]:
            add(block, "within", x, y)

    for i, mic in [(1, "cam"), (2, "relay"), (5, "headset")]:
        add(-1, "mic", source(i, "usb", 0), source(i, mic, 0))
    x = source(3, "usb", 5)
    add(-1, "identical", x, x)
    digest = hashlib.sha256(b"".join(x.tobytes() for x in clips.values())).hexdigest()[:16]
    versions = {}
    for version in ["032", "040"]:
        name = f"cross_{version}_{digest}"
        probe(name, ((dict(rec_id=k), resample(x, FS, 44100)) for k, x in clips.items()), version)
        versions[version] = table(name).set_index("rec_id").legacy
    weights = linear_fit()[0]
    reg = train_guard(rows("jumps"), weights)
    feat = {k: frames(x, weights, reg) for k, x in clips.items()}
    for p in pairs:
        i, j = p["keys"]
        a, b = feat[i], feat[j]
        assert min(len(a), len(b)) >= 8
        delta = matched(a, b)
        extra = np.median(a[:, -1]) - np.median(b[:, -1])
        _, rel, absolute = mismatch(a[:, 1:-2], b[:, 1:-2])
        use = comparable(rel, absolute) and decide(delta, delta, extra).startswith("consistent")
        p["predictions"] = {v: int(np.sign(d[i] - d[j])) for v, d in versions.items()}
        p["predictions"].update(matched=int(np.sign(delta)), guarded=int(np.sign(delta)) if use else 0)

    key = dict(study=digest, pairs=pairs)
    KEY.write_text(json.dumps(key, allow_nan=False), encoding="utf-8")
    # Keep intended styles, conditions and engine predictions out of the study.
    study = dict(id=digest, cross=True, trials=[dict(keys=p["keys"], kind="natural") for p in pairs],
                 audio={k: encoded(x) for k, x in clips.items()})
    template = (HERE / "listening.html.in").read_text(encoding="utf-8")
    (OUT / "crossover.html").write_text(template.replace("/*DATA*/", json.dumps(study)), encoding="utf-8")
    return key


def grade(key, response):
    if key["study"] != response["study"]:
        raise ValueError("Mismatched study ID")
    pairs = key["pairs"]
    primary, repeats = {}, {}
    for item in response["answers"]:
        i = item["i"]
        dst = repeats if item.get("repeat") else primary
        if type(i) is not int or not 0 <= i < len(pairs) or i in dst:
            raise ValueError("Unexpected or duplicate trial")
        if type(item["flip"]) is not bool or any(item[k] not in [-1, 0, 1] for k in DIMENSIONS):
            raise ValueError("Invalid answer")
        dst[i] = item
    if len(primary) != len(pairs) or len(repeats) != 2 or any(
            x["flip"] == primary[i]["flip"] for i, x in repeats.items()):
        raise ValueError("Incomplete or incorrectly reversed study")
    # Export is already oriented to canonical order by the offline questionnaire.
    result = {"repeats_agree_of_2": {k: sum(primary[i][k] == x[k] for i, x in repeats.items())
                                      for k in DIMENSIONS}}
    for kind in ["parallel", "crossed", "within", "mic", "identical"]:
        group = [i for i, pair in enumerate(pairs) if pair["kind"] == kind]
        clear = [i for i in group if primary[i]["weight"]]
        stats = {"total": len(group), "clear_weight": len(clear)}
        if kind in ["parallel", "crossed"]:
            for name in pairs[0]["predictions"]:
                signed = [primary[i]["weight"] * pairs[i]["predictions"][name] for i in clear]
                stats[name] = dict(agree=signed.count(1), oppose=signed.count(-1), withheld=signed.count(0))
            stats["other_clear_when_weight_clear"] = {
                k: sum(bool(primary[i][k]) for i in clear) for k in DIMENSIONS[1:]}
        result[kind] = stats
    result["consistent_across_all_four"] = []
    for block in range(3):
        votes = [primary[i]["weight"] for i, p in enumerate(pairs)
                 if p["block"] == block and p["kind"] in ["parallel", "crossed"]]
        result["consistent_across_all_four"].append(abs(sum(votes)) == 4)
    return result


def self_test(key):
    # Synthetic votes exercise scoring only. No vote file is written.
    primary = [dict(i=i, flip=bool(i % 2), weight=1 if i < 18 else 0, pitch=-1, breath=0, size=0)
               for i in range(len(key["pairs"]))]
    repeats = [dict(primary[i], repeat=True, flip=not primary[i]["flip"]) for i in [0, 3]]
    data = dict(study=key["study"], answers=primary + repeats)
    out = grade(key, data)
    assert out["repeats_agree_of_2"]["weight"] == 2 and out["mic"]["clear_weight"] == 0
    assert all(out["consistent_across_all_four"])
    assert sum(out["parallel"]["guarded"].values()) == 6
    primary[0]["weight"] = -1
    assert grade(key, data)["consistent_across_all_four"] == [False, True, True]
    try:
        grade(key, dict(data, study="wrong"))
    except ValueError:
        pass
    else:
        raise AssertionError("Mismatched study accepted")
    print("Crossover scoring tests passed with simulated votes. No listener data collected.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("responses", type=Path, nargs="*")
    args = parser.parse_args()
    if args.responses:
        key = json.loads(KEY.read_text(encoding="utf-8"))
        for path in args.responses:
            print(json.dumps(grade(key, json.loads(path.read_text(encoding="utf-8"))), indent=2))
    else:
        self_test(build())
