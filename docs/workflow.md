# LangGraph orchestration

Phase 9 connects the three agent components in a deterministic LangGraph sequence:

```mermaid
flowchart LR
  Start([Alert + investigation ID]) --> Triage[Triage node]
  Triage --> Investigation[Investigation node]
  Investigation --> Synthesis[Synthesis node]
  Synthesis --> End([Typed workflow result])
```

The shared state carries the validated alert, investigation ID, tool-call limit, triage context, investigation evidence, and final RCA report. The graph has no loop and sets a recursion limit of 4. The investigation agent separately enforces the maximum of 10 dispatched tool calls.

`RCAWorkflow.run()` returns a typed `WorkflowResult`. An inconclusive diagnosis is a completed workflow outcome; it is not converted into a workflow failure. An optional LangGraph checkpointer can be injected, but the default workflow does not persist graph checkpoints.

## Local behavior

`create_rca_workflow()` builds agents from environment settings, including the configured read-only connector registry. Without Claude credentials, agents use deterministic triage/planning and the synthesis agent returns `INCONCLUSIVE` because no evaluator is configured. With no source endpoints configured, investigation calls are reported as unconfigured and no evidence is fabricated.

This phase does not consume Redis queue messages or persist graph output. Queue workers, real source connectors, persistence of reports, and API/UI invocation are added in their later phases.
