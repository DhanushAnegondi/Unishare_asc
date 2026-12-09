# Capture provenance and inspection

Playwright screenshots documents full-page and element capture. The evidence index and provenance labels below are local harness conventions.

## Capture the intended result

First select captures (changed topology, data model or behavior, UI or benchmark evidence, or an explicit requirement): documentation edits or collaboration alone do not require images. The instructions below apply when a useful or explicitly required capture is selected.

Use an element screenshot for a bounded diagram and a full-page screenshot for a report whose content extends below the viewport. Retain the source document and exact rendering command. Inspect the resulting image for clipped labels, missing icons, unreadable text and off-screen content; successful rendering does not establish visual quality.

Mark architecture as planned or observed. Attach measurement commands, interval, environment and revision to numbers; leave unknown values unknown. A process diagram represents actual handoffs only when grounded in recorded events. Re-render changed sources before delivery.

## Adaptation and pitfalls

Use the runtime approved by the target project; this reference does not waive its container or build requirements. Choose viewport, scale, theme and output paths for the user's export needs. Source HTML can leak local names and screenshots can expose data, so inspect both before sharing. An unavailable renderer is an open capture gap, not a reason to report a PNG was inspected.
