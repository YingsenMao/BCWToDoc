# CONVENTIONS Hard Constraints

## Purpose
All manual source.md files MUST comply with these rules. Violations will cause build failures.

## 1. Headings
- Use `#`, `##`, `###` for auto-numbered headings (1, 1.1, 1.1.1).
- Each `#` chapter starts a new page.
- Use `<div id="toc-placeholder"></div>` for TOC.
- Use `::: {.page-break}` to force page breaks.

## 2. Safety Boxes
Only use fenced divs for safety information:
```markdown
::: caution
Caution content
:::

::: warning
Warning content
:::

::: note
Note content
:::

::: example
Example content
:::
```

**Blockquote Note**: Must have **exactly one space** after `>`:
```markdown
> **Note:** This is correct.
```
Not: `>Note:` or `>  Note:`

## 3. Images
**Width is MANDATORY**:
```markdown
![](img/fig.png){width="4in"}
```
- Height is auto-calculated. Never hardcode height.
- Standalone images ≥1.5in are auto-numbered "Figure X-Y".
- Images <1in are treated as inline icons.
- 4-space-indented image under ordered-list step renders side-by-side.

## 4. Tables
- Use pipe tables only.
- **NO stray `---` dashed line before a table** (pandoc misreads as grid table → collapses to 1 column).
- Section-header rows must keep the same pipe/column count (else ghost column).
- Use `::: landscape` for wide tables.
- Use `::: tbl-narrow` for narrow first column.

## 5. Lists
- Ordered lists = operation steps (bold blue numbers).
- Unordered lists = parallel information.
- Lists broken by images auto-continue numbering.

## 6. Cross-References
- Use `[text](#lowercase-hyphen-anchor)` for internal links.
- Figure references are handwritten ("see Figure 4-1").

## 7. Optional Cover
Use `cover-qms` + `cover-product` divs for cover page.

## 8. Known Bugs to Avoid
- Blockquote `>` must have single space after.
- No dashed lines before tables.
- Table section headers must match column count.
- All images must have width attribute.
