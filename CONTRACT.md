# Interchange contract

The brief names an approved aggregate CSV, one decimal metric, a YYYY-MM column, a list of two to twelve periods, a unit and a question. The context packet contains the selected totals and counts, plus the SHA-256 digests of the original brief and CSV. Drafts contain only three defined fields.

~~~json
{
  "contract": "analytics-brief/v1",
  "context_sha256": "<sha256 of the context as canonical JSON>",
  "claims": [
    {"period": "2025-01", "total": "2868051.21"},
    {"period": "2025-02", "total": "3462361.51"}
  ]
}
~~~

Period order follows the brief. Totals are fixed two-decimal strings. To see the generated digest, run the example or use the draft step to create the initial draft for an external producer to fill.

A successful review produces **status**, **context_sha256**, **draft_sha256**, and **periods_checked**. Human sign-off records **decision**, **reviewer**, and **review_sha256**. Release recalculates the current review, verifies digest equality, and produces a Markdown table with provenance.
