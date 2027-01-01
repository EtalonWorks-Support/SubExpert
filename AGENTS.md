# SubExpert

An open-source (Apache 2.0) command line tool that calibrates and stacks raw astronomical frames into linear masters.
User documentation is in `README.md` and `docs/`; the agent skill, for agents that use the tool, is
`plugin/skills/subexpert/SKILL.md`.

## Rules for agents working on this repository

- Commit and push only when the maintainer asks.
- No release, tag or package upload until the maintainer says so. The README and the skill say the tool is work in
  progress.
- This repository is the plugin marketplace `etalonworks` (`.claude-plugin/marketplace.json`), and `plugin/` is its
  plugin `subexpert`. The plugin has no `version`, so every push to `main` reaches users who update. Do not rename
  either: it breaks existing installs. Check a change with `claude plugin validate .`.
- Never commit image data, test data, or paths, host names or addresses of anyone's machine.
- Dependencies are permissively licensed only (MIT, BSD, Apache 2.0, PSF): no GPL, LGPL or MPL. The released tool
  depends on no Gaia data.
- Keep `README.md`, `docs/` and the skill in step with the behavior they describe.
- Commits carry the project's identity and UTC dates, with no co-author trailers or session links.
- Name no commercial products (the XISF acknowledgement and specification link, and the Claude Code plugin
  instructions, stay).
