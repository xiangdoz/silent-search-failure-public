# rlx round 2: decisions (written before the result they govern)

2026-11-06 (before any round-2 result): all arms A2/B2/C2 train 100 GRPO steps with exact resume,
same data order (data_seed 0) and failure draws (fail_seed 0), lr 1e-6, warmup 20, KL ref = base.
Eval = the HF checkpoint at step 100.

2026-11-07 11:30, after round-2 results: A2 collapsed during training (grad-norm spikes from
~step 45, KL 0.3 -> 5.4 and valid-action ratio 0.99 -> 0.18 by step 100; its step-100 outputs
are degenerate, NO_FINAL 100%). B2 and C2 trained without collapse (valid-action ratio ~1.0 at
step 100). Round-1 B (step 100) and B2 agree (Einf natural V2 0.94 vs 0.91).

Decision (Alan, 2026-11-07, before A3 runs): rerun A once as A3 with A2's exact settings.
Rule fixed now: if A3 also collapses (valid-action ratio < 0.9 in its last training steps or
degenerate step-100 outputs), all three arms are rerun with lr 5e-7; otherwise A3 step 100 is
compared with B2 and C2 step 100. A2's step-100 checkpoint is deleted for disk space; its eval
rows (eval_out/A2.jsonl) are kept.
