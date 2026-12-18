# Split the Sections into Their Own Repos: Brainstorm and Plan (roadmap item 32)

Written 2026-12-18 at the owner's request: "split out each subsite (ex: prompts, music, tools, invests, etc) into separate repos (like i had previously set up) so they can be easily separated. this site will become a display-focused thing that displays the html pages from different repos and links them all together so that it mirrors what is there currently. don't code anything, just brainstorm and document roadmap plan for me."

**Status: a plan only. Nothing is built, no repo is created, and nothing is scheduled.** The questions at the end decide the shape; the phases start only when the owner says so.

---

## The Goal

- Each section (Invests, Codes, Music and any later one) lives in its **own repository** that can be worked on, tested, deployed, handed to someone or taken down on its own.
- This repository becomes the **hub**: the home page, the shared look (top bars, footer, colors, theme, search) and the domain. It shows the sections' pages and links them together.
- **Visitors see no change.** Every address on azqato.com and azqato.github.io keeps working and returns the same page it does today. That is the test the whole plan is measured against.

## How It Was Set Up Before

- Tools (`Azqato/tools`) and Prompts (`Azqato/prompts`) were separate repos, each served as a GitHub Pages project site at `azqato.github.io/tools/` and `azqato.github.io/prompts/`, each with its own design, docs and patch notes. Item 22 brought them into this repo under `/codes/`, and the old repos are now archived (D26).
- Invests came the same way from `Azqato/stocks`, `Azqato/vix` and others (snapshots in `scripts/invests/_sources/`). `Azqato/stocks` still exists as the **data feed only** (the screener's daily JSON at `azqato.github.io/stocks/data/`), and stays that way under this plan.
- What the old setup lacked, and why the sections were brought in: each repo had its own look and nav, links between them broke easily, and azqato.com could not show them under one domain. The plan below keeps the separation the old setup had while keeping the one look and one domain item 22 gave.

## What Is in This Repo Today

| Section | Folder(s) | Tracked files | Size | Its own scripts |
|---|---|---|---|---|
| Invests | `invests/` (and the `leveraged-strategies/` redirect) | 57 + 1 | 2.7 MB | `scripts/invests/` (site generator, checks, inventory, the Weekly Report pipeline and its data) |
| Codes (Tools and Prompts) | `codes/` | 86 | 1.7 MB | `scripts/codes/shell.py`, `scripts/prompts/`, `scripts/tools-site/` |
| Music | `music/`, `audio/` | 2 + 1 | 12.5 MB | none (`music/viz.js`) |
| Hub pages | `about/`, `accounts/`, `discord/`, `links/`, `projects/`, `support/`, `youtube/`, `privacy-policy/`, `brand/`, the home page | about 10 | small | `build-brand-page.py`, `prerender-projects.py` |
| Shared | `colors.css`, `styles.css`, `theme.js`, `search.js`, `search-index.js`, `img/`, `favicon.ico`, `_redirects`, `robots.txt`, `sitemap.xml` | | 6.4 MB (`img/`) | `build-nav.py` (top bars and footer in every page), `sitemap-lastmod.py` |

Both hosts build the root of `main` with no build step: Cloudflare serves azqato.com, and GitHub Pages serves azqato.github.io (see Deploy in the PRD).

## Proposed Repos

| Repo | Holds | Served at |
|---|---|---|
| `Azqato/azqato.github.io` (the hub, this repo) | Home and the hub pages, the shared shell (`colors.css`, `styles.css`, `theme.js`, `search.js`, `img/`, top bars and footer), `_redirects`, `_headers`, `robots.txt`, the sitemap index, `build-nav.py` and the cross-site checks, the hub's docs | `/` |
| `Azqato/invests` (new) | `invests/`, `scripts/invests/` with the Weekly Report pipeline, Part 2 of the PRD, Invests' patch notes | `/invests/` |
| Codes: one repo, or Tools and Prompts as two (Question 1) | `codes/`, `scripts/codes/`, `scripts/prompts/`, `scripts/tools-site/` | `/codes/` |
| Music (name: Question 2) | `music/`, `audio/` | `/music/` |
| `Azqato/stocks` (unchanged) | The screener's data feed | `azqato.github.io/stocks/data/` |

The small hub pages (About, Links, Support and the rest) stay in the hub: they are one file each and are the "display" layer the owner described.

## How the Hub Shows the Sections: Four Options

### A. Git submodules (recommended)

Each section repo is added to the hub as a submodule at its current folder (`invests/`, `codes/`, `music/`). The hub pins one commit of each. Both hosts check out submodules when they build, so the published site has exactly the same files at exactly the same addresses as today.

- **For:** no build step and no new dependency (tenets 2 and 3 hold); both hosts keep working; every address stays the same with no routing; the hub decides exactly which version of each section is live, and rolling one back is moving one pointer.
- **Against:** publishing a section is two steps: push the section repo, then move the hub's pointer. A small GitHub Action in each section repo can move the pointer automatically (Question 4), or Claude Code does it as the last release step. Section repos must be public for GitHub Pages to fetch them (all of these already are). Submodules confuse people who clone the hub without `--recurse-submodules`; the README says so.
- **Must be proven first:** that Cloudflare's build checks out the submodules (a pilot on a branch, Phase 2), and that GitHub Pages serves them.

### B. Build-time assembly

The hub's Cloudflare build fetches each section repo's latest release (or `main`) and copies it in before deploying.

- **For:** sections publish without touching the hub's history; the hub can add the shell at build time.
- **Against:** the hub gains a build step and a script that every deploy depends on; GitHub Pages would need its own Action to do the same, or azqato.github.io stops mirroring; a section release still needs a hub rebuild (a deploy hook).

### C. Edge routing

A Cloudflare Worker on azqato.com sends `/invests/*` to the Invests repo's own Cloudflare deployment, `/codes/*` to Codes', and everything else to the hub.

- **For:** each section deploys on its own, with no hub step at all.
- **Against:** the shared shell must be copied into every repo and kept in step; more Cloudflare setup living outside any repo (which the PRD already warns about); azqato.github.io cannot do this, so it would stop mirroring azqato.com; every section page takes an extra hop.

### D. GitHub Pages project sites, as before

Each section repo turns on its own GitHub Pages site, which GitHub serves at `azqato.github.io/<repo>/`.

- **For:** the closest to the old setup, with no submodules.
- **Against:** azqato.com is Cloudflare and gains nothing from it; a project site named `invests` would shadow the hub's `/invests/` folder on azqato.github.io. This is the setup item 22 moved away from.

**Recommendation: A**, with the section repos' own GitHub Pages turned off so they never shadow the hub's folders.

## Things Every Option Has to Solve

- **The shared shell.** Today `build-nav.py` writes the top bars and footer into every page in the repo. After the split, each section repo keeps its pages complete (so they still work as plain files), and the hub owns the canonical shell. The hub publishes it with a version (for example `shell/VERSION` plus the bar and footer HTML), each section repo carries a check that fails when its copy is behind, and the hub's own check runs over the submodules too. Shared files (`colors.css`, `theme.js`, `search.js`, `img/`) stay in the hub only, and sections link to them by root-absolute address (`/colors.css`), which works on both hosts.
- **Links between sections.** Every link that crosses a section must be root-absolute (`/codes/prompts/`), never `../`, so a section works the same inside the hub and checked out alone. Phase 1 makes this true before anything moves.
- **Search.** Each section writes its own entries file; the hub's search merges them. Invests already has its own (`invests/assets/js/search-index.js`).
- **Sitemaps.** Each section keeps its own sitemap (Invests already does); the hub's `sitemap.xml` becomes a sitemap index pointing at them, and `robots.txt` lists it. `sitemap-lastmod.py` runs per repo.
- **Redirects and headers.** Cloudflare reads `_redirects` and `_headers` only at the root, so they stay in the hub. A section that needs a redirect asks the hub (a short section in each section's PRD says so).
- **Docs.** Each repo gets its own README, PRD, DESIGN and PATCHNOTES (the Project Defaults prompt sets them up). PRD Part 2 moves to the Invests repo; the hub's PRD keeps the hub, the shell, the deploy and a map of the sections. Patch notes: the hub's history stays where it is, and each new repo starts at its own v1.0.0 noting where it came from.
- **History.** Each new repo can carry its folder's full history (`git filter-repo --subdirectory-filter` on a fresh copy), or start fresh with the patch notes standing in (Question 3). The hub's own history is never rewritten: removing a folder from the hub is an ordinary commit, and the folder stays in its history.
- **Claude Code sessions and memory.** Each repo becomes its own Claude Code project folder, and the global wrong-directory rule then applies between them. Memories tied to a section (the Weekly Report's rules: demo first, update everything, executive summary style, colors, signed changes and the rest) are copied into the new repo's memory folder as a handoff, and the hub keeps only hub rules.
- **The Weekly Report.** Its pipeline, data and generated pages all move to the Invests repo, so a weekly update runs and publishes there. Its release check list gains the step that moves the hub's pointer (or the Action does it).
- **Line endings.** Each repo gets its own `.gitattributes`. Several of today's files are CRLF (`docs/PRD.md`, `fetch.py`, `template.html`); pinning them is a chance to settle this.

## Phases

0. **Decide.** The owner answers the questions below. Nothing moves before that.
1. **Prepare in place (no split yet).** Ordinary releases that leave the site unchanged:
   - make every cross-section link root-absolute;
   - make each section's scripts and checks run from inside its own folder, with no reach into another section;
   - give each section its own search entries and sitemap;
   - turn the shell into a versioned set of files with a check;
   - write a parity script that lists every address (from the sitemaps and `_redirects`) on both hosts and records each one's status and a hash of its page.
2. **Pilot with the smallest section (Music).** Create the repo, add it as a submodule on a branch, check that Cloudflare's preview and GitHub Pages both serve it, and run the parity script. If submodules fail on either host, stop and choose between options B and D with the owner.
3. **Codes**, the same way.
4. **Invests** last, as the largest and the one with a weekly pipeline: between two Friday reports, with a full weekly update run end to end from the new repo before the cut-over.
5. **Clean up.** The hub's docs describe the new layout; each section's docs are complete; memories are handed off; the old archived Tools and Prompts repos get a note (or are reused, per Question 2).

Each cut-over is one hub commit that removes the folder and adds the submodule at the same path, so the site never has a moment without the section.

## How We Know It Worked

- The parity script shows every address returning the same status and the same page on both hosts before and after each cut-over. The only accepted differences are listed in advance, such as a changed shell version comment.
- All current checks pass in their new homes: `scripts/invests/check.py`, `check_export.py`, `scripts/prompts/build.py --check`, `build-nav.py --check`, and the hub's check over the submodules.
- Search finds pages from every section; each sitemap and the index validate.
- A Discord link card for one page per section still looks right.
- A full Weekly Report runs, demos and publishes from the Invests repo.

## Risks

- **Submodule support on a host.** This is the one unknown that decides the approach, which is why the pilot comes first.
- **Two-step publishing.** A section pushed without moving the hub's pointer is not live. The Action or a release check list step handles it, and the parity check catches a forgotten one.
- **Shell drift.** This is the problem the old separate repos had. The versioned shell and the check on both sides are what prevent it.
- **Rollback.** Moving the hub's pointer back restores any section's previous version. Reverting a cut-over commit restores the folder from the hub's history.

## Questions for the Owner

1. **Which sections become repos?** Proposed: Invests, Codes and Music, with the small hub pages staying in the hub. Should Codes be one repo, or Tools and Prompts as two, as before?
2. **Repo names.** Reuse the archived `Azqato/tools` and `Azqato/prompts` repos (un-archived), or create new ones? Music cannot be `Azqato/music`: that name belongs to the Suno prompting guide. Suggested: `azqato-music`. Invests: `Azqato/invests`?
3. **History.** Carry each folder's full history into its new repo, or start fresh with the patch notes standing in? Recommended: carry it, since it costs nothing and loses nothing.
4. **Publishing.** Should a push to a section repo update the hub automatically (a GitHub Action), or should the hub's pointer move only when Claude Code releases it (more control, one more step)?
5. **Approach.** Submodules (A, recommended) or one of B to D?
6. **azqato.github.io.** Keep it as a full mirror of azqato.com, as today? Option C would end that.
7. **When.** Not scheduled. Phase 1 can be done on its own at any time and leaves the site unchanged.
