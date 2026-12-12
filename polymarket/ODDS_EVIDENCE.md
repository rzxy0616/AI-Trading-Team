# Independent ODDS evidence feed

The scanner never treats the Polymarket quote as an independent forecast. To
publish an ODDS probability, supply at least **two distinct external evidence
sources** for the same outcome, each with a probability, confidence (0.1–1.0),
and UTC observation timestamp no older than 30 minutes.

The optional file path is `ODDS_EVIDENCE_FILE`. Its JSON shape is:

```json
{
  "POLYMARKET_TOKEN_ID": [
    {
      "source": "independent-provider-a",
      "probability": 0.63,
      "confidence": 0.8,
      "observed_at": "2026-12-13T00:00:00+00:00"
    },
    {
      "source": "independent-provider-b",
      "probability": 0.59,
      "confidence": 0.9,
      "observed_at": "2026-12-13T00:01:00+00:00"
    }
  ]
}
```

Probabilities are combined in weighted log-odds space. Duplicate source IDs,
stale/future timestamps, invalid probabilities, and low-confidence records are
rejected. Fewer than two accepted sources produces no independent probability
and no edge. This is a fail-closed interface, not a claim that providers are
independent merely because they have different names; source independence and
the quality of their underlying evidence must be verified before use.
