# How To: Write an ICP File

**Goal:** Create an ICP markdown file that produces high-quality, relevant leads.

## Start from the template

Copy the example and edit it:

```bash
cp icp_examples/skillia_spain.md icp_examples/my_icp.md
```

## Fill in all six sections

```markdown
# ICP: [Descriptive Name]

## Target Roles
[Who makes the buying decision? Be specific — "HR Manager" is weaker than
"HR Director" or "Head of People". Include Spanish equivalents if targeting Spain.]

## Company Size
[Write as a natural range: "50 to 500 employees"]

## Industries
[List verticals. More specific = better leads: "B2B SaaS" beats "technology"]

## Geography
[Countries + cities. "Spain, primarily Barcelona and Madrid" works well.]

## Buying Signals
[This section drives lead quality. List observable behaviors:
- Actively hiring for L&D or People Development roles
- Recently received Series A/B funding
- Mentions "plan de formación" in job postings
- Fast headcount growth (visible on LinkedIn)
Be specific — vague signals produce vague leads.]

## Exclude
[What disqualifies a lead immediately?
- Recruiting agencies
- Companies under 50 employees
- HR software vendors (they build their own tools)]
```

## Validate before running

```bash
python -m src.main validate-icp --icp icp_examples/my_icp.md
```

Review the parsed fields. If the LLM misread a section (e.g. geography shows
"Europe" instead of "Spain"), add more specificity to that section.

## Tips for Better Leads

- **Buying signals are the #1 quality lever.** Weak signals = weak leads.
- **Don't write a wish list.** Every criterion you add narrows the result set.
  Start broad, tighten after seeing first results.
- **Mix Spanish and English terminology** in signals and roles — Tavily queries
  will be generated in both languages.

## Related
- ICP format reference: `reference/icp-format.md`
- ICP parsing explanation: `explanation/icp-parsing.md`
