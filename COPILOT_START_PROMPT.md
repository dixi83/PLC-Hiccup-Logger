# First GitHub Copilot Prompt — Review the Project Baseline

Paste the following prompt into GitHub Copilot Chat after extracting this documentation into the root of a new Git repository.

---

You are assisting with the development of the **Siemens S7 Logger**. Before writing any application code, read and review all project documentation, especially:

- `.github/copilot-instructions.md`
- `docs/requirements.md`
- `docs/architecture.md`
- `docs/plc-communication.md`
- `docs/database-design.md`
- `docs/security.md`
- `docs/licensing.md`
- `docs/roadmap.md`
- `docs/decisions.md`
- `docs/open-items.md`

## Task

Perform a documentation and implementation-readiness review for **Phase 1 only**. Do not implement application functionality yet.

## Mandatory protocol scope

- S7-300 and S7-400: classic S7 protocol using `python-snap7`, read operations only.
- S7-1200 and S7-1500: S7CommPlus symbolic access using `s7commplus`, read operations only.
- PUT/GET is prohibited for S7-1200 and S7-1500.
- Do not introduce a fallback from S7CommPlus to classic S7/PUT-GET on S7-1200/1500.
- No PLC write or control operation may be implemented or called under any circumstance.

## What to do

1. Summarize the system requirements and confirmed architectural decisions.
2. Check for contradictions, missing definitions, and requirements that are not testable.
3. Verify current upstream documentation for the proposed PLC libraries and identify their exact supported capabilities and known limitations. Prefer primary project documentation and package metadata. Do not infer firmware support from a PLC family name.
4. Limit physical Phase 1 validation to the available Siemens S7-1516F. Identify the exact details needed for that test; for S7-1200, S7-300, and S7-400, specify software tests and explicitly retain the "not physically tested" limitation.
5. Propose a Phase 1 repository structure and explain the responsibility of each module.
6. Propose the narrow read-only PLC adapter contract. It must not expose write methods or raw library clients outside the adapter.
7. Propose unit, emulator/integration, static safety, and the single S7-1516F physical acceptance test. Do not require separate physical tests for S7-1200, S7-300, or S7-400.
8. Identify dependency and licensing checks required before pinning versions.
9. Update documentation only where a clear correction or clarification is needed. Do not silently change confirmed decisions. Explain every proposed change.
10. Produce a sequenced Phase 1 implementation task list, with one small Copilot task per module or deliverable.

## Output format

Create or update `docs/phase-1-implementation-plan.md` with:

- Executive summary.
- Confirmed decisions.
- Technical risks and mitigations.
- Proposed repository/module structure.
- Adapter interface proposal.
- Dependency/version/licensing review.
- Test strategy and the single S7-1516F acceptance-record template.
- Ordered implementation tasks.
- Definition of Done for Phase 1.
- Unresolved questions requiring the project owner's decision.

Also provide a concise review summary in Copilot Chat, listing any contradictions or decisions needed.

## Restrictions

- Do not generate application source code in this task.
- Do not add dependencies or change dependency versions.
- Do not claim hardware tests have passed unless they were actually run on the specified PLC and firmware.
- Do not present a software-tested family as hardware-verified or guarantee untested model/firmware combinations.
- Do not remove or weaken the no-PLC-write requirement.
- Do not add PUT/GET support for S7-1200/1500.
- Do not implement future features listed as out of scope.
- Do not invent user decisions. Mark uncertainty explicitly.

Begin by inspecting the repository and reading the documents. Then complete the review and create the Phase 1 plan.
