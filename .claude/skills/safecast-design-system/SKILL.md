---
name: safecast-design-system
description: The SAFECAST visual design system in design/ — colors, dose scales, typography, spacing, map and assistant components. Load before building or restyling any screen in app/, choosing a color, drawing a legend or dose scale, adding a logo, or when someone says "make it match the design".
---

# SAFECAST design system

The design system lives in [`design/`](../../../design/). It was built in Open
Design (see the `open-design` skill) and is the reference `app/` follows.

Read, in order:

1. `design/DESIGN.md` — the canonical rules. Start with *Product context*.
2. `design/colors_and_type.css` — every token. Copy the `:root` block or the
   variables you need into `app/`; do not invent colors outside it.
3. `design/preview/*.html` — open in a browser to see each token group.
4. `design/ui_kits/app/` — a clickable prototype of the map shell and the
   radiation-assistant chat; `components/*.jsx` show the intended structure.

Non-negotiables:

- Dose colors are data. The Safecast 15-step gradient and the Chicha 4-bin
  safety scheme are used exactly as defined, never re-tinted for style.
- One unit per visualization: cpm or µSv/h, never both.
- Every measurement view credits Safecast and links https://safecast.org (CC0).
- Logos come from `design/build/`; do not redraw or recolor them.
- Both light and dark themes must work.

`design/SKILL.md` is the same guidance written for agents running *inside*
Open Design; it is kept as exported.
