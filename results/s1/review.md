# Review, sprint 1 (independent Sonnet reviewer, 2026-12-08)

Verdict: FAIL -> fixed -> 29 GREEN (results/s1/green.txt; RED: results/s1/red-review.txt).
Held: nothing deleted through a link; marker-less rules files kept; manifest listing a real folder safe.

| # | Sev | Finding | Fix | Test |
|---|---|---|---|---|
| 1 | HIGH | attach on the layer or a folder in it wrote into the layer | refuse, exit 2 | test_refuses_the_layer_itself_and_folders_inside_it |
| 2 | HIGH | project .claude/<kind> as a link: writes went into the layer | refuse if .claude or a kind folder is a link | test_refuses_a_project_whose_claude_folder_is_a_link |
| 3 | MED | user junction of the same name replaced; manifest `..`/absolute paths followed | replace only links this tool recorded; manifest paths must be under .claude/ | test_keeps_a_user_made_link_of_the_same_name, test_manifest_paths_outside_claude_are_ignored |
| 4 | MED | detach on unattached project created CLAUDE.md | early return | test_detach_on_unattached_project_changes_nothing |
| 5 | MED | stray begin marker swallowed user text | replace only the last begin..end block | test_stray_begin_marker_never_eats_user_text |
| 6 | MED | non-UTF-8 rules file crashed mid-run | read with errors=replace | - |
| 7 | LOW | registry kept deleted projects | prune in --sync-all | test_sync_all_prunes_deleted_projects |
| 8 | LOW | `skills: [a, b]` misparsed | strip brackets | test_preloads_reads_inline_flow_and_yaml_lists |
| 9 | LOW | file symlink removal | unlink unless a directory on Windows | - |
| 10 | LOW | bad manifest traceback; `--packs ","` silently detached | message + exit 2 | test_empty_pack_list_is_an_error |
| 11 | LOW | tearDown walked through the layer junction | top-down walk, unlink links first | all |
| 12 | LOW | pack list defined twice | catalog imports attach.PACKS | - |
| 13 | LOW | harvest --force deleted before copying | copy to .harvest-new, then swap | manual: --force stack-diagram |
Not done: catalog render/main untested (generated file, checked by eye); CATALOG *global* tags are machine-specific.
