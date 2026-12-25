# Phase 124: a list doesn't push a busy provider

Approach: Direct (a small change of when a list starts its next row).

A list kept starting rows while others were told "too many requests", so on a model with a low limit per minute the
rows used up each other's tries. A list now starts nothing new while one of its runs is between two tries, also when
that run waits for a usage limit to reset (`ListRunner._top_up`). Runs already going are not touched.

Tested with set states and a stand-in, not against a provider's real limit.
