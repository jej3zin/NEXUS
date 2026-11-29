# NEXUS Cognition Engine — v1.4.0

## Initial implementation
Stateless symbolic engine, authenticated local API, Guardian checks before and after computation. Evidence records carry identifier, claim, stance, source and statement; conflicting assertions are reported, never automatically resolved or promoted. Sources are supplied by the caller, not independently verified.
Binary structural causal model: up to 24 nodes, explicit root assumptions and fixed AND/OR/NOT equations, maximum four parents, acyclic graph. Interventions replace an equation with a specified Boolean value; baseline and alternate scenario evaluated under the same fixed assumptions. Contradictory observations cause abstention. This is a conditional simulation, not discovery or verification of causal effects, and not general counterfactual inference with latent variables.
Single-event Bayesian update accepts a prior and two conditional likelihoods supplied by caller; zero-probability evidence causes abstention. Estimates are explicitly uncalibrated. No automatic confidence from model text.
POST /api/v1/cognition/evidence, /simulate, /estimate. No external calls, actions, writes, memory promotion, or arbitrary equations. Computation bounded by input limits. Inherited same-user native authentication, Guardian audit and revocation.
## Remaining scope
Abstract reasoning, calibrated forecasting against observed outcomes, persistent reviewed evidence links, local neural proposal, integration with project planning. Full Foundation API tests, CI and native smoke remain acceptance gates. No merge or release yet.
## Verification
From apps/backend: uv run --locked pytest -v tests/test_cognition.py

## Desktop and validation
The Cognition panel calls only three fixed local Tauri routes, with examples of evidence conflict, hypothetical causal simulation and a conditional probability update. Editable JSON, plain-text output; no execution or automatic memory writes. Native compilation and full app authentication/revocation regression remain pending. The symbolic core's 23 pytest cases passed locally with exact Git blob hashes verified: cognition.py b5a4387 and test_cognition.py 1009590 (Python 3.13.5, pytest 9.0.2). API lifecycle test is versioned but not yet run against full Foundation.
