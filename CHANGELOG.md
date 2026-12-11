# Changelog

All notable changes to `resume-skills` will be documented in this file.

## Unreleased

### Interactive Design & Asset Upload Studio, 10 Effects & Custom `design_tokens` (`portfolio-site`)
- **Zero-Dependency Preference & Asset Upload Studio (`portfolio-site/scripts/preference_ui.py`)**:
  - Added a pure Python 3.9+ standard library CLI & `ThreadingHTTPServer` (`--daemon`, `--wait-only`, `--shutdown`, `--port`, `--no-browser`, `--timeout`, `--export-html`) serving an interactive bilingual **Portfolio Design Preference Studio** with a sticky **Live Mini-Portfolio Preview** and proxy-bypass + sandbox `PermissionError` handling.
  - Supports AI-authored `proposals.json` (with 3 fictional fallback proposals), 5 preset starting points, 6-color palette tuning with live WCAG contrast ratio checks and light/dark inversion, typography/layout/surface/density/radius controls, interactive previews for all **10 built-in effects**, module/asset/language toggles, privacy redaction chip editor, and round-trip `preferences.json` output.
  - Added a dedicated **Photo & Visual Asset Upload** section (`POST /api/upload`, `DELETE /api/upload`, `GET /uploads/<slot>/<filename>`, `assets.uploaded`) supporting drag-and-drop portrait, multi-image gallery with bilingual captions, and org/school logos with live mini-preview integration.
- **10 Built-in Effects, Uploaded Asset Wiring & Custom `design_tokens` (`portfolio-site/scripts/render_portfolio.py`)**:
  - Expanded `VALID_EFFECTS` from 5 to **10** zero-dependency effects by adding `scroll-progress`, `card-tilt`, `magnetic-buttons`, `typewriter-headline`, and `confetti-contact` (all respecting `prefers-reduced-motion` and hidden in `@media print`).
  - Added `--preferences <preferences.json>` and direct `design_tokens` support (`palette`, `typography`, `radius`, `surface_style`, `density`, `layout`), automatically computing dark/light surface borders, soft tints, primary button contrast, `pull-lamp` base scheme, and copying `assets.uploaded` into `<out_dir>/images/uploaded/`.
  - Fixed the narrow-viewport (`<=768px`) `#main-nav` occlusion bug by moving `.site-header` `backdrop-filter` onto `.site-header::before`, preventing `.site-header` from trapping `position: fixed` mobile navigation.
- **Docs & CI**: Updated `portfolio-site/SKILL.md`, `portfolio-site/references/portfolio-schema.md`, `README.md`, and `.github/workflows/ci.yml` with end-to-end upload, 10-effect, round-trip, and custom-token assertions.

## v1.3.0 — 2026-12-07

### Bespoke Portfolio Themes, Interactive Effects & Discovery Workflow (`portfolio-site`)
- **Creative Discovery Brief (`portfolio-site/SKILL.md`)**:
  - Added mandatory **Step 0 (4-dimension Creative Discovery Brief)** covering Aesthetic Direction, Assets & Modules, Signature Interactive Effects (1–3 picks), and Public Privacy Boundaries before drafting `portfolio.json` or generating HTML.
  - Added `--audit-only` workflow guidance so Agents can hand-craft bespoke HTML/CSS/JS while still enforcing the deterministic privacy and banned-number gate.
- **5 Distinct Visual Themes & 5 Composable Interactive Effects (`render_portfolio.py`, `references/portfolio-schema.md`)**:
  - Expanded `--theme` / `theme` from 2 to **5 visually distinct themes**: `editorial-warm`, `editorial-sage`, `studio-noir` (high-contrast dark gallery), `swiss-bento` (modular Bento cards + Swiss grotesque typography), and `playful-zine` (dot-grid zine paper + offset hard-ink shadows + sticker tilts).
  - Added **5 zero-dependency composable interactive effects** via JSON (`effects`, `effects_config`) and CLI (`--effects`): `slot-machine` (`[data-slot-spin]`), `custom-cursor` (`#custom-cursor`, fine-pointer desktop only), `pull-lamp` (`[data-pull-lamp]`, toggling light/dark studio ambiance with warm radial glow), `stamp` (`[data-stamp-toggle]` + `[data-stamp-clear]`, capped at 18 seals), and `polaroid-gallery` (`.polaroid-gallery` tilted photo prints).
  - All 5 effects degrade gracefully under `prefers-reduced-motion: reduce` and are cleanly hidden in `@media print`.
  - Added `--audit-only` CLI flag (allows omitting `-o` to run public-safety and library audits with exit code `0`/`1` without writing files).
- **Browser QA Visual Fixes (`render_portfolio.py`)**:
  - Added a full-width frosted glass backdrop (`backdrop-filter: blur(12px)`) and hairline bottom border to `.site-header` so scrolled content no longer bleeds behind the wordmark.
  - Fixed gallery lightbox caption rendering in `build_js()` by cloning `figcaption` child nodes instead of flattening `.textContent`, preserving active-language isolation and spacing between `.frame-number` and caption text.
- **CI Coverage (`.github/workflows/ci.yml`)**:
  - Added automated tests verifying all 5 themes, all 5 interactive effect DOM hooks, and `--audit-only` PASS/FAIL behavior without `-o`.

### Bug Fixes (E2E Audit & Parsing Hardening)
- **`jd-resume/scripts/check_numbers.py`**:
  - Added full `W`/`w` magnitude unit normalization to `万` (including `10W+`, `42w+`, `5W人`) across `NUM_TOKEN`, `normalize_unit`, and `unit_matches_in_line`.
  - Excluded exam/certificate level codes (`CET-4`, `CET-6`, `TEM-4`, `TEM-8`) before number extraction so level digits are not audited as business metrics.
  - Updated `section_has_caution` to inspect `section_heading` and expanded `SOFT_CAUTION` with `待本人确认` and `口径冲突`; added `后台`, `账号`, and `直播` to `STOP_BIGRAMS` to avoid false cross-matches.
- **`jd-resume/scripts/render_resume.py`**:
  - Wrapped `python-docx` imports with an actionable Chinese/English `ImportError` prompt and exit code `2` instead of an unhandled traceback.
- **`experience-library/scripts/export_public_kb.py` & `SKILL.md`**:
  - Fixed `interview` mode clause sanitization so `🔴`-marked clauses (including trailing `(S1；B；🔴 ...)` tags) are dropped before stripping non-`🔴` marker parentheses.
  - Checked `PENDING_PAREN` (`（C｜待核）`) before stripping in `public` mode and expanded `PENDING_WORDS` (`口径冲突|待本人确认|未确认|冲突`) to prevent unverified conflict items from leaking into `public_kb.md`.
  - Added `可用写法|面试讲法|分方向写法` to `META_SECTIONS`, preserved leading 2-space Markdown list indentation during inline whitespace collapse, added `W`/`w` support to `BANNED_NUM_FIND`, and clarified email/phone auto-stripping vs `redact_terms` in `--init-config` and `SKILL.md`.
- **`portfolio-site/scripts/render_portfolio.py` & `references/portfolio-schema.md`**:
  - Added `W`/`w` unit normalization (`w` → `万`) and expanded `HARD_BAN` (`严禁|切勿|不得写|不要写|禁用`).
  - Enforced strict banned-number veto when `bans` is non-empty unless a clean fact has strictly higher context overlap (`clean_score > ban_score and clean_score >= 1`), and selected the highest-overlap clean match for `OK` attribution.
  - Excluded `contact.links` (entries with `href`) from `.metric.zh/.en` labeling in `collect_portfolio_texts`, and added bilingual `value` and `suffix` support across `stats`, `impact`, and `metrics`.
- **CI Regression Coverage**:
  - Added automated regression checks in `.github/workflows/ci.yml` for `W`/`w` unit interception, `CET-6` skipping, `## 待核` caution detection, `interview` trailing `🔴` paren stripping, `public` conflict/indent handling, and bilingual portfolio metrics.

## v1.2.0 — 2026-12-06 (Co-Created with `@ChrissyLing`)

### `portfolio-site` (by `@ChrissyLing`)
- **Standalone & Library-Linked Dual-Mode Bilingual Editorial Site**: Added `portfolio-site/SKILL.md`, `portfolio-site/references/portfolio-schema.md`, and standalone `portfolio-site/references/conventions.md` to turn raw resumes/links (zero-prerequisite standalone mode) or public (`🟢`) experience-library facts into a 6-section bilingual (`zh-CN` / `en`) website (`Hero`, `About & Education`, `Experience Timeline`, `Skills`, `Projects & On-Demand AI Q&A`, `Contact`).
- **Zero-Dependency Static Site Renderer (`scripts/render_portfolio.py`)**:
  - Pure Python 3.9+ standard library; outputs multi-file (`index.html`, `styles.css`, `app.js`) or `--single-file` self-contained HTML.
  - Supports two editorial themes (`editorial-warm` and `editorial-sage`), instant `zh-CN` / `en` switching with Latin serif display vs clean Chinese sans-serif separation, continuous per-organization `--timeline-color` timeline, accessible `data-count` count-up with `prefers-reduced-motion` fallback, click-to-load `data-demo-launch` AI Q&A iframe, optional lightbox gallery, responsive mobile pill navigation, and `@media print` resume styling.
  - Always-on basic public-safety audit by default (blocking `🔴`/`🚫` markers, unconsented CN phone numbers unless `--allow-phone`, and repeatable/comma-separated `--redact` custom terms), plus optional `--audit-library` gate layering `公开导出配置.json` `redact_terms`/`drop_patterns` and hard-banned primary-card number checks.

### `interview-architect` (by `@ChrissyLing`)
- **Evidence-Based Interview Architect Skill**: Added `interview-architect/SKILL.md`, `interview-architect/README.md`, 5 reference playbooks (`evidence-and-stories.md`, `question-design.md`, `domain-playbooks.md`, `mock-and-debrief.md`, `admissions.md`), 2 templates (`assets/intake-template.md`, `assets/prep-pack-template.md`), and 12 behavioral eval scenarios (`evals/scenarios.md`).
- **7 Execution Modes & Cross-Skill Integration**: Supports `full`, `sprint`, `deep-dive`, `mock` (one-question-at-a-time with N/O scoring safeguards), `debrief` (preserving original `Q-ID`s with `NEW`/`UPDATED`/`ARCHIVED` changelogs), `admissions`, and `targeted`, connecting directly to `experience-library` (`export_public_kb.py --mode interview`, `00b_职业叙事与边界.md`) and `jd-resume` drafts while enforcing `CONFIRMED / VERIFIED / INFERRED / MISSING` boundaries.

### CI, Examples & Documentation (by `@ChrissyLing`)
- Added `examples/sample-portfolio.json` (100% fictional Lin Ming persona using `🟢` public facts only).
- Added `.github/workflows/ci.yml` covering skill frontmatter & relative Markdown link validation (0 broken links across all 4 skills and docs), `py_compile`, `export_public_kb.py`, `check_numbers.py` positive/negative cases, `render_portfolio.py` standalone/library-audited positive & negative audit checks (`--redact`, phone blocking, `--allow-phone`), and `render_resume.py` `.docx` generation + `check_numbers.py` verification.
- Refactored root `README.md` into a 5-layer pyramid structure covering the 4-skill full-lifecycle workflow, usage scenarios, reliability guardrails, quick start, and Co-Creators attribution (`@qingyangalan16-arch` and `@ChrissyLing`).

## v1.1.0 — 2026-12-06

### `jd-resume`
- **Targeted Self-Marketing Pitch (`Self-Mkt`)**: Automatically generate two ready-to-send self-marketing pitches tailored to each JD alongside the tailored resume (and available on demand in lightweight mode):
  - **Short Opener (80–130 Chinese chars / 50–80 English words)** for Boss/chat/referral messages;
  - **Email Cover Note (180–260 Chinese chars / 100–160 English words)** with suggested subject line mapping 2–3 core JD requirements directly to verified evidence from the tailored resume.
- **Typography, Spacing & Visual Rhythm Overhaul (`scripts/render_resume.py` & `SKILL.md`)**:
  - Cross-platform Chinese font resolution (`Songti SC` / `Kaiti SC` on macOS, `宋体` / `楷体` on Windows) to prevent LibreOffice from silently falling back to sans-serif `ArialUnicodeMS`.
  - Exact fixed line pitch (`13.6pt` at `normal` 10.5pt) with Chinese `JUSTIFY` alignment and generous inter-entry breathing gaps (`+6.8pt`) so distinct internships/projects separate unmistakably.
  - Automated layout quality checks: enforces a **≥95% minimum vertical page fill** (`--min-fill 95.0`) to eliminate awkward empty bottom space while keeping strict 1-page integrity, flags non-4-char Chinese section headers, flags mismatched bullet-label lengths within the same entry, and catches awkward half-line/orphan endings (`<58%` line width) to support full-line / inverted-pyramid tuning.
  - Flexible experience ordering rules: internships may use chronological or reverse-chronological order to foreground the strongest track match; projects are ordered by title strength, relevance, and outcomes regardless of date.
- Enforces the same anti-hallucination and confidentiality guardrails (only facts appearing in the tailored resume, strict L1–L3 verb discipline, zero 🔴 internal figures, and zero generic clichés).

## v1.0.0 — 2026-12-04 (Initial Public Release)

### `experience-library`
- **Single-Source Experience Library**: Extract sourced facts from resumes, work files, notes, and user interviews into modular Markdown cards tagged along three independent axes: Evidence (`A/B/C/P`), Confidentiality (`🟢/🟡/🔴`), and Verb Strength (`L1/L2/L3`).
- **Cross-Track Narrative Control (`00b_职业叙事与边界.md`)**: Separate immutable core identity, anti-positioning boundaries, track-specific playbooks, project stage ladders, and behavioral/motivation Q&A indices from atomic fact cards.
- **Portfolio, Photo Assets & Proactive Gap Probing**: Track personal websites/portfolios and categorized professional photos (`formal` vs `casual`, with optional AI-assisted generation guidance); proactively surface 2–4 high-leverage missing facts or unrecorded experiences during onboarding and updates.
- **Allow-List Knowledge Base Compiler (`scripts/export_public_kb.py`)**:
  - Zero third-party dependencies (Python standard library only).
  - `--mode public` uses a strict allow-list defined in the user's own `公开导出配置.json` (`open / restricted / exclude` + `redact_terms`), exporting only explicitly marked `🟢` content and `**公开版（🟢）：**` blocks while stripping internal notes, local evidence columns, relative `.md` links, and sensitive terms.
  - `--mode interview` strips `🔴` confidential items while preserving `🟢+🟡` details for private mock interviews, with optional `--track` filtering.
  - Generates a detailed per-file retention and redaction audit report (`--audit`).

### `jd-resume`
- **Four-Layer JD Decomposition & Tailoring**: Analyze hard requirements, core competencies, bonus criteria, and implicit team needs; selectively pick and reorder experiences/modules without fabricating metrics or inflating verb strength; includes a lightweight Q&A mode for quick positioning questions.
- **Proactive High-Leverage Probing & Photo Routing**: Ask targeted follow-up questions before drafting when hard thresholds conflict, core JD requirements look missing, or portfolio/photo assets are absent. Routes photo choices by market and industry (no photo by default for English/overseas/MNC roles; formal suit photo for Chinese finance/consulting/SOE roles; smart-casual photo for Chinese tech/AI/marketing roles; offers AI-assisted generation with realism guardrails if missing).
- **Automated Number & Red-Line Auditor (`scripts/check_numbers.py`)**:
  - Verifies every individual number occurrence in `.md`, `.txt`, `.docx`, or `.pdf` resumes against primary library cards (excluding derived summaries and export folders).
  - Enforces magnitude/unit matching (`%/万/亿/倍/成/k/m/bn`), clause/table-cell-level hard-ban vetoes (`🔴/🚫/不再写/估算/P`), and pending-item (`12_待确认口径.md`) cross-checks.
- **Single-Page Layout Renderer (`scripts/render_resume.py`)**:
  - Converts structured JSON (`references/resume-schema.md`) into editable `.docx`, LibreOffice-rendered `.pdf`, and preview PNGs.
  - Enforces a strict 1-page gate, checks vertical fill ratio, supports `a4` / `letter` paper sizes and four density levels (`relaxed / normal / compact / tight`), and renders centered single- or two-line contact headers with native pure-black clickable Word/PDF hyperlinks for personal websites and project URLs.
  - Supports dedicated English resume typography (`Times New Roman`, italic subtitles, hanging-indent bullets, full-width punctuation detection, no photo by default).
- **Delivery Bundle & Application Tracker**: Standardizes the Markdown review brief (coverage table, diff notes, traceability table, tailored interview pitch) and appends each submission to `00_投递台账.md`.

### Repository & Examples
- Added MIT `LICENSE`, `.gitignore`, `requirements.txt`, and a runnable 100% fictional `examples/` dataset (`examples/sample-library/`, `examples/sample-resume.json`, `examples/sample-resume-draft.md`) covering all three scripts end-to-end.
