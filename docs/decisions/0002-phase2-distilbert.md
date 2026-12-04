# 0002 Phase 2: fine-tuned DistilBERT (Model B)

Date: 2026-12-04. Result: B did not clearly beat A. A stays champion; B stays challenger.

1. **Setup frozen after two seeds.** distilbert-base-uncased, max_length 512, batch 16, AdamW lr 2e-5,
   weight decay 0.01 (not on biases or LayerNorm), 10% warmup then linear decay, clipping 1.0,
   3 epochs, mixed precision, no class weights. Seeds 42 and 43 gave val macro-F1 0.8044 and 0.8038.
   Checkpoint chosen by val macro-F1. Run 1 is the registered candidate (a 0.0005 edge, effectively a tie).
2. **Trained locally** on the RTX 5050 (torch 2.11.0+cu128). Kaggle was dropped (queue above 1,000).
3. **MLflow.** Runs replayed from metrics.json (tagged logged_via=replay). One registered model,
   issuepilot-labeler: v1 = A, v2 = B run 1, behind one wrapper (title, body in; bug, feature,
   question probabilities out). Aliases: baseline and champion on v1, challenger on v2.
4. **Champion rule, fixed and committed before B saw test:** paired bootstrap, 10,000 resamples,
   95% interval, seed 42. B becomes champion only if the lower end of the B-minus-A macro-F1 interval
   is above zero; a tie keeps A. Test was scored once, through the registry aliases.
5. **Result on test:** A 0.7165, B 0.7183, gap +0.0018, interval [-0.0147, +0.0182], B better in 58.2%
   of resamples. Rule not met, so no alias moved. Per-class F1 (bug / feature / question):
   A 0.902 / 0.776 / 0.471, B 0.907 / 0.818 / 0.430. B's question precision is 0.347 against A's 0.479.
   The cause was not investigated (hypothesis: question share falls from 10.0% in train to 2.3% in test).
6. **Limitation:** A and B do not see the same text. A gets cleaned text (links to "url", code to
   "codeblock", lowercased, template kept); B gets raw title and body. The comparison is between two
   whole pipelines. Follow-up after the project: B retrained on cleaned input, changing nothing else,
   rule written first, and test recorded as used a further time.
7. **Safety:** registered models are pickled (CloudPickle) plus packaged files; only models we
   registered ourselves are loaded.