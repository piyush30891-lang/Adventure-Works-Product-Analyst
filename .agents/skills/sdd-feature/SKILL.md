---
name: sdd-feature
description: >-
  Use when planning, implementing, or updating a feature or behavioral bug fix
  in this repository using Spec-Driven Development (SDD).
---

# SDD Feature Workflow

Follow this sequence for any behavior change in `Adventure-Works-Product-Analyst`.

## Steps

1. **Check invariants first:** Read `specs/constitution.md` and `specs/architecture.md` to confirm the request does not violate read-only DuckDB, secret handling, or UI limit rules.
2. **Draft or locate the spec:** Copy `specs/features/_template.md` to `specs/features/<kebab-case-name>.md` (or update the existing spec). Complete Goal, Non-Goals, Requirements, Technical Design, Tasks, and Acceptance Criteria.
3. **Align contracts before coding:** If tools, SQL filters, env vars, or architecture change, update `specs/tools-contract.md` or `specs/architecture.md` before modifying code.
4. **Confirm before editing code:** If requirements are ambiguous or conflict with `specs/constitution.md`, pause and confirm the spec with the user before writing code.
5. **Implement minimally:** Edit only the files listed in the spec's Technical Design. Set the spec status to `In Progress`.
6. **Verify:**
   - Run the checks listed in the spec's Test Plan.
   - If `tools/db_tools.py` or `agents/analyst_agent.py` changed, run the `verify-sql-security` checks.
   - Record results in the spec's **Verification Log** table and mark status `Verified`.
7. **Sync docs:** Ensure `specs/` accurately reflects the final implementation before committing or opening a PR.
