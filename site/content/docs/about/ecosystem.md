---
title: Kida in the Bengal stack
description: How Kida connects to the other Python libraries and when to use each one.
weight: 50
tags: [about, ecosystem]
---

Use Kida on its own to render HTML or text with zero runtime dependencies. In a Chirp application, a route can ask Kida for one block of a template when only part of a page needs to change.

## Choose a starting point

- [Publish documentation with Furatena](https://github.com/lbliii/furatena) to turn a guide into HTML, Markdown and a searchable catalog.
- [Build a web app with Chirp](https://lbliii.github.io/chirp/) to serve a page and update individual parts of it from Python.

## Work on a single layer

| Task | Project |
| --- | --- |
| Render components with named slots | [Kida](https://lbliii.github.io/kida/) |
| Serve an ASGI app | [Pounce](https://lbliii.github.io/pounce/) |
| Parse Markdown into a typed tree | [Patitas](https://lbliii.github.io/patitas/) |
| Highlight code | [Rosettes](https://lbliii.github.io/rosettes/) |
| Drive QUIC and HTTP/3 | [Zoomies](https://lbliii.github.io/zoomies/) |
| Expose a command to a terminal and an MCP client | [Milo](https://lbliii.github.io/milo-cli/) |
| Validate and render a page from a single file | [Plume](https://github.com/lbliii/plume) |

## How Each Project Uses Kida

| Project | Kida usage |
|---------|------------|
| **Chirp** | Full render, `render_block`, `render_with_blocks`, streaming, `template_metadata` |
| **Milo** | Terminal rendering and interactive application surfaces |
| **Bengal (legacy)** | Full render, bytecode cache, fragment cache, analysis for incremental builds |
| **Standalone** | `render`, `render_stream`, custom loaders |
