# Changelog

All notable changes to this project are documented here. Format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.3.0]

### Added
- `gen_branding.py`: `--style` flag (`tower` default, `centered`) selecting a layout
  template — `tower` keeps the original left-tower/left-text layout byte-identical;
  `centered` places the tower above center-anchored text. Both styles share the same
  text-fit budget, so SKILL.md's tagline/subline character limits stay valid for either.
- `SKILL.md`: step 2 asks about style only when the user wants something different or
  the default looks cramped; step 3's `branding.json` key list now includes `style`.
- Tests: golden snapshots for the `centered` style (basic, long-name, CJK/emoji cases)
  and a contract test pinning `selfcheck.sh`'s `STYLES` array to `gen_branding.STYLES`.
- `selfcheck.sh`: runs every style, not just every palette.

### Changed
- `gen_branding.py`: social-card text geometry hoisted into named constants, with a
  `social_text_limits()` helper; a test now checks SKILL.md's tagline/subline limits
  against it.
- `SKILL.md`: tagline limit is ~43 chars at full size (was ~40); subline is ~42 (was
  ~50), shrinking to ~70 before the ellipsis starts.

## [0.2.2]

### Changed (`SKILL.md`)
- Step 2 asks what the card should emphasize beyond what the repo states, with a rule to
  claim only what is true now (opt-in or in-progress features are "built around", not
  "ships by default").
- Subline guidance raised to ~50 chars (the card fits that; the old ~36 contradicted the
  skill's own `bootc switch` template).
- Step 4 says to report "already up to date" when the README diff is empty.

## [0.2.1]

### Fixed
- `gen_branding.py`: social-card text is no longer truncated by a float-boundary bug in
  the text-fitting logic.

### Changed (`SKILL.md` clarifications)
- Detection: `generic` is fallback only; default branch falls back to the local branch
  and `init.defaultBranch`; no-remote repos derive names from the directory/manifests and
  treat visibility as unknown; `bootc switch` subline form.
- Topics: existing topics are kept (additions only); `gh repo edit` is skipped when
  nothing changed; existing glowup assets dirs are reused; existing chips are listed.
- Art: `branding.json` keys listed; tighter tagline/subline limits for the social card,
  ellipsis treated as a failure; cleanup uses `rm -r --` on the two temp paths.
- README: blank line after `<div align="center">`, one badge per line, duplicate H1 and
  old banner handling, badge check retries once; step 8 gives an image-path check command.

## [0.2.0]

### Changed (generator and rasterizer, implemented separately from the skill spec)
- `gen_branding.py`: validation of short hex colors and ramps, quote escaping, text
  fitting to avoid overflow.
- `rasterize.sh`: banner previews written to a separate preview dir, size warning when
  the PNG exceeds 1 MB, exit code 2 when no rasterizer is available.

### Changed (`SKILL.md`)
- Added `Skill` to `allowed-tools`; flags are now `[--no-about] [--docs] [--dry-run]`
  (docs step is opt-in; `--dry-run` changes nothing in the repo).
- Default-branch and repo-visibility detection; private repos skip `github/*` badges.
- Ecosystem to palette mapping moved to `references/ecosystems.json`; polyglot repos
  prompt for a choice; go and container no longer share python's palette.
- `branding.json` is written to a temp dir; configurable asset dir with site-docs check.
- README handling for non-markdown, missing, and pre-existing hero cases, plus a diff.
- About step merges topics (approved removals only), keeps existing homepage, and
  prints the `gh` command on permission errors.
- Final step states that nothing is committed and shows `git status --short`.

### Added
- `references/badges.md`: Packagist, RubyGems, Maven Central, NuGet; tech chips for
  Ruby, PHP, Java, Kotlin, Swift, C++, Deno, Bun, Vue, Tailwind CSS, SQLite, Terraform,
  Nix, GitHub Actions; label-encoding and private-repo notes.
- Tests: `test_ecosystems.py`, `test_skill_frontmatter.py`.

## [0.1.0]
- Initial release: repo-glowup skill with SVG banner/social-card generator, rasterizer,
  badge reference, and README hero wiring.
