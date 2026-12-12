# AI Workflow Framework

Catch unsupported numbers in AI-assisted analytics before a briefing reaches decision-makers.

**Workflow** · Scope approved CSV evidence → draft claims → verify independently in SQLite → record human sign-off → release.

**Example output · Verified Contoso net sales**

| Month | Net sales (USD) |
| --- | ---: |
| Jan 2025 | 2,868,051.21 |
| Feb 2025 | 3,462,361.51 |

This excerpt comes from `python demo.py`. The report also records the data source, evidence checksum, and demonstration reviewer.

## Workflow details

The offline implementation packages the business question and allowable evidence for a producer, verifies the returned claims with an independent calculation, and records a human decision for the exact reviewed revision.

The implementation carries forward the published workflow of giving a model bounded context and checking the result before delivery. The demo uses two months of published Contoso training aggregates from the retail portfolio. [Practical Claude AI Guide](https://aalaklabi.com/en/library/claude-ai-guide/) · [Retail data source](https://github.com/aalaklabi/retail-margin-analysis/blob/main/data/sales-by-month-and-channel.csv)

~~~mermaid
flowchart LR
    A[Brief and approved CSV] --> B[Bounded context packet]
    B --> C[Producer returns structured claims]
    A --> D[Independent SQLite verification]
    C --> D
    D --> E[Human signs off on verified revision]
    E --> F[Recompute, compare hashes, render briefing]
~~~

## Run the demo

Install Python 3.10+ and use the standard library. From the repository root:

~~~sh
python demo.py
~~~

The demo executes all five stages against the bundled public-source excerpt, displays the report, and verifies that a changed claim, a tampered review, and a stale approval block release. It creates the demonstration files in a temporary directory.

## Use it with your own approved data

Use a UTF-8 CSV of aggregate rows. The grouping column uses YYYY-MM and the numeric column has at most two decimal places. Create a brief in the same form as [the example](examples/brief.json) and create a local output directory.

~~~sh
mkdir run
python workflow.py prepare examples/brief.json examples/fixture.csv --out run/context.json
python workflow.py draft run/context.json --out run/draft.json
python workflow.py verify examples/brief.json examples/fixture.csv run/draft.json --out run/review.json
python workflow.py approve run/review.json --reviewer "Named reviewer" --out run/approval.json
python workflow.py release examples/brief.json examples/fixture.csv run/draft.json run/review.json run/approval.json --out run/report.md
~~~

### Context engineering and orchestration

The preparation step selects the requested periods and exposes only aggregate totals, row counts, context constraints, a source link and hashes. A producer can use the deterministic draft command or return the same JSON structure from an external model using only the context packet. Review starts from the original CSV and recomputes amounts in integer cents with SQLite, independently of the preparation step’s Python Decimal arithmetic. Missing coverage, a changed input file, an unsupported claim or approval for a different review revision blocks release.

The [example input](examples/brief.json) defines the metric, grain and questions. [See the output contract](CONTRACT.md) for a draft and review example. The [source notice](examples/SOURCE.md) describes the data excerpt and its attribution.

### Practical limits

The implementation verifies period sums and renders a short numeric report. It leaves metric choice, admissibility of sources, and interpretation to the analyst and reviewer. Approval is a local file assertion rather than a cryptographic identity. The local workflow neither calls models nor publishes reports. An external producer may supply a draft in the specified format.
