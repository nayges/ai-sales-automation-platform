# AI-assisted development

* **What the AI assistant did:** wrote most of the backend, frontend, tests, n8n workflows and documentation from the
  project brief; ran the test suites, the n8n live check and the benchmark script; captured screenshots from the running
  app; fixed the failures it found (listed in BENCHMARKS.md).
* **What the owner did:** chose the project and brief, set the constraints (synthetic data only, no fabricated results,
  human approval for external actions), and authorised publication to their GitHub account.
* **How results were kept honest:** every number in the docs comes from a command that was run; anything not run (Docker,
  HubSpot, real LLM) is listed as a limitation.
* **Recommendation for reviewers:** read `backend/app/services/workflow.py` (business rules) and `tests/backend/` first.
