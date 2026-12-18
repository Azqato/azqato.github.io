---
title: Organize Files
description: Sort every file in a project into clear, standard folders: a full inventory first, a move plan you approve, then each move with every reference updated.
meta: Claude Code Prompt
---

Organizes a project's files into a clear, standard folder layout, starting at the root and then working through every folder. It only organizes: it never deletes, retires, archives or renames a file, and it changes a file's contents only to update a reference to a file it moved.

It begins with a read-only inventory. Every file gets one line saying what it does, what reads it, and whether its place is fixed. Root-only files (README, licence, CLAUDE.md, ignore files, package and lock files, tool configs, `robots.txt` and other files a host or browser looks for at the root) always stay where they are, and so do the framework's own folders (`app/`, `public/`, `src/routes/` and the like) and any folder the project already uses. Everything else that fits a category goes into a standard folder, which is created only when a file actually needs it: `docs/`, `scripts/`, `src/`, `data/`, `tests/`, and `assets/` with `css/`, `js/`, `img/`, `icons/`, `fonts/`, `audio/`, `video/` and `downloads/`, among others.

Before anything moves, it shows you the plan one area at a time, the root first, with every reference each move will update, and waits for your OK. Files that look unused are flagged for you to decide about separately. Two changes are never made in the run, only written up in the project's roadmap for you to review: moving a page a site serves (its address would change) and renaming an existing folder. It moves files with git where the project uses it so their history follows, checks the result with the project's own build and tests and by loading every page, records the folder rules in the docs, and commits nothing.

## Prompt

```
Organize this project's files into a clear, standard folder layout. Work through the whole project: the root first, then every folder. This prompt only organizes. It never deletes, retires, archives, or renames a file, and it changes a file's contents only to update a reference to a file it moved. Nothing moves until I approve the plan.

Ground rules
- Never move a root-only file (the list is under Root-Only Files below), and never suggest moving one.
- Never move a tool's config file away from where its tool expects it, and never fold one file's settings into another (for example into package.json).
- Never delete, retire, or archive anything. A file that looks unused is still organized like any other, and flagged for me to decide about separately.
- Never rename a file while moving it. A move changes only the folder, so every reference can be checked against the same filename.
- Never create an empty folder or a placeholder file. Create a folder only when a file is moving into it.
- Never rewrite a file's contents, except to update a reference to a file this run moved.
- Never open or print the contents of a file that holds secrets (.env and its variants, private keys, credential files). Describe it from its name, and leave it where it is.
- Leave alone: anything the ignore file excludes, dependency folders (node_modules, vendor directories a package manager fills, virtual environments), build output (dist, build, .next, out, coverage), git submodules, and symbolic links. List them in the inventory as skipped, with the reason.
- Two kinds of change are never made in this run, only recommended and written up as roadmap items (see Phase 6): moving a page a site serves, because its address would change, and renaming a folder the project already has.
- Do not commit, push, deploy, or publish anything.
- Where these rules and something the project's own docs or CLAUDE.md say disagree, follow the project, and list the difference under Questions.
- Do the work yourself in this session, with no subagents.

Phase 1: Read the project (read-only)
- Read README.md, CLAUDE.md, every file in docs/, and any contributing guide, where they exist. Note any rule they set about folders, file names, or where things go, and any recorded folder layout (often a Folder Structure section in docs/PRD.md).
- Read the manifests (package.json, pyproject.toml, requirements.txt, Gemfile, go.mod, Cargo.toml, composer.json and the like), the ignore files, the deploy configuration (wrangler.toml, vercel.json, netlify.toml, firebase.json, a GitHub Pages workflow, a Dockerfile), and the CI workflows in .github/workflows/.
- From what you read, decide and write down:
  - Each framework and platform the project uses, with its version from the manifest or lockfile. If it is not in the Framework Folders table below, read that framework's current documentation for the folders it expects. If you cannot find out, mark the framework's layout unknown and leave every folder it might own alone.
  - Whether the project serves a site, and from where. On a site with no build step, a page's file path is its web address, so moving the file moves the page. If you cannot tell, treat every HTML file as a served page and say so.
  - Whether it has a build step, a test command, a type check, and a lint command, and the exact commands.
  - Whether it is under git (git rev-parse --is-inside-work-tree).
  - Whether it is a monorepo (workspaces in package.json, pnpm-workspace.yaml, apps/ and packages/). If it is, treat each package as its own project for this run: its root is the package folder, and its own framework decides its folders.
- List every file with a script, not by eye: git ls-files plus untracked files that are not ignored, or, without git, a walk of the tree that skips the folders listed as left alone above. Record the total count; Phase 4 checks against it.

Phase 2: Inventory (read-only)
For every file in the list, one row in this shape:
| Path | What it does | What reads it | Group | Proposed home |
- What it does: one line, from reading the file (or its name and type for a binary file). If you cannot tell after reading it, write "unknown" rather than a guess.
- What reads it: found with a script, not from memory. Search the whole project for the file's name and for every path that could reach it: relative paths from each referencing file (./, ../), root-absolute paths (/assets/...), bare names in configs, and the name without its extension where imports omit it. Cover HTML (src, href, srcset, poster, data attributes), CSS (url(), @import), JS and TS (import, require, dynamic import(), fetch, new URL, worker and service worker paths, cache lists), JSON and YAML configs, package.json scripts, CI workflows, Markdown links, web manifests (icons), Open Graph and Twitter image tags, and sitemaps. Record each referencing file and line. Also note what reads it from outside the project: a host, a browser, a crawler, or a tool that looks for it by name.
- Group, one of:
  - Stays: with its reason (root-only, tool config, inside a framework or platform folder, a served page, already in the right place, generated, or left alone).
  - Moves: with its destination under the Folder Standards below.
  - Recommend only: a served page that would be better elsewhere, or an existing folder whose name breaks the standard.
  - Unclear: you cannot place it with confidence. Give your suggested home and the question that would settle it.
- Also flag "looks unused" where nothing in the project refers to the file and no host, browser, crawler, or tool reads it by name, or where its name marks an old copy (old, backup, copy, final, v2, a date). The flag is for me; the file is still grouped and organized like any other.

Folder Standards
Apply these tiers in order. A higher tier always wins.

Tier 1: Framework and platform folders. Fixed by the tool. Never moved, never renamed, and their insides follow the framework's own layout, not the general list.
| Framework | Its folders |
| Next.js | app/ or pages/, public/, components/, lib/, middleware at the root or in src/ |
| Vite (React, Vue, Svelte, plain) | src/, public/, index.html at the root |
| Astro | src/pages/, src/components/, src/layouts/, src/content/, public/ |
| SvelteKit | src/routes/, src/lib/, static/ |
| Nuxt | pages/, components/, layouts/, composables/, server/, public/, assets/ |
| Remix / React Router | app/, app/routes/, public/ |
| Expo / React Native | app/, assets/, ios/, android/ |
| Angular | src/app/, src/assets/ or public/, src/environments/ |
| Eleventy, Jekyll, Hugo | their input folders (_includes, _layouts, _data, _posts, content/, layouts/, static/) as the project's config names them |
| Rails | app/, config/, db/, lib/, public/, test/ or spec/ |
| Django | one folder per app, templates/, static/, the project package |
| Laravel | app/, config/, database/, public/, resources/, routes/, storage/ |
| Python package | src/<package>/ or <package>/, tests/ |
| Go | cmd/, internal/, pkg/ |
| Rust | src/, tests/, benches/, examples/ |
| Electron | the main, preload and renderer folders its config names |
| Monorepo | apps/, packages/ |
Platform folders, fixed wherever they appear: .github/ (workflows, issue templates), .vscode/, .idea/, .claude/ (settings, agents, commands, skills), .devcontainer/, .husky/, supabase/, prisma/, migrations/ where the tool names it, functions/ (Cloudflare Pages, Firebase), api/ (Vercel), netlify/.
Where the project's framework is not listed, its own documentation decides (Phase 1).

Tier 2: Folders the project already has. Keep them and keep using them, even where the name differs from the general list: a project with img/ keeps img/, one with styles/ keeps styles/. A file that fits an existing folder goes there rather than into a new standard one. An existing folder named archive/, old/, or similar is the project's own decision: leave it and its contents exactly as they are. Where an existing name breaks the naming rules below, do not rename it; write it up as a recommendation.

Tier 3: The general list. Only where no framework or existing folder decides.
| Folder | Holds |
| docs/ | Documentation: PRD, design notes, guides, decision records. README.md, LICENSE.md, and CLAUDE.md stay at the root |
| scripts/ | Build, maintenance, data, and one-off scripts run by hand or by CI |
| src/ | Application source, for a project with a build step |
| assets/ | Files served or shipped as they are, in one sub-folder per kind: |
|   assets/css/ | Stylesheets |
|   assets/js/ | Scripts the pages load |
|   assets/img/ | Photos, illustrations, screenshots, raster and vector images |
|   assets/icons/ | Icon sets and app icons (the root favicon.ico stays at the root) |
|   assets/fonts/ | Web fonts |
|   assets/audio/ | Sound files |
|   assets/video/ | Video files |
|   assets/downloads/ | Files offered for download: PDF, ZIP, and the like |
| data/ | Data the product or its scripts read: JSON, CSV, YAML datasets |
| tests/ | Tests, unless the language or framework keeps them beside the code |
| examples/ | Samples, templates, demo inputs |
| vendor/ | Third-party code copied into the project by hand (not one a package manager installs) |
| server/ | Back-end code in a project that also has a front end, where no framework names it |
| infra/ | Deployment and infrastructure configuration that its tools allow outside the root (Terraform, Kubernetes manifests, Compose overrides) |
In a project with a build step, the source CSS and JS belong in src/ (src/styles/, src/lib/, src/components/, or the framework's names), and only files served unchanged go in public/ or the framework's static folder, never in a separate assets/ beside it.
Where a section of a site keeps its own assets (for example blog/assets/), and the project already works that way, a file used only by that section stays in that section's folder; a file used across the whole site goes to the root assets/.

Naming rules for any folder this run creates
- Lowercase, kebab-case, plural for collections (scripts, tests, examples, icons, fonts, downloads), and the short standard names above (css, js, img, docs).
- No catch-all names: misc, other, stuff, new, temp, old, files, things.
- A folder only when a file is moving into it. A single file still gets its full home right away: one stylesheet goes to assets/css/, not loose in assets/.
- One level deep, except assets/ and its kinds, until a folder genuinely needs sub-folders.

Root-Only Files
These always stay at the root. List each with its reason in the inventory, and never move one or suggest moving one.
- README.md, LICENSE.md (or any licence file, under any name), CLAUDE.md
- The root .gitignore and .gitattributes (nested ones stay where they are too), .env.example, .editorconfig, .nvmrc, .node-version, .python-version, .tool-versions
- Manifests and lockfiles: package.json, package-lock.json, pnpm-lock.yaml, yarn.lock, bun.lockb, pyproject.toml, requirements.txt, poetry.lock, Pipfile, Gemfile, Gemfile.lock, go.mod, go.sum, Cargo.toml, Cargo.lock, composer.json, composer.lock
- Tool configs where their tool expects them: tsconfig.json, jsconfig.json, vite.config.*, next.config.*, astro.config.*, svelte.config.*, nuxt.config.*, tailwind.config.*, postcss.config.*, eslint configs, prettier configs, babel configs, jest and vitest configs, playwright.config.*, wrangler.toml, vercel.json, netlify.toml, firebase.json, Dockerfile, docker-compose.yml, Makefile, Procfile
- Files a host, browser, or crawler reads from the root: CNAME, _redirects, _headers, .nojekyll, .assetsignore, robots.txt, sitemap.xml (or wherever robots.txt names it), favicon.ico, apple-touch-icon.png, site.webmanifest or manifest.json where the pages link it at the root, humans.txt, ads.txt, security.txt, llms.txt, and the .well-known/ folder
- The site's root entry page (index.html), the 404 page the host serves (404.html), and every other page served from the root, which only a recommendation can move

Phase 3: The plan, area by area, then stop
Present the plan one area at a time: the root first, then each top-level folder in alphabetical order, each of its sub-folders inside it. Skip an area with nothing to move or recommend, and say so in one line. For each area:
1. Moves:
   | File | From | To | Why | References to update |
   The last column gives the count and the referencing files, and says which of them are outside this area.
2. Recommend only: each served page or folder rename, with what it would change.
3. Unclear: each file, the suggested home, and the question.
4. Looks unused: each file, and why it looks unused.
Then stop and wait for my answer on that area. I may approve it all, approve some moves, change a destination, or skip the area. Do only what I approve, and move to the next area after that area passes its checks (Phase 4).

Phase 4: Move, update, and check (one approved area at a time)
- Move each file with git mv where the project is under git, so its history follows; otherwise with a plain move. On a case-insensitive file system (Windows, macOS), a change that differs only in capital letters needs two steps through a temporary name; this prompt never renames, so this should not arise, but check before moving into a folder whose name differs only in case from an existing one.
- In the same step, update every reference the inventory found: relative paths recalculated from each referencing file's own location, root-absolute paths, imports, CSS url() and @import (relative to the stylesheet, not the page), package.json scripts, configs, CI workflows, web manifests, Open Graph image tags, and Markdown links. Keep each reference's style: a relative reference stays relative, an absolute one stays absolute.
- Then search the whole project again, with a script, for the old path of every moved file. The only matches allowed are in patch notes and other records of the past. Fix any other match before going on.
- Run the project's own checks: build, type check, tests, and lint, where each exists. Any that passed before the move must pass after it; record any that already failed before you started, and do not count them against the move.
- Where the project serves a site, serve it locally (never from file://), load every page, and fail on any request that returns 404 or fails, and on any console error. Compare the list of files each page requests with the list before the move: the same files, at their new paths.
- If any check fails, fix it before the next area. If you cannot, move that area's files back, restore their references, and report it.

Phase 5: Final check, by script
Fix anything that fails and rerun until every line passes:
- Every moved file exists at its new path and nothing remains at its old one.
- The file count matches Phase 1: nothing was lost or duplicated.
- No reference to an old path remains, outside records of the past.
- Every root-only file is still at the root, and every Tier 1 and Tier 2 folder still exists under its original name.
- No folder this run created is empty, and each holds at least one file that belongs to its category.
- Under git, git status shows the moves as renames (R), not as a deletion and a new file. If it shows a deletion and a new file, check the file was not changed beyond its references.
- The project's build, type check, tests, lint, and page loads pass as in Phase 4.

Phase 6: Record it
- Folder layout: write the final layout into the project's docs, under a Folder Structure section in docs/PRD.md where it exists, otherwise in README.md. Use a tree with one line per folder saying what belongs there, then these rules in a short list: which tiers apply, that a folder is created only when a file fits it, the naming rules, and that root-only files and served pages stay where they are. Where the project already has such a section, update it and keep its own wording where it is still true.
- Roadmap items: for each recommend-only change I did not drop, add an item under a Roadmap section in docs/PRD.md (create the section if missing; README.md if there is no PRD), marked "Proposed, not started (Organize Files run, <date>)", with:
  - What and why, in one or two lines.
  - Everything it touches, with counts: files, references, and for a served page every internal link to it and its current address.
  - The risk: for a page, broken links, bookmarks, and search results unless redirects are added, with the redirect each host needs; for a folder rename, every reference, other people's clones and open branches, and any address the folder is part of.
  - The steps, and how to check it worked.
  - For a page move, a pointer to the URL Structure prompt, which moves pages with redirects: https://azqato.com/codes/prompts/url-structure/
- Patch notes: add an entry to docs/PATCHNOTES.md (or the project's changelog, where it has one instead) dated from the system clock, listing the folders created, the files moved by area, and the recommendations added to the roadmap. Use the project's next version number where it numbers its releases.
- CLAUDE.md: do not edit it. If it describes the old layout, list that under Questions.

Report, in this order
1. The project type: frameworks and versions, whether it serves a site, its checks, git or not.
2. The inventory totals: files, and how many in each group (stays, moved, recommend only, unclear, looks unused, left alone).
3. The moves, by area, with the folders created.
4. The checks: each one, pass or fail, and anything that could not be checked and why.
5. The roadmap items added.
6. Files that look unused, for me to decide about.
7. Questions, numbered so I can answer by number: each unclear file with the home you would suggest, each difference between these rules and the project's own, and anything else you decided without me, with what you did meanwhile.
```
