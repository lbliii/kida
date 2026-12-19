# Kida Verify

Install the plugin in Claude Code or Codex for a Kida authoring skill and an
opt-in Stop hook. This is a repository plugin, not part of the Python wheel.

## Install

You need `python3` for the hook and Kida 0.16 or newer on the client's PATH
(`kida-templates` on Python 3.14+). Set up that environment yourself; the
hook never installs packages or syncs a project.

- Claude Code: `/plugin marketplace add lbliii/kida`, then
  `/plugin install kida-verify@kida`.
- Codex: `codex plugin marketplace add lbliii/kida`, then
  `codex plugin add kida-verify@kida`.

To try an unmerged version, substitute the local checkout path for
`lbliii/kida`. Restart the client and review the hook in its trust controls
before enabling it.

## Opt in per project

Add a regular `.kida-verify.json` file at the workspace root:

```json
{"target": "templates"}
```

The configured directory must stay inside that workspace and contain
`.html` or `.kida` templates. Use a dedicated template directory, not the
repository root. The hook uses the nearest config in the current Git
worktree (or only the current directory outside Git). No config means no
automatic check.

The hook runs `kida check TARGET --validate-calls`. Add `"strict": true`
if your project requires explicit close tags: Kida normally accepts
`{% end %}`, but `--strict` asks for named closers. This catches syntax,
static loader problems, and invalid calls to known components; it does
not render pages or establish runtime data/loader compatibility.
For a namespaced multi-root or custom-loader project, use the skill's
explicit checks rather than forcing its templates into a single-root gate.

A failed check requests at most one correction pass; if the second check
still fails, the hook reports the residual failure and lets the turn stop.
The CLI call times out after 20 seconds. Use CI, not a Stop hook, as a
mandatory merge gate:

```sh
python3 -I /path/to/kida/plugins/kida-verify/hooks/verify.py --root "$PWD"
```

The manual command returns nonzero on every failure, including missing
configuration. Remove the config to opt out or disable the plugin in the
client. Browser checks, concurrent rendering, and performance measurements
remain explicit project tests. No app code, project-specified shell commands,
or render-time hooks are run automatically.
