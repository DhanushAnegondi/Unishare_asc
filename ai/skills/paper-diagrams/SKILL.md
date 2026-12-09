---
name: paper-diagrams
description: "Draw a paper's workflow and architecture: PlantUML for the paper's pipeline, algorithm flow, tensor flow and sequence of calls; stack-diagram for the as-built system. Use before code is written for a paper, after each sprint, and whenever the user asks for a workflow, architecture or UML diagram of a paper."
---

# Paper diagrams

Two tools, two jobs. Do not mix them.

| Question the diagram answers | Tool | File |
|---|---|---|
| What does the paper do, step by step? (data to result) | PlantUML activity | `docs/diagrams/workflow.puml` |
| What is inside the model? (blocks, tensor shapes) | PlantUML component or activity | `docs/diagrams/architecture.puml` |
| What happens in one training step or one forward pass? | PlantUML sequence | `docs/diagrams/<name>-sequence.puml` |
| How do the classes and configs of our code relate? | PlantUML class | `docs/diagrams/code.puml` |
| What did we actually build and run? (scripts, files, data, GPU, page) | `stack-diagram` skill | `results/<sprint>/architecture.*` |

## Required per paper

1. `workflow.puml` and `architecture.puml`, drawn from `paper/paper-brief.md` **before code**.
   They are the plan a builder reads. Every box names its paper source (section or equation).
2. One sequence or activity diagram per topic whose order of operations matters.
3. One as-built `stack-diagram` per sprint, drawn from the code that ran, not from the plan.
4. After a sprint, the paper diagrams are compared with the as-built one. A difference is either
   fixed or written to `docs/deviations.md`.

## PlantUML rules

- Start from [the template](assets/templates/workflow.puml). Keep `!pragma layout smetana` so no
  Graphviz install is needed.
- One idea per diagram; more than about 15 boxes means split it.
- Tensor shapes go on the arrows: `x : (B, T, C)`.
- Use the paper's names for components and the notation table's symbols. A box the paper does not
  have (a scaled-down choice, a quantized loader) is colored as a deviation and listed in the
  legend.
- Scale-specific numbers (layers, width) come from the config in the scale plan and are written
  as "paper / here" when they differ.
- ASCII only in labels. No decorative colors: one color for paper components, one for deviations.

## Render

```
python .claude/skills/paper-diagrams/scripts/render_puml.py <paper_name>/docs/diagrams
```

The script needs Java and `tools/plantuml.jar` at the `research_papers` root (or `PLANTUML_JAR`).
It uses `JAVA_HOME` before PATH: on this laptop the `java` on PATH crashes and `C:\java\jdk` works.
Color a box with the suffix form `:text; <<#FDE9D0>>`; the old `#color:text;` prefix is
deprecated in PlantUML 1.2026 and draws a warning banner into the image.
It writes `<name>.png` and `<name>.svg` next to each `.puml` and exits non-zero on a syntax
error. Diagram text is rendered locally; never paste it into an online renderer.

Look at every PNG before reporting: no overlapping labels, no arrow through text, readable at
page width. Rendered files and the `.puml` sources are both committed.

## Done when

- [ ] `workflow.puml` and `architecture.puml` exist, render without error, PNG inspected
- [ ] Every box has a paper source or is marked as a deviation
- [ ] As-built stack-diagram exists for the sprint and was compared with the paper diagrams
- [ ] The results page shows the diagrams in its Architecture tab
