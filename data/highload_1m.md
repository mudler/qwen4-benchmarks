### High load and paged serving

These cells push the server past comfortable load: bursts on a server that is already decoding (`busy-*`), a pool smaller than the offered work (`4k-pressure`, `overload`, `recovery`), and long and short traffic mixed (`mixed-*`, `osteady*`). Differences between engines are expected here, not in the short cells. In this phase each cell ran once (n=1). Counts are shown as completed requests over offered requests. Only LocalAI with paging on ran in this phase: the LocalAI paging-off arm was not run, so there is no paging on/off comparison yet.

No cell of this kind has a result yet.

`failed` and `n/s` entries are cells that did not start or are not supported in that run; the reasons are at the end of this report. Gaps in a cell with unequal work are not comparable between engines.

