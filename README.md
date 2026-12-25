# BidDelta

Compare one synthetic tender against one addendum. The first screen shows the revised bid checklist; each row opens the exact instructions behind it. No live documents, accounts, model calls, analytics, remote fonts or external services are used at runtime.

![Standard comparison](docs/standard.png)

## Run the included build

Extract the ZIP and work in the directory containing this README. The React UI, PDF.js worker, fonts and all three synthetic PDFs are already built. You need Python and a modern browser, not Node.js, to use this build. The commands here use a POSIX shell.

```sh
cd biddelta
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m biddelta
```

Open [http://127.0.0.1:8765](http://127.0.0.1:8765). Stop with Ctrl+C. On Windows use `py -m venv .venv` and `.venv\Scripts\Activate.ps1` in PowerShell before the two `python -m` commands. Windows was not tested. Do not open dist/index.html directly: the browser needs the local API.

The first package install needs access to the package registry or a populated local wheel cache. Python, Python wheels, Node, node_modules and Chromium are not bundled. To prepare an offline install, on a connected machine with matching OS, Python and CPU run `python -m pip download -r requirements.txt -d wheels`. Transfer that directory and use `python -m pip install --no-index --find-links wheels -r requirements.txt`. The running demo does not need a connection. The offline wheel-transfer procedure was not tested.

## A two-minute walkthrough

1. Start with **Standard demo**. The app automatically reads [tender.pdf](fixtures/tender.pdf) and [addendum.pdf](fixtures/addendum.pdf). Open a file by clicking its name. To try the same pair manually, use each upload icon or drop a PDF on its respective slot. One replacement triggers a fresh comparison with the other current file.
2. Select **Submission deadline**. Read the two passages together, then open **Page 2** on the addendum to see the [highlight in the actual PDF](docs/evidence.png). The separate questions note leads to page 1. The May 12 instruction concerns questions, not bid receipt.
3. Choose **Changes** to see the replacement, withdrawal and addition. Choose **Active** to leave out withdrawn or unresolved rows. **Export CSV** is independent of the current filter: it always exports active requirements plus flagged exceptions.
4. Select **Conflict demo** to substitute [conflict.pdf](fixtures/conflict.pdf), the same addendum with the explicit replacement wording removed. [Both dates are visible](docs/conflict.png); neither wins. Export before deciding to see a blank active value and an unresolved flag.
5. Choose a date, enter a reason and apply the decision. Export again to see the reviewer choice, reason and both original passages. Undo restores the conflict. Decisions are held in this tab only; reload or change the input pair to clear them. See also the [mobile view](docs/mobile.png).

## Expected result and evidence

The tender and addendum have two selectable-text pages each. All page numbers are one-based in the API, PDF viewer and CSV. The fictional procurement is ITT-2026-042, Library lighting retrofit. The three checklist fields are submission deadline, required forms and submission channel; each form has its own row.

| Clause | Original | Addendum | Decision | Active value |
|---|---|---|---|---|
| 1.1 | May 10, 2026, p. 1 | A.2 explicitly replaces 1.1, p. 2 | Replaced | May 17, 2026 |
| 2.1 | Form A, p. 2 | No change | Unchanged | Form A |
| 2.2 | Form B, p. 2 | Form B withdrawn, p. 1 | Withdrawn | None |
| 2.3 | None | Form C added, p. 1 | Added | Form C |
| 1.2 | Northbridge Bid Portal, p. 1 | No change | Unchanged | Northbridge Bid Portal |

Addendum A.1, page 1, closes questions on May 12, 2026. It is visible as excluded evidence, never a fourth checklist field. There are **5 review rows, 3 changes, 4 active requirements, 0 unresolved items and 8 evidence links**, counting the clarification. The standard CSV has 4 data rows. The conflict export also has 4 data rows: 3 active and 1 flagged deadline with both candidate values and no active date. Form B and the clarification never enter either CSV.

## Architecture and trust boundary

```text
React file pair / demo presets
  -> FastAPI multipart request on 127.0.0.1
  -> PyMuPDF page lines + normalized rectangles
  -> Extractor protocol -> strict Pydantic clause candidates
  -> page/quote/meaning/coverage checks
  -> identifier + obligation + action rules -> optional reviewer choice
  -> JSON evidence for React/PDF.js or recomputed CSV
```

- **Inputs:** `biddelta/fixtures.py` generates the documents locally. Each marked instruction occupies one text line, starting with a bracketed ID. The page header identifies the role and tender. The parser reads uploaded PDF bytes, not the file name or a stored answer. Tests mutate dates, IDs, form names and the portal to check this.
- **Grounding:** `biddelta/extract.py` requires the full quote to occur exactly once on its claimed page and document. It re-parses that line and compares the candidate value, action, ID, reference and obligation. It checks coverage of all marked lines and rejects duplicate IDs. Only verified lines receive page coordinates. Re-parsing protects against inconsistent candidates, not against a bug in the shared grammar.
- **Reconciliation:** `biddelta/review.py` separates clarifications before alignment. It uses an explicit target clause or the clause's own ID. Replacement needs the same obligation and the literal replacement instruction; no maximum-date heuristic. A different value without replacement language remains unresolved. A missing link for a singleton shows competing evidence without granting precedence. A form withdrawal requires the same form and target. Unaffected rows carry through.
- **Review and export:** `biddelta/models.py` defines evidence, decisions and output contracts. A human can select only a candidate for a reviewable conflict and must provide a reason. A decision is marked reviewed, not inferred as a replacement. Both values and quotes remain in the CSV. Nonmatching obligations and suspect withdrawals cannot be manually turned into automatic replacements.
- **Transport:** `biddelta/api.py` serves the UI and fixture files. POST multipart fields `original`, `addendum`, and optional `decisions` (JSON array) to `/api/review` or `/api/checklist.csv`. Each request recomputes the report; the client cannot post arbitrary final checklist rows. No database or application-managed upload storage. Multipart handling may temporarily spool files. The included launcher binds only to 127.0.0.1; keep it local.
- **Presentation:** `src/main.jsx` presents the checklist, passages, filters, conflict resolution and CSV export. `src/Viewer.jsx` lazy-loads PDF.js using the same local file and paints the verified normalized box over the cited page. `vite.config.js` bundles worker assets and copies standard fonts and license notices into dist.

### Extractor substitution

There is **no LLM**. The deterministic `LocalExtractor` implements `Extractor.extract(source) -> Sequence[Clause]`. In a future adapter, return strict `Clause` objects (for example using `Clause.model_validate` on each candidate) and pass the adapter to `review(original_bytes, addendum_bytes, extractor=adapter)`. Keep grounding, completeness checks, reconciliation and export downstream. Do not let the adapter assign page boxes, select winners or create reviewer decisions. The included fake-extractor test injects a fabricated quote through this boundary and requires rejection. Expanding the language beyond the fixture would require separately extending the deterministic validator and testing new document families, not just changing the extractor.

## Rebuild and verify

For development, activate the Python environment above. The sandbox used CPython 3.14.8, Node 20.20.2, npm 10.8.2, Vite 6.4.3 and Playwright 1.60.0. Use the Python pins in requirements.txt and npm lockfile. The development setup needs a package cache or registry access; the browser check also needs Chromium.

```sh
npm ci --no-audit --no-fund
npm run build
python -m pytest -q
npx playwright install chromium
npm run test:ui
```

The build regenerates the PDFs with `python -m biddelta.fixtures` and compiles React with `vite build`. The UI test launches its own loopback server on an ephemeral port and shuts it down. To use an existing browser executable instead of installing Chromium, set `CHROMIUM_PATH` to that executable. Set `SCREENSHOTS=docs` to regenerate the four walkthrough images.

### Recorded sandbox verification

The final verification used an activated virtual environment one directory above the project. It was prepared with `uv venv .venv` from the parent and `uv pip install -r requirements.txt` from the project. After `npm ci --no-audit --no-fund`, the exact two-pass command from the project directory was:

```sh
set -e
. ../.venv/bin/activate
export CHROMIUM_PATH="$HOME/.cache/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-linux64/chrome-headless-shell"
export SCREENSHOTS=docs
for pass in 1 2; do
  echo "Pass $pass"
  npm run build
  python -m pytest -q
  npm run test:ui
  find dist fixtures -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum
done
```

| Final pass | Production build | Python tests | Browser workflow |
|---|---|---|---|
| 1 | 1,577 modules, 3.23 s | 36 passed in 0.96 s, 0 failed | 5/5 groups passed |
| 2 | 1,577 modules, 3.70 s | 36 passed in 0.96 s, 0 failed | 5/5 groups passed |

Both runs returned the same aggregate SHA-256 of the sorted dist and fixture file checksums: `a92f6b16c1056a11656724cd05a33a23d0e10ecc10dec8973730c3e998c8b34a`. This is not a ZIP checksum. The final tests ran against the included source; these are fixture results, not a general extraction accuracy claim.

- **Proof and rule tests:** `tests/test_review.py` asserts the entire ordered checklist, every original and addendum quote and page, all eight clipped text boxes, and the exact export. It removes replacement wording, tests a later clarification with replacement language, tests an earlier valid replacement and rejects absent or misattributed evidence. It also exercises unknown targets, unchanged data, reviewer choices and unsupported inputs.
- **API tests:** `tests/test_api.py` covers real multipart comparisons, export and reviewer validation, host/origin restrictions, malformed files, role reversal, size limits and missing selectable text.
- **Browser tests:** `tests/browser.mjs` ran Chromium 159.0.8154.6. Its five groups check desktop filters/help/CSV; all 8 PDF evidence links and page controls; conflict/decision/undo and actual downloads; picker/drop/reset; and tablet/mobile layouts with no observed page errors, console errors or off-origin HTTP requests. Viewports: 1440 × 960, 960 × 850 and 375 × 812. This is one browser engine, not cross-browser certification.

## Limits

One synthetic tender, one addendum at a time, and a wording-only conflict variant. This is a controlled, English, single-line clause grammar, not a general PDF reader. Only bracketed instructions are authoritative in the fixtures; unmarked prose is not interpreted. Unknown marked syntax fails validation. The document checks require matching headers, selectable text, unrotated pages, at most 8 pages and at most 2,000,000 bytes per file. They are not a security sandbox or proof of authenticity. Use trusted synthetic inputs only.

No OCR, arbitrary tables, chained amendments, legal interpretation, general-purpose document chat, automatic submission, persistent audit log or collaboration. Manual choices are session-only annotations, not a determination of legal precedence. Never rely on this demo to meet a real deadline.

## Interview talking points

- **Ask the buyer to challenge May 17.** Open both pages and compare the replacement verb and target with the questions note. A later date is evidence of a date, not authority to change a bid.
- **Remove one word.** The conflict variant makes uncertainty visible in the UI and the CSV instead of silently choosing a date. Ask who should be entitled to resolve it and what should be recorded.
- **Separate extraction from authority.** Show the fabricated-quote test, then the example where a real quote points to the wrong obligation. Source existence and supersession are different checks.
- **Describe a deployment gate.** Before handling real tenders, collect authorized sample families, label obligations and page spans, measure false replacements separately from missing changes, and require reviewer sign-off. Those steps have not been performed here.

## Bookmark credit

The BidDelta brief in `bookmark-project-picks.md` credits [@kingofknowwhere's public-document corpus bookmark](https://twitter.com/kingofknowwhere/status/2105634831866732808) and [@akshay_pachaar's MarkItDown conversion bookmark](https://twitter.com/akshay_pachaar/status/1874795304920445123). These are inspirations supplied in the brief, not authorship claims or runtime dependencies. No bookmarked corpus was downloaded or used; the Northbridge documents and all requirements in this demo are fictional.
