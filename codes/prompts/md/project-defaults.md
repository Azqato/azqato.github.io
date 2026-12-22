---
title: Project Defaults
description: Give any project clear house rules and a ready docs folder in one quick pass, while keeping every rule and document it already has.
meta: Claude Code Prompt
---

Sets up the ground rules and the documentation skeleton a project needs, without the full review the Documentation prompt does. It puts the four documents in place with their headings, writes the standing rules (patch notes on every change, when to test, plain HTML, CSS and JavaScript with Rust for heavy computation, how to handle secrets, licensing, and the rest) into the PRD, including, for a site, a design-standards rule (the Template Interface Web Design Standard and Color Standard: mobile, desktop and print each checked, color roles that pass in light and dark mode, a clean 8.5x11 printout, and a hidden brief for AI agents on every page), and adds the root files a site needs. If the project has no git repository, it sets one up (on a `main` branch, with no commit and no remote, so the first commit stays yours), unless you have deferred version control before: a deferral is recorded in the PRD, and every prompt leaves the project without git until you remove it. Anything the project has already decided wins: its own rules and documents are kept exactly as they are, the defaults only fill the gaps, and any clash is listed for you rather than changed. It reads no source code and checks nothing against it, so it is quick on any project; the sections it cannot write without that review get a placeholder heading, ready for a Documentation run later.

## Prompt

```
Set up this project's standing rules and documentation structure, using sensible defaults. This is not an audit: do not review the codebase, and do not check existing documents against the code. The project's own rules and documents are the source of truth. The defaults only fill the gaps.

The defaults are defined in the Documentation prompt. Before writing anything, fetch it and read it in full, word for word: https://azqato.com/codes/prompts/md/documentation.md. If your fetch tool summarizes or shortens pages, get the raw text another way, such as curl. If you cannot read it in full, stop and tell me. Use its folder structure, required sections, templates, and policy wording exactly. Do not run its audit steps.

Run the whole setup in one pass without stopping to ask me anything. Where a decision is needed, take the default. Where there is none, take the most conservative option: keep existing text, and create, move, or delete nothing that cannot easily be undone. Do all the work yourself in this session, with no subagents.

1. Find what already exists (read-only)
- List the files at the project root and in /docs. Read in full: README.md, CLAUDE.md, every file in /docs, any contributing guide, the licence file, .gitignore, .gitattributes, robots.txt, and sitemap.xml, where each exists. Read the main manifest only for the project's name and type.
- Decide whether the project serves a site (it has pages a browser loads, or a deploy config for one). If you cannot tell, treat it as not serving one and say so.
- Check whether the project is under version control: run `git rev-parse --is-inside-work-tree` from the project root, which changes nothing. A project inside a larger repository counts as under version control. Then look in docs/PRD.md, CLAUDE.md, and README.md for a recorded deferral: a line reading "Version control: deferred by the owner on" followed by a date.
- For each policy listed in step 4, note whether the project already has a rule on that topic, in its docs, CLAUDE.md, or a contributing guide. Read no source code beyond this step.

2. Put the structure in place
- Create /docs if it is missing. Leave existing files where they are: do not move, merge, rename, or delete any document, including one that the Documentation prompt would move into /docs. List those under Questions instead.
- For each of README.md, docs/PRD.md, docs/DESIGN.md, and docs/PATCHNOTES.md: if it does not exist, create it with every required section from the Documentation prompt as a heading, each followed by one line: "Not yet written. A Documentation run fills this in." If it exists, add only the required headings it lacks, with the same line, and change none of its existing text.
- Fill in what needs no review: the project name, and in the README, the live site link or a plain statement that there is no hosted instance, where the files you read give it. Mark anything you are unsure of as uncertain.
- docs/PATCHNOTES.md: if it has no entries, add a first one, v0.1.0 unless the project already states a version, dated from the system clock, recording this setup.
- CLAUDE.md: do not create one if it is missing. If it exists, leave it unchanged.

3. Set up version control
- If the project is already under version control, change nothing here.
- If it is not and a deferral is recorded, leave it without git, and say so in the report. A deferral is my decision, not a gap: do not recommend git again.
- Otherwise run `git init -b main` at the project root. If the project has no ignore file, create a .gitignore holding the Repository Hygiene default's secrets rule (`.env*` followed by `!.env.example`) and one entry for each thing the file listing shows the project generates, such as dependency folders, build output, caches, logs, and editor or operating system files. Copy nothing from a template.
- Make no commit, add no remote, and push nothing. The first commit is mine to make, once I have checked what it would include.
- Record the result under Repository Hygiene in docs/PRD.md: the default branch, that there is no remote yet, and the date git was set up.

4. Write the standing rules into docs/PRD.md
For each policy below, if the project has its own rule, record that rule under the heading and leave it as it is. If it has none, write in the Documentation prompt's default for it.
- Writing Style (record the rule only; do not sweep the project's text for violations)
- Browser Testing
- Verification Environment
- Testing Cadence
- Technology Choices
- Repository Hygiene (a policy record, plus step 3's result or recorded deferral; the only ignore file this prompt may create is step 3's, for a repository it has just set up)
- Licensing. Create LICENSE.md at the root only where the project has no licence of any kind, under the default posture. An existing licence file stays exactly where it is.
- Social Sharing Tags, Page Titles, and Page Metadata (meta description, JSON-LD, and the pointer to a plain-text source with its reading instruction), only where the project serves a site. Record the rule; do not edit any page.
- Design Standards (the Template Interface Web Design Standard and Color Standard), only where the project serves a site. Follow the Documentation prompt's default: it writes the Standards section from Template Interface's adoption guide (https://templateinterface.com/standards/claude-code.md) into docs/DESIGN.md. CLAUDE.md stays unchanged here; list adding the same section to it under Questions. Record the rule; do not edit any page or stylesheet.
- Deprecation and Removal
- Working Practice, including the verification checklist rule, and each rule in CLAUDE.md, with a line saying CLAUDE.md is the copy Claude reads and the two change together
- Under the Roadmap, a verification checklist listing every PRD and DESIGN.md section that describes the code, each marked not yet verified
Where a project's rule and a default differ, keep the project's rule and list the difference under Questions. Never replace one with the other.

5. Root files for a site
Only where the project serves a site:
- robots.txt, if missing: fully open (User-agent: * and Allow: /) with a comment marking that as deliberate, as the Licensing policy describes.
- sitemap.xml, if missing: create it only if the pages a visitor can reach without signing in can be listed from the file listing alone, using the site address the files you read name. Otherwise create none, and list it under Questions.

Limits
- Write only the files this prompt names. Do not edit source code, install anything, or run any version control command that changes state, apart from step 3's `git init`.
- Never put a secret, key, or password into any file.

Check, then report
- Check with a script, not by eye, that every required file exists, every required heading is present in each document, and the project is under version control or has a recorded deferral. Fix anything missing and rerun until the check passes.
- Then report, in this order:
  1. Files created, and headings added to existing files, one line per file.
  2. Version control: already present, set up in this run, or left out because of a recorded deferral.
  3. Policies: which kept the project's own rule and which took the default.
  4. Anything you marked uncertain, and why.
  5. The script check's result.
  6. Questions, numbered so I can answer by number: each difference between a project rule and a default, each document left outside /docs, and anything else you decided without me, each with the default you took meanwhile. Where step 3 set up git, include this one: if I would rather not use version control yet, the new repository, which has no commits, is removed and a deferral is recorded under Repository Hygiene in exactly this form, "Version control: deferred by the owner on YYYY-MM-DD.", so no prompt sets it up again until I remove the line.
- End by saying that the placeholder sections are filled by a Documentation run, which also checks the documents against the code.
```
