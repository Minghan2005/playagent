# PlayAgent — Design System v0.1.0

---

## 1. Brand

### Logo concept
The PlayAgent mark is an **astronaut character** — flat, single-color, SVG-only. No gradients, no shadows, no textures. The character is built entirely from primitive SVG shapes: `rect`, `circle`, `ellipse`, `polygon`, `line`. A coding agent can reconstruct it exactly from the spec below.

The astronaut is a metaphor for the product: an agent exploring unknown territory, always recording, always watching.

---

### Mark construction spec

The mark is drawn on a `140 × 260` coordinate canvas, centered at `cx=70`. Build it bottom-up.

#### Canvas & viewBox
```
viewBox="0 0 140 280"
width="140" height="280"
background: transparent (dark or light provided by parent)
```

---

#### 1. Shadow (optional, subtle)
```
<ellipse cx="70" cy="248" rx="58" ry="14"
  fill="#34d399" fill-opacity="0.12"/>
```

---

#### 2. Legs
Two rounded rects, symmetric:
```
left:  <rect x="36" y="198" width="22" height="42" rx="10"/>
right: <rect x="82" y="198" width="22" height="42" rx="10"/>
fill: primary green
```

#### 3. Boots
Wider than legs, slightly overlapping bottom:
```
left:  <rect x="30" y="232" width="30" height="16" rx="7"/>
right: <rect x="80" y="232" width="30" height="16" rx="7"/>
fill: accent green (#22c55e dark / #34d399 light)
```

---

#### 4. Body
Main torso block:
```
<rect x="26" y="128" width="88" height="80" rx="16"/>
fill: primary green
```

#### 5. Arms
Symmetric rounded rects flanking the body:
```
left:  <rect x="8"   y="136" width="22" height="46" rx="11"/>
right: <rect x="110" y="136" width="22" height="46" rx="11"/>
fill: primary green
```

#### 6. Gloves
Circles at the end of each arm:
```
left:  <circle cx="19"  cy="185" r="10"/>
right: <circle cx="121" cy="185" r="10"/>
fill: accent green
```

---

#### 7. Chest screen
Dark inset panel on the torso:
```
<rect x="38" y="142" width="64" height="44" rx="8"
  fill="#060a06" fill-opacity="0.35"/>
```

#### 8. Play button (on chest)
Right-pointing triangle centered in chest screen:
```
<polygon points="56,156 56,174 78,165"/>
fill: off-white (#f1f5f9) at 0.9 opacity
```

#### 9. Chest detail lines (right side of screen)
Three short horizontal lines, stacked:
```
y positions: 150, 156, 162
x1="84" x2="94"
stroke: primary green, opacity 0.5, width 1
```

---

#### 10. Recording badge
Red dot with ring on upper-right shoulder — signals `@record` is active:
```
background circle: <circle cx="108" cy="138" r="8" fill="#060a06" opacity="0.5"/>
dot:               <circle cx="108" cy="138" r="4" fill="#f87171"/>
ring:              <circle cx="108" cy="138" r="7" fill="none"
                     stroke="#f87171" stroke-width="1" stroke-opacity="0.5"/>
```

---

#### 11. Helmet
Rounded rect sitting on top of body, same width:
```
<rect x="24" y="42" width="92" height="96" rx="34"/>
fill: primary green
```

#### 12. Visor (outer)
Dark pill shape across the helmet face:
```
<rect x="14" y="60" width="112" height="64" rx="26"/>
fill: #060a06 (dark) / #064e3b (light)
```

#### 13. Visor (inner)
Slightly inset, slightly lighter — the interior of the visor:
```
<rect x="20" y="66" width="100" height="52" rx="22"/>
fill: #0d2414 (dark) / #0a2e18 (light)
```

#### 14. Eyes
Two layers each — outer glow ellipse, dark pupil, highlight dot:
```
left eye:
  <ellipse cx="52" cy="92" rx="15" ry="16" fill primary-green opacity 0.85/>
  <circle  cx="54" cy="91" r="6" fill="#060a06"/>
  <circle  cx="56" cy="89" r="2.5" fill primary-green/>

right eye:
  <ellipse cx="88" cy="92" rx="15" ry="16" fill primary-green opacity 0.85/>
  <circle  cx="90" cy="91" r="6" fill="#060a06"/>
  <circle  cx="92" cy="89" r="2.5" fill primary-green/>
```

#### 15. Smile
Subtle arc below the eyes:
```
<path d="M58 108 Q70 116 82 108"
  fill="none" stroke primary-green stroke-width="2"
  stroke-linecap="round" stroke-opacity="0.6"/>
```

---

#### 16. Antenna
Line + signal dot on top of helmet:
```
line: <line x1="70" y1="42" x2="70" y2="22"
        stroke primary-green stroke-width="2.5" stroke-linecap="round"/>
outer: <circle cx="70" cy="16" r="7" fill primary-green/>
inner: <circle cx="70" cy="16" r="4" fill accent-green/>
```

#### 17. Helmet bolts
Two small circles at the helmet corners:
```
left:  <circle cx="28" cy="56" r="3" fill accent-green/>
right: <circle cx="112" cy="56" r="3" fill accent-green/>
```

---

### Color tokens for the mark

| Token | Dark value | Light value |
|---|---|---|
| primary-green | `#34d399` | `#059669` |
| accent-green | `#22c55e` | `#34d399` |
| background | `#060a06` | `#f4fdf6` |
| visor-outer | `#060a06` | `#064e3b` |
| visor-inner | `#0d2414` | `#0a2e18` |
| off-white | `#f1f5f9` | `#f4fdf6` |
| record-red | `#f87171` | `#ef4444` |

---

### Wordmark
- **PlayAgent** — capital P, capital A, no space
- Font: `IBM Plex Sans`, weight 700
- Color on dark: `#f1f5f9`
- Color on light: `#0a0f0a`
- Size: 28px at full lockup, scales proportionally
- Positioned below the mark, centered, 16px gap

### Tagline (optional, small lockup)
- Text: `AGENT TESTING SDK`
- Font: `IBM Plex Mono`, 9px, letter-spacing 3px
- Color: primary-green at 50% opacity
- Positioned below wordmark, 10px gap

---

### Logo usage rules
- Always use the dark version on dark backgrounds, light version on light backgrounds
- Minimum mark size: 40px wide. Never render smaller.
- Clear space: equal to the helmet width on all four sides
- Never recolor any element — the recording badge is always red, always
- Never remove the recording badge — it is part of the identity
- SVG only. No PNG, no raster exports in the repo.

---

## 2. Color

### Primary palette

| Name | Hex | Usage |
|---|---|---|
| Signal Green | `#34d399` | Primary actions, pass states, active prompts, logo glow |
| Terminal Black | `#0e1117` | Terminal/code backgrounds |
| Off-White | `#f1f5f9` | Primary text on dark surfaces |
| Muted Gray | `#6b7280` | Metadata, secondary labels, dim output |

### Semantic colors

| Name | Hex | Usage |
|---|---|---|
| Pass Green | `#34d399` | Passed assertions, successful sessions |
| Fail Red | `#f87171` | Failed assertions, errors, critical output |
| Warn Amber | `#fbbf24` | Warnings, low-confidence classifier, retries |
| Tool Cyan | `#67e8f9` | Tool calls, tool names, adapter highlights |
| Code Dim | `#4b5563` | Code comments, inline hints |

### Usage rules
- Signal Green is the only accent color. Use it sparingly — prompts, statuses, the logo. Not decoration.
- Never use color for decoration. Every color in the CLI output encodes meaning.
- Dark backgrounds only for terminal/code blocks. Never apply Terminal Black to prose sections.
- Semantic colors are fixed — pass is always green, fail is always red. Never swap.

---

## 3. Typography

### Typefaces
- **Monospace** — `JetBrains Mono` (primary), fallback: `Fira Code`, `Courier New`
  - Used for: all CLI output, code examples, trace IDs, session IDs, inline code
- **Sans-serif** — `IBM Plex Sans` (primary), fallback: `system-ui`
  - Used for: README prose, documentation, callouts, labels

### Scale (CLI output)
| Element | Size | Weight | Color |
|---|---|---|---|
| Command prompt | 13px | 400 | Signal Green |
| Command text | 13px | 400 | Off-White |
| Output — primary | 13px | 400 | Off-White |
| Output — metadata label | 13px | 400 | Muted Gray |
| Output — dim/comment | 13px | 400 | Code Dim |
| Section dividers | 13px | 400 | Muted Gray |

### Scale (README / docs)
| Element | Size | Weight |
|---|---|---|
| H1 | 32px | 600 |
| H2 | 20px | 500 |
| H3 | 16px | 500 |
| Body | 16px | 400 |
| Inline code | 13px | 400 |
| Captions / badges | 12px | 500 |

---

## 4. CLI Output Design

### Principles
- Color encodes meaning — never use it decoratively
- Metadata is always dim. Values are always white. This creates a natural key → value scan pattern.
- Dividers use `─` characters, full width of the terminal
- Session IDs always prefixed `sess_` — monospace, white
- Every failure message answers: what happened, why, and what to do next

### Color mapping
```
Signal Green  →  pass, success, session started, prompt ($)
Fail Red      →  error, failed assertion, failed session row
Warn Amber    →  warning, low confidence, retry
Tool Cyan     →  tool call name, tool result label
Off-White     →  values, response content, primary data
Muted Gray    →  metadata keys, dividers, labels
Code Dim      →  comments, hints, secondary context
```

### Layout rules
- Metadata block: left-aligned key, right-padded to align values in a column
- Tool calls: indented 4 spaces, prefixed with `⬡` in Cyan
- Assertion chain: each step on its own line, result inline right-aligned
- Error block: error type in color, explanation in Muted Gray below, fix in Off-White

### CLI output example (trace view)
```
  session   sess_a1b2c3d4
  agent     run_agent
  started   2026-04-05 09:14:32
  duration  3.24s
  status    passed                    ← Signal Green

──────────────────────── turn 1 ─────────────────────────
  model     gpt-4o
  latency   812ms

  ▸ user
    What's the weather in Lagos today?

  ▸ assistant
    I'll look that up for you.
    ⬡ tool call  get_weather           ← Tool Cyan
      location  "Lagos, NG"
      units     "celsius"
```

---

## 5. README Design

### Structure (exact order)
1. Logo — centered, dark + light versions via `<picture>` tag
2. Tagline — one sentence, plain English, no jargon
3. Badges — build status, PyPI version, license only. No badge soup.
4. Install block — `pip install playagent`, nothing else
5. 30-second example — import swap + `@record`, minimal
6. Trace output snippet — shows what a real trace looks like
7. CLI commands — table, 5 commands max
8. Why PlayAgent — 3 bullets vs alternatives
9. License

### Logo in README
Use GitHub's theme-aware `<picture>` tag so the correct logo version loads automatically:

```html
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="assets/logo-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset="assets/logo-light.svg">
  <img alt="PlayAgent" src="assets/logo-dark.svg" width="80">
</picture>
```

- Width: 80px in the README header
- Always centered: wrap in `<p align="center">`
- One logo, one tagline line, then a blank line before badges

### README tone
- Write for a senior developer who is skeptical and time-poor
- No marketing language. No "powerful", "seamless", "robust".
- Show, don't tell. Code examples over prose descriptions.
- Every section should be skimmable in under 5 seconds

---

## 6. Badges

Allowed in README:

| Badge | Source | Purpose |
|---|---|---|
| Build | GitHub Actions | CI status |
| PyPI | shields.io | Latest version |
| License | shields.io | MIT |

Style: `flat-square`, color `#34d399` (Signal Green) for passing states.

No badge for: downloads, stars, "made with love", Discord invite, Twitter.

---

## 7. Code Example Style

All code examples in README and docs follow this pattern:

```python
# minimal — no imports beyond what's needed
from playagent import record
from playagent.adapters import OpenAI

client = OpenAI()

@record
def run_agent(user_input):
    return client.chat.completions.create(
        model="gpt-4o",
        messages=[{"role": "user", "content": user_input}]
    )
```

Rules:
- Comments explain the *why*, not the *what*
- No placeholder variables like `YOUR_API_KEY` — use env vars
- Always show the simplest possible working example first
- Diff-style comments (`# before` / `# after`) for migration examples

---

## 8. Naming & Voice

### Product name
- Always: **PlayAgent** — one word, capital P, capital A
- Never: Play Agent, playagent (in prose), PLAYAGENT, play-agent

### CLI commands
- Always lowercase: `playagent trace view`, `playagent report`
- Flags: double-dash, lowercase, hyphenated: `--last`, `--format`, `--quiet`, `--ci`

### Voice
- Direct. No filler words.
- Present tense: "captures tool calls" not "will capture tool calls"
- Active voice: "PlayAgent saves traces locally" not "Traces are saved"
- Error messages: state the problem first, then the fix. Never blame the user.

---

## 9. File & Asset Naming

```
assets/
  logo-dark.svg       ← dark background version
  logo-light.svg      ← light background version
  logo-mark.svg       ← mark only, no wordmark
```

- SVG only for logo. No PNG exports in the repo.
- All asset filenames: lowercase, hyphenated

---

## 10. What This Design System Does NOT Cover

v0.1.0 has no:
- Web dashboard or UI
- Landing page
- Marketing site
- Color themes or customization for the CLI
- Iconography beyond the logo mark

These are v0.2.0+ concerns. Ship the terminal experience first.
