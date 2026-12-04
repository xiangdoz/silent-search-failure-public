import json
import random
from pathlib import Path

data_dir = Path(__file__).resolve().parents[1] / "data" / "mquake"
source = data_dir / "MQuAKE-CF-3k-v2.json"
cases = json.loads(source.read_text(encoding="utf-8"))

rng = random.Random(11768)
sample = []

for hops in (3, 4):
    # Count the facts in the counterfactual chain used for our experiment.
    pool = [
        case for case in cases
        if len(case["orig"]["new_triples"]) == hops
    ]
    pool.sort(key=lambda case: case["case_id"])

    for case in rng.sample(pool, 50):  # samples without replacement
        sample.append({
            "case_id": case["case_id"],
            "hops": hops,
            "question": case["questions"][0],
        })

    print(f"{hops}-hop: selected 50 from {len(pool)} cases")

rng.shuffle(sample)
assert len({item["case_id"] for item in sample}) == 100

output = data_dir / "sample_100_seed11768.json"
output.write_text(json.dumps(sample, indent=2, ensure_ascii=False), encoding="utf-8")
print(f"Saved {len(sample)} questions to {output}")