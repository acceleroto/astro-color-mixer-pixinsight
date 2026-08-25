# ACE for Siril UI parity

The Qt interface follows the ACE 0.9.600 layout as a visual reference while
using independent Siril branding and assets. The charcoal panels, gold
accents, dense slider rows, three-column arrangement, preview tabs, protection
panel, local selection workflow, and pass viewer are intentionally implemented
as native Siril controls rather than copied upstream artwork.

## Implemented

- Texture `-100..100`, Clarity `-150..150`, and Dehaze `-100..100` controls with
  endpoint guides, center ticks, helper text, numeric entry, and reset buttons.
- Collapsible Advanced settings for all source-compatible percentage fields and
  Clarity response.
- Starless and Stars Present input modes, background/dark-patch protection,
  and star/halo protection. The Protected Overlay is a local-selection-only,
  display-only hatch around an active or selected lasso pass.
- Preview, diagnostic map, Before/After, Fit, 1:1, zoom, pan, and cursor
  position views. Diagnostic frames are rebuilt only for accepted preview
  results and never become the source of a final render.
- Source-coordinate lasso drawing, click-to-add or drag-to-draw input, lasso
  movement, feather/roll-off, inversion, cancel, and ordered local pass
  commit/delete/clear actions.
- Full recipe round trips for global values, Advanced settings, protection,
  and local passes. Final Apply still replays from the immutable source
  snapshot.

## Intentionally deferred

Refine, Expand, Contract, Detail Loupe, Save Current Mask, and Revert are
visible where they establish useful workflow context, but remain disabled.
These actions need a verified Siril host contract or source-defined geometry
semantics; approximating them would produce misleading results. Revert remains
available through Siril's own undo history after a successful in-place Apply.

Protected Overlay is intentionally off by default. It does not visualize the
global background or star protection maps; those remain available through the
diagnostic preview tabs and the processing switches in the Protection panel.

The interface does not claim quantitative PixInsight parity. That claim
requires the versioned external ACE fixtures described in
`docs/external-parity-report.md`.
