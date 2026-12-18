# Yapper graph handoff

The current codebase graph is in this directory. In a new context window, read `GRAPH_REPORT.md` first, then query `graph.json` with the Graphify skill. The graph was built from the local project on 2026-12-18 (39 files: 30 code and 9 documents; 399 nodes, 723 edges, 18 communities).

From the repository root:

```powershell
graphify query "How does dictation move from hotkey to paste?" --budget 1500
graphify outline yapper/controller.py
graphify def Controller
```

`graph.html` is the interactive view; open it in a browser. `manifest.json` and the cache support later incremental Graphify updates.

Limitations: the integrity diagnostic found 102 dangling endpoint edges, 1 self-loop, and 108 endpoint pairs collapsed by the default undirected graph. Semantic agent token usage was not reported, so the 0-token field in the generated report means unmetered. Confirm critical claims against source code.