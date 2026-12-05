---
name: "ECHO — Organizational Memory Design System"
description: "Dark-first atmospheric intelligence design system for Echo, combining luminous electric-blue and violet telemetry accents, restrained dark glass surfaces, and evidence-first editorial typography."
---

## Overview

ECHO is an AI-powered organizational memory system built for software engineering teams. Its visual identity communicates four qualities: **Memory**, **Intelligence**, **Discovery**, and **Trust**. Rather than a generic SaaS dashboard or chatbot, Echo feels like entering a living digital intelligence environment—calm, near-black atmospheric depth illuminated by electric blue and violet memory signals, paired with high-contrast, evidence-first typography.

- **Brand Personality:** Precision-engineered, calm, evidence-driven, and subtly futuristic.
- **Target Audience:** Software engineers, technical leads, and engineering managers who need verifiable historical context without AI hype.
- **Design Style:** Dark-first atmospheric minimalism with restrained dark glassmorphism for floating controls and opaque, high-legibility panels for long-form technical evidence and source documents.

## Colors

Echo uses a deep midnight-navy and near-black foundation (`#05070B` to `#151D2B`) so luminous blue (`#539BFF`), ice cyan (`#72DFFF`), and violet (`#9275FF`) signals read as active intelligence rather than decorative neon. Semantic hues (green `#72D9AA`, amber `#F3BE72`, red `#F17F8A`, neutral `#A0A8B7`) are reserved strictly for verified assumption states, warnings, conflicts, and superseded knowledge.

- **Background & Surfaces:** Layered near-black (`surface: #05070B`, `surface-elevated: #090D15`, `panel: #101622`, `panel-elevated: #151D2B`) prevent pure-black halation while establishing clear spatial depth.
- **Brand Accents:** Electric blue (`#539BFF`) anchors primary actions and active navigation; ice cyan (`#72DFFF`) highlights discovery moments; violet (`#9275FF`) accents secondary memory signals.
- **Semantic States:** Used exclusively for assumption checklists, answer states, and system status—never for decoration.

```yaml
colors:
  surface: "#05070B"
  on-surface: "#F4F7FC"
  surface-elevated: "#090D15"
  on-surface-elevated: "#F4F7FC"
  panel: "#101622"
  on-panel: "#F4F7FC"
  panel-elevated: "#151D2B"
  on-panel-elevated: "#F4F7FC"
  on-surface-variant: "#A5AFC0"
  muted: "#78869A"
  outline: "#232B3A"
  outline-active: "#5A9BFF"
  primary: "#539BFF"
  on-primary: "#05070B"
  primary-container: "#0F2442"
  on-primary-container: "#A8C8FF"
  secondary: "#9275FF"
  on-secondary: "#05070B"
  secondary-container: "#1E1640"
  on-secondary-container: "#CCBEFF"
  ice-cyan: "#72DFFF"
  on-ice-cyan: "#05070B"
  success: "#72D9AA"
  on-success: "#05070B"
  success-container: "#0D2B22"
  on-success-container: "#72D9AA"
  warning: "#F3BE72"
  on-warning: "#05070B"
  warning-container: "#2D210E"
  on-warning-container: "#F3BE72"
  error: "#F17F8A"
  on-error: "#05070B"
  error-container: "#321218"
  on-error-container: "#F17F8A"
  neutral: "#A0A8B7"
  on-neutral: "#05070B"
  neutral-container: "#1B2230"
  on-neutral-container: "#A0A8B7"
```

## Typography

Echo pairs **Space Grotesk** for editorial, geometric display headings with **Inter** for high-legibility body copy and **IBM Plex Mono** for source quotations, timestamps, project codes, and evidence citations (`S1`, `S2`). Desktop body copy sits at `16px` with generous line height (`24px`) for comfortable reading of technical rationale.

```yaml
typography:
  display-lg:
    fontFamily: "Space Grotesk"
    fontSize: 48px
    fontWeight: 600
    lineHeight: 54px
    letterSpacing: -1px
  display-lg-mobile:
    fontFamily: "Space Grotesk"
    fontSize: 32px
    fontWeight: 600
    lineHeight: 38px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Space Grotesk"
    fontSize: 36px
    fontWeight: 600
    lineHeight: 42px
    letterSpacing: -0.75px
  headline-lg-mobile:
    fontFamily: "Space Grotesk"
    fontSize: 28px
    fontWeight: 600
    lineHeight: 34px
    letterSpacing: -0.5px
  headline-md:
    fontFamily: "Space Grotesk"
    fontSize: 24px
    fontWeight: 600
    lineHeight: 30px
    letterSpacing: -0.25px
  title-lg:
    fontFamily: "Space Grotesk"
    fontSize: 20px
    fontWeight: 500
    lineHeight: 28px
  title-md:
    fontFamily: "Inter"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 24px
  body-lg:
    fontFamily: "Inter"
    fontSize: 17px
    fontWeight: 400
    lineHeight: 27px
  body-md:
    fontFamily: "Inter"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 23px
  body-sm:
    fontFamily: "Inter"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 20px
  label-lg:
    fontFamily: "Inter"
    fontSize: 14px
    fontWeight: 500
    lineHeight: 20px
  label-md:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
  label-sm:
    fontFamily: "Inter"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 16px
    letterSpacing: 0.4px
  mono-md:
    fontFamily: "IBM Plex Mono"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 21px
  mono-sm:
    fontFamily: "IBM Plex Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
```

## Layout & Spacing

Echo uses a **12-column fixed-max-width grid** (`max-w-[1280px]`) on desktop with generous breathing room and a strict **4px / 8px spacing scale**. Prefer whitespace and typographic hierarchy over nested bordered boxes.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 48px
  page-margin: 32px
```

## Elevation & Depth

Echo combines **tonal surface layering** with **restrained dark glassmorphism**:
- **Floating Navigation & Discovery Moments:** Translucent dark fill (`bg-panel/80 backdrop-blur-md`) with a crisp `1px` `border-outline` hairline and subtle radial illumination.
- **Evidence & Long-Form Reading Surfaces:** Stronger opaque surfaces (`bg-panel` and `bg-panel-elevated`) for documents, source viewers, evidence drawers, and `AlertCard` sections so text contrast is never compromised.
- **Active Emphasis:** Thin illuminated borders (`border-outline-active/50`) and soft inset top highlights rather than heavy drop shadows.

## Shapes

Geometry varies intentionally by element role to avoid uniform rounded rectangles:
- **Compact Controls & Source Chips:** `8px` (`DEFAULT`) to `12px` (`md`).
- **Standard Cards & Evidence Panels:** `16px` (`lg`).
- **Major Cinematic Panels & AlertCard:** `24px` (`xl`).
- **Floating Navigation Pill & Status Pills:** `9999px` (`full`).

```yaml
rounded:
  sm: 6px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  xl: 24px
  full: 9999px
```

## Motion & Micro-interaction

Motion communicates live memory without distracting from reading. Interactive controls respond immediately (`120ms`); discovery transitions and evidence drawers decelerate smoothly (`280ms`). All animations respect `prefers-reduced-motion` and animate only `transform`, `opacity`, and color.

```yaml
motion:
  state-change:
    duration: 120ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-enter:
    duration: 280ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
  surface-exit:
    duration: 180ms
    delay: 0ms
    timingFunction: cubic-bezier(0.4, 0, 1, 1)
```

## Voice & Content Strategy

- **Tone of Voice:** Calm, precise, evidence-grounded, and transparent. Echo never exaggerates AI certainty or invents metrics.
- **Capitalisation:** `ECHO` in uppercase for brand moments; `Echo` in title case within product copy. Sentence case for headings, labels, and actions.
- **Evidence Distinction:** Original source quotations and backend-established facts are visually distinct from AI-generated explanations and advice (`Suggested check — advice, not fact`).
- **Empty & Uncertainty States:** Use `"Every great memory starts somewhere."` for empty memory, `"Not found in memory."` for unverified queries, and `"Unknown"` rather than guessing when an assumption cannot be verified.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Chip** → `@components/chip.html` — `chip-action`, `chip-input`, `chip-with-icon`
- **Typography** → `@components/typography.html` — `typography-display`, `typography-body`, `typography-label`
