# Echo UI/UX

The futuristic interface for Echo. Everything design-related lives here.

```
ui-ux/
├── prototype/              the clickable UI (open index.html in a browser, no install)
│   ├── index.html          markup for all four views
│   ├── css/echo.css        tokens + styles, grouped by screen
│   └── js/
│       ├── app.js          state, rendering, routing, mock API
│       └── mock-data.js    GENERATED from contract/examples (do not edit)
├── dist/echo-ui.html       GENERATED single-file version, for sharing and the hosted link
├── tools/build.py          regenerates the two GENERATED files
├── tools/serve.py          local server with auto-reload (http://127.0.0.1:5500)
└── references/             inputs the design came from
    ├── chaingpt-site-reference.mp4    motion and HUD reference (do not copy its robot or branding)
    └── stitch-v1/                     first Google Stitch attempt (design system + 4 screens), kept for comparison
```

**Hosted copy:** https://claude.ai/artifact/JySPTenoirSKeqTRCeFy7p (private until shared from its Share menu).

## Working on it

- Run `python ui-ux/tools/serve.py` and open http://127.0.0.1:5500. The page reloads itself, keeping the current view, whenever you save a file in `prototype/` or `contract/examples/`. Changed mocks are regenerated into `mock-data.js` first.
- To keep it beside the code in VS Code: Ctrl+Shift+P → **Simple Browser: Show** → `http://127.0.0.1:5500`, then drag the tab to the right half.
- Without the server, `prototype/index.html` also opens directly in a browser (refresh by hand).
- Before sharing, run `python ui-ux/tools/build.py` to rebuild `dist/echo-ui.html`.
- Routes use the URL hash: `#library`, `#ask`, `#echo`, `#doc-D04`.
- In mock mode, any writer passcode works. **Fill with demo ticket** runs the upload → "Echo found something" moment.

## Design rules

- **One colour story.** Everything is ink on near-black. The spectral rim (cyan → violet → magenta → peach) is reserved for the Echo core, discovery moments and the active nav pill.
- **Pills for things you press, square frames for things you read.** Buttons, nav, chips and filters are pills. Cards, panels and evidence are square-cornered frames, some with corner brackets.
- **Semantic colour means something.** Green = still holds / confirmed, amber = changed / pending review, red = conflict / error, grey = unknown / superseded. Always paired with an icon and a text label.
- **Evidence looks different from AI text.** Quotes from sources are monospace in a dark box. Generated text is tagged "Generated", and the suggested check is tagged "Advice, not fact".
- **No invented numbers.** Every figure on screen comes from the API (counts, timings, latency, run ids). No percentages or confidence scores.
- **The Echo core shows real states only:** idle, working (one indeterminate request, no fake progress), found, quiet (nothing found), error.
- **Fonts:** Geist (text and display, light weight for big headings) and Geist Mono (labels, ids, quotes).

## Going live

The prototype calls a small in-page mock API in `js/app.js` (`ask`, `submitUpload`, `submitDraft`, review and alert actions). To connect the real backend, replace those mock calls with `fetch` calls to the backend's `/api/...` endpoints. The response shapes are already the same.
