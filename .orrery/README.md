# Orrery project registration

This directory registers kida with [Orrery](https://orrery.lol) under the `kida/` prefix, following [project applications](https://github.com/lbliii/orrery/blob/main/docs/project-applications.md).

Before a release review, the publisher must serve these consent files at the endpoint origin with HTTP 200 and no redirect:

- `https://orrery.lol/.well-known/orrery-project/kida/check.json` containing `{"repo_id": 1127950610, "name": "kida/check", "endpoint": "https://orrery.lol/stars/kida-check/mcp"}`
- `https://orrery.lol/.well-known/orrery-project/kida/render.json` containing `{"repo_id": 1127950610, "name": "kida/render", "endpoint": "https://orrery.lol/stars/kida-render/mcp"}`

During the application, write the one-time challenge to `.orrery/namespace-proof.txt` with no trailing newline. Remove that file after verification.
