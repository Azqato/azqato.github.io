---
title: Design Standards
description: Bring a new or existing site up to the Template Interface color and web design standards, with every gap on a roadmap and the rules kept for later work.
meta: Claude Code Prompt
---

Brings a project up to the Template Interface Color Standard and Web Design Standard, and makes them its house rules. The steps come from Template Interface's own adoption guide, which Claude downloads and reads in full each time, so the prompt always runs the guide's current version as its author keeps it up to date.

Claude reads both standards, surveys the project, and records the work as numbered roadmap items. On an existing site it audits every rule and checklist item, starting with the pages most visitors see, and notes for each gap where it is, which rule it breaks, and whether it was measured or only seen in the code. On a new project it sets up the foundations instead: the color tokens, a stylesheet that uses only roles, a light and dark switch, print styles, a brief for AI agents, and a check script. It proposes a plan and waits for your go-ahead.

Then it maps the color roles into the project's own tokens, keeps your brand color unless you decide otherwise, checks every page on mobile, desktop and US Letter paper by rendering and measuring, and writes a Standards section into the project's docs so later sessions follow the same rules and notice when a standard changes. It never commits or publishes anything: changes are left ready for you, grouped by roadmap item.

## Prompt

```
Bring this project up to the Template Interface Color Standard and Web Design Standard, and make them its house rules for future work.

The steps are in Template Interface's adoption guide, which its author keeps up to date: https://templateinterface.com/standards/claude-code.md
- Download it with curl and read the whole file before doing anything. A fetch tool that summarizes drops the steps. If it cannot be downloaded, stop and tell me; never run it from memory.
- The text above its first "---" line is a note for people. Follow everything below that line, step by step, in order.
- It sends you to the standards and their files, each read in full as it says: the Web Design Standard (https://templateinterface.com/standards/web-design/), the Color Standard (https://templateinterface.com/standards/color/), its tokens (https://templateinterface.com/standards/color/tokens.css and https://templateinterface.com/standards/color/tokens.json), and its palette and roles as data (https://templateinterface.com/standards/color/data.js).
- The live guide and standards are the source of truth. If they differ from anything said here, follow them, except for the rules below.

These rules take precedence over the guide:
- Do not commit, push, deploy, or publish anything. Where the guide says to commit, finish the change, check it as the guide says, and list it as ready to commit with its roadmap IDs. Committing is my decision.
- Where the guide or a standard disagrees with this project's own rules (CLAUDE.md, the docs, a design system), quote both and ask me which wins. Do not settle it yourself.
- If this session has already done part of a step (for example surveyed the project, or read a standard, in an earlier prompt), do not redo it unless a file it depended on has changed. Say what you skipped and where it was done.
- The version and date of each standard are on the line near the top of its page that starts "Standard · Version". Today's date comes from the system clock.
- Where the guide says to drag slowly between widths, step the width from 320px to 1920px in 20px steps instead, measuring overflow by script.
- Keep screenshots and other scratch files in the system temp folder, not in the project.

Finish with the report the guide asks for, then the changes ready to commit, grouped by roadmap ID, and anything you could not check.
```
