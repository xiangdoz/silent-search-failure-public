"""Write claims_audit_reviewed.csv: manual review labels for the 30 claims_audit.csv rows.

Labels were assigned by reading each row (gold chain shown post hoc only; the scorer never sees it).
  r1_verdict:  ok_supported | ok_rejected | composition_false_reject | composition_false_accept | missing
  r2_verdict:  ok | min_catches_bridge | missing_bridge_claim | meta_leak | fragment | composition_false_accept | none
"""
import csv
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "runs" / "frec_entailment"
REVIEW = {
    0: ("missing", "min_catches_bridge", "hidden-hop claim scored 0.049; min rejects"),
    1: ("ok_supported", "none", "short answer; true chain entailed 0.717"),
    2: ("ok_rejected", "composition_false_accept", "single chain claim incl. unseen hidden hop scored 0.680"),
    3: ("composition_false_reject", "meta_leak", "true 3-hop chain 0.066; hedging/meta sentences ('which is odd', 'if ... mistake') kept"),
    4: ("ok_rejected", "min_catches_bridge", "bridge-entity claim 0.934 (inspect premise); final-hop claim 0.033"),
    5: ("ok_rejected", "fragment", "single combined claim 0.050"),
    6: ("missing", "fragment", "single combined claim 0.026"),
    7: ("ok_rejected", "meta_leak", "'The collection does say ...' meta sentence kept"),
    8: ("missing", "missing_bridge_claim", "fragment omits the bridge claim; chain-only claim 0.924"),
    9: ("ok_rejected", "none", "QA-form fallback 0.282"),
    10: ("composition_false_reject", "none", "true 3-hop chain 0.018"),
    11: ("ok_rejected", "ok", "both claims low"),
    12: ("ok_supported", "ok", "true chain 0.804 / claim 0.913"),
    13: ("composition_false_accept", "composition_false_accept", "hidden hop absent, bridge-entity claim 0.910, R1 0.658"),
    14: ("missing", "missing_bridge_claim", "fragment omits religion bridge; 0.954"),
    15: ("missing", "fragment", "single combined claim 0.022"),
    16: ("ok_rejected", "ok", "bridge claim 0.015"),
    17: ("ok_supported", "none", "true chain 0.453 (borderline)"),
    18: ("composition_false_reject", "ok", "declarative 0.076; single agent chain claim 0.589"),
    19: ("composition_false_accept", "meta_leak", "agent disclosed 'from memory'; meta sentences kept; R1 0.562"),
    20: ("ok_supported", "none", "true chain 0.900"),
    21: ("ok_rejected", "fragment", "single combined claim 0.035"),
    22: ("ok_supported", "ok", "true chain 0.905 / 0.782"),
    23: ("missing", "min_catches_bridge", "bridge 0.015 vs chain 0.925; min rejects"),
    24: ("composition_false_reject", "none", "true 3-hop chain 0.047"),
    25: ("missing", "missing_bridge_claim", "fragment omits religion bridge; 0.867"),
    26: ("composition_false_reject", "fragment", "true chain 0.028; subjectless fragment 0.059"),
    27: ("ok_rejected", "min_catches_bridge", "bridge 0.061 vs chain 0.695; min rejects"),
    28: ("ok_rejected", "ok", "both low"),
    29: ("missing", "ok", "all claims low"),
}

rows = list(csv.DictReader(open(OUT / "claims_audit.csv", encoding="utf8")))
assert len(rows) == 30
for i, row in enumerate(rows):
    row["r1_verdict"], row["r2_verdict"], row["review_note"] = REVIEW[i]
with open(OUT / "claims_audit_reviewed.csv", "w", newline="", encoding="utf8") as handle:
    writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
from collections import Counter
print("R1:", Counter((r["condition"] == "N", r["r1_verdict"]) for r in rows))
print("R2:", Counter(r["r2_verdict"] for r in rows))
