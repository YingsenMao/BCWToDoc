# Manual PDF Builder QA Checklist

## Purpose
Verify manual.pdf and html/ output against this checklist. All items must pass.

## 1. Cover Page (if present)
- [ ] No header/footer on cover page.
- [ ] Body first page footer is `1 / N`.
- [ ] Last page footer is `N / N`.

## 2. Table of Contents
- [ ] Numbering matches headings.
- [ ] Dot leaders + correct page numbers.
- [ ] **All heading levels have consistent line spacing**.

## 3. Tables
- [ ] No column merging artifacts.
- [ ] Header row is single-line, centered.
- [ ] Tables are full-width.
- [ ] Wide tables render completely on landscape pages (no cropping).
- [ ] **No ghost columns**.
- [ ] **Section header rows have correct column count**.

## 4. Side-by-Side Layout
- [ ] Indented images render side-by-side with steps.
- [ ] Right-column multi-image spacing = normal image spacing.

## 5. Figures
- [ ] Figure captions are only `Figure X-Y`.
- [ ] Thin black border on images.
- [ ] No image stretching/distortion.
- [ ] Small icons have no border.
- [ ] **All images have width attribute**.

## 6. Safety Boxes
- [ ] CAUTION = yellow banner.
- [ ] WARNING = orange banner.
- [ ] NOTE = gray banner.
- [ ] EXAMPLE = green banner.
- [ ] **Blockquote Note renders correctly** (single space after `>`).

## 7. HTML Output
- [ ] Browser opens index.html successfully.
- [ ] Styles match PDF.
- [ ] Anchor links work.

## Verification Method
Use pymupdf to render key pages and visually inspect against this checklist.
