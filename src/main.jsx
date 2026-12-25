import React, { lazy, Suspense, useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  ArrowUpRight,
  ArrowLeftRight,
  CalendarDays,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CircleHelp,
  CircleMinus,
  CirclePlus,
  Download,
  FileText,
  FileCheck2,
  Globe2,
  Info,
  Layers3,
  ListChecks,
  ScanText,
  TriangleAlert,
  Upload,
  X,
  FlaskConical,
  Minus,
} from "lucide-react";
import "@fontsource-variable/public-sans/wght.css";
import "./style.css";
import { fixtures, submit } from "./api";

const Viewer = lazy(() => import("./Viewer"));
const labels = { original: "Original tender", addendum: "Addendum 01" };
const fields = {
  deadline: "Submission deadline",
  form: "Required form",
  channel: "Submission channel",
};
const fieldIcons = {
  deadline: CalendarDays,
  form: FileCheck2,
  channel: Globe2,
};
const states = {
  replaced: ArrowLeftRight,
  added: CirclePlus,
  withdrawn: CircleMinus,
  unchanged: Minus,
  unresolved: TriangleAlert,
  reviewed: CheckCircle2,
};
const active = (item) => item.active !== null;
const filters = {
  All: () => true,
  Changes: (item) => item.status !== "unchanged",
  Active: active,
};

function Modal({ close, children, wide }) {
  const ref = useRef(null);
  useEffect(() => {
    const node = ref.current;
    node.showModal();
    return () => node.close();
  }, []);
  return (
    <dialog
      className={wide ? "wide" : ""}
      ref={ref}
      aria-label={wide ? "PDF viewer" : "Review guide"}
      onCancel={close}
      onClick={(e) => {
        if (e.target === ref.current) close();
      }}
    >
      <div className="inside">{children}</div>
    </dialog>
  );
}

function Guide({ close }) {
  return (
    <>
      <div className="modalhead">
        <h2>Review guide</h2>
        <button className="icon" aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      <div className="guide">
        <h3>Compare a pair</h3>
        <p>
          Choose a demo or drop a synthetic PDF on either document. You can also
          use the upload buttons. Use the matching files from the fixtures
          folder, not real tender documents.
        </p>
        <h3>Check the evidence</h3>
        <p>
          Select any item, then open a page link to see the highlighted original
          wording. A new date alone never replaces an instruction.
        </p>
        <h3>Try a conflict</h3>
        <p>
          Switch to the conflict demo. The addendum no longer says “Replaces”.
          Leave the deadline flagged or choose a value with a reason. Reloading
          or changing files clears manual decisions.
        </p>
        <h3>Export the checklist</h3>
        <p>
          The CSV includes active requirements and flagged conflicts, even when
          the list is filtered. Withdrawals and questions stay out of the
          export.
        </p>
        <p>
          Only this computer processes the files. No OCR, legal advice or bid
          submission.
        </p>
      </div>
    </>
  );
}

function DocumentSlot({ role, file, pages, open, replace, busy }) {
  const input = useRef(null);
  const [over, setOver] = useState(false);
  return (
    <div
      className={"slot" + (over ? " over" : "")}
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => {
        e.preventDefault();
        setOver(false);
        if (!busy && e.dataTransfer.files.length)
          replace(role, e.dataTransfer.files[0]);
      }}
    >
      <button
        className="doc"
        onClick={() => open({ document: role })}
        title={"Open " + file.name}
      >
        <span className="pdf">
          <FileText />
        </span>
        <span className="docInfo">
          <strong>{labels[role]}</strong>
          <span className="meta">
            {file.name} <span>·</span> {pages} pages
          </span>
        </span>
      </button>
      <input
        type="file"
        hidden
        ref={input}
        accept="application/pdf,.pdf"
        aria-label={"Choose " + labels[role]}
        onChange={(e) => {
          const f = e.target.files[0];
          e.target.value = "";
          if (f) replace(role, f);
        }}
      />
      <button
        disabled={busy}
        className="icon"
        aria-label={"Replace " + labels[role]}
        title="Drop a fixture here or choose a PDF"
        onClick={() => input.current.click()}
      >
        <Upload />
      </button>
    </div>
  );
}

function Item({ item, selected, choose }) {
  const { obligation, original, addendum, status, key } = item;
  const Icon = fieldIcons[obligation],
    Badge = states[status];
  const changing =
    status === "replaced" || status === "unresolved" || status === "reviewed";
  return (
    <button className="row" aria-pressed={selected} onClick={choose}>
      <span className="symbol">
        <Icon />
      </span>
      <span className="rowtext">
        <strong>
          {obligation === "form"
            ? (item.active ?? original?.value ?? addendum.value)
            : fields[obligation]}
        </strong>
        <span className="detail">
          {changing && original && (
            <>
              <span className={status === "replaced" ? "old" : ""}>
                {original.value}
              </span>
              {status === "replaced" ? <ArrowRight /> : <span>/</span>}
            </>
          )}
          {changing
            ? addendum.value
            : obligation === "form"
              ? "Required form · Clause " + key
              : item.active}
        </span>
        {status === "reviewed" && (
          <span className="detail">Selected: {item.active}</span>
        )}
      </span>
      <span className={"badge " + status}>
        <Badge />
        {status}
      </span>
      <ChevronRight className="chev" />
    </button>
  );
}

function Quote({ source, open }) {
  const { quote, page, document, value } = source;
  const start = quote.indexOf(value);
  return (
    <button className="quote" onClick={() => open(source)}>
      <span className="source">
        <span>
          <FileText />
          {labels[document]}
        </span>
        <span className="jump">
          Page {page}
          <ArrowUpRight />
        </span>
      </span>
      <span className="words">
        {quote.slice(0, start)}
        <mark className={source.obligation === "deadline" ? "date" : ""}>
          {value}
        </mark>
        {quote.slice(start + value.length)}
      </span>
    </button>
  );
}

function DecisionForm({ item, decide, busy }) {
  const [choice, select] = useState("");
  const [reason, setReason] = useState("");
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        decide({ key: item.key, choice, reason: reason.trim() });
      }}
    >
      <h3>Record a manual decision</h3>
      <div className="choices">
        {Object.keys(labels).map((role) => (
          <label key={role}>
            <input
              type="radio"
              name="choice"
              checked={choice === role}
              onChange={() => select(role)}
            />
            {item[role].value}
          </label>
        ))}
      </div>
      <label className="reason">
        Reason
        <input
          type="text"
          value={reason}
          maxLength={300}
          required
          placeholder="Why are you choosing this value?"
          onChange={(e) => setReason(e.target.value)}
        />
      </label>
      <button className="primary" disabled={busy || !choice || !reason.trim()}>
        <Check />
        Apply decision
      </button>
    </form>
  );
}

function Evidence({ item, report, open, decide, busy, panel }) {
  return (
    <section
      className="panel evidence"
      ref={panel}
      tabIndex={-1}
      aria-label="Source evidence"
    >
      <div className="panelhead">
        <h2>
          <ScanText />
          Source evidence
        </h2>
        <span className="clause">Clause {item.key}</span>
      </div>
      <div className="body">
        <div
          className={
            "explain " + (item.status === "unresolved" ? "warning" : "")
          }
        >
          {item.status === "unresolved" ? <TriangleAlert /> : <CheckCircle2 />}
          <p>{item.explanation}</p>
        </div>
        {item.original && <Quote source={item.original} open={open} />}
        {item.addendum && <Quote source={item.addendum} open={open} />}
        {item.reviewable && (
          <DecisionForm
            key={item.key}
            item={item}
            decide={decide}
            busy={busy}
          />
        )}
        {item.decision && (
          <div className="decision">
            <strong>Selected: {item.active}</strong>
            <p>{item.decision.reason}</p>
            <button
              className="link"
              disabled={busy}
              onClick={() => decide(null)}
            >
              Undo decision
            </button>
          </div>
        )}
        {item.obligation === "deadline" &&
          report.excluded.map((c) => (
            <button
              key={c.document + c.identifier}
              className="aside"
              onClick={() => open(c)}
            >
              <Info />
              <span>
                <strong>Questions close {c.value}.</strong> This is a
                clarification deadline, not the bid deadline.
                <span className="jump">
                  {labels[c.document]} · Page {c.page}
                  <ArrowUpRight />
                </span>
              </span>
            </button>
          ))}
      </div>
    </section>
  );
}

function App() {
  const [data, setData] = useState(null);
  const [busy, wait] = useState(true);
  const [error, fail] = useState("");
  const [filter, setFilter] = useState("All");
  const [key, select] = useState(null);
  const [modal, show] = useState(null);
  const panel = useRef(null);
  const { report, pair, mode, decisions } = data || {};

  async function run(action) {
    wait(true);
    fail("");
    try {
      await action();
    } catch (e) {
      fail(e.message);
    } finally {
      wait(false);
    }
  }
  async function compare(mode, files) {
    await run(async () => {
      const pair = files || (await fixtures(mode));
      const report = await submit(pair, []);
      setData({ mode, pair, report, decisions: [] });
      setFilter("All");
      select(report.items[0].key);
    });
  }
  useEffect(() => {
    compare("standard");
  }, []);
  const visible = report?.items.filter(filters[filter]);
  const selected = visible?.find((row) => row.key === key) || visible?.[0];
  function decide(value) {
    run(async () => {
      const next = decisions.filter((d) => d.key !== selected.key);
      if (value) next.push(value);
      const result = await submit(pair, next);
      setData({ ...data, decisions: next, report: result });
      setFilter("All");
      select(selected.key);
    });
  }
  function choose(row) {
    select(row.key);
    if (matchMedia("(max-width: 900px)").matches) {
      panel.current.focus({ preventScroll: true });
      panel.current.scrollIntoView({ block: "start" });
    }
  }
  const count = report?.items.filter((i) => i.status === "unresolved").length;
  const close = () => show(null);
  return (
    <>
      <header>
        <div className="wrap bar">
          <div className="brand">
            <Layers3 />
            BidDelta
          </div>
          <span className="divider" />
          <span className="sub">Tender review</span>
          <span className="local">
            <i />
            Local only
          </span>
          <span className="divider" />
          <button className="help" onClick={() => show("guide")}>
            <CircleHelp />
            Guide
          </button>
        </div>
      </header>
      <main className="wrap" aria-busy={busy}>
        {error && (
          <div className="error" role="alert">
            {error} {report ? "The previous comparison is still shown." : ""}
            <button
              className="link"
              onClick={() => (report ? fail("") : compare("standard"))}
            >
              {report ? "Dismiss" : "Retry"}
            </button>
          </div>
        )}
        {!data ? (
          busy && <p role="status">Reading fixture PDFs…</p>
        ) : (
          <>
            <div className="heading">
              <div>
                <div className="number">
                  {report.number} <span>/</span> Synthetic tender
                </div>
                <h1>{report.title}</h1>
              </div>
              <div className="actions">
                <div className="select">
                  <FlaskConical />
                  <select
                    aria-label="Demo scenario"
                    value={mode}
                    onChange={(e) => compare(e.target.value)}
                    disabled={busy}
                  >
                    <option value="standard">Standard demo</option>
                    <option value="conflict">Conflict demo</option>
                    {mode === "custom" && (
                      <option value="custom">Local pair</option>
                    )}
                  </select>
                  <ChevronDown />
                </div>
                <button
                  className="primary"
                  disabled={busy}
                  onClick={() => run(() => submit(pair, decisions, true))}
                >
                  <Download />
                  Export CSV
                </button>
              </div>
            </div>
            <div className="documents">
              {Object.keys(labels).map((role) => (
                <DocumentSlot
                  key={role}
                  role={role}
                  file={pair[role]}
                  pages={report.pages[role]}
                  open={show}
                  busy={busy}
                  replace={(name, file) =>
                    compare("custom", { ...pair, [name]: file })
                  }
                />
              ))}
              <span className="connector">
                <ArrowRight />
              </span>
            </div>
            <div className="workspace">
              <section className="panel list" aria-label="Bid checklist">
                <div className="panelhead">
                  <h2>
                    <ListChecks />
                    Bid checklist
                  </h2>
                  <div
                    className="filters"
                    role="group"
                    aria-label="Checklist filter"
                  >
                    {Object.keys(filters).map((f) => (
                      <button
                        key={f}
                        aria-pressed={filter === f}
                        onClick={() => setFilter(f)}
                      >
                        {f}{" "}
                        <span>{report.items.filter(filters[f]).length}</span>
                      </button>
                    ))}
                  </div>
                </div>
                {visible.map((row) => (
                  <Item
                    key={row.key}
                    item={row}
                    selected={selected === row}
                    choose={() => choose(row)}
                  />
                ))}
                {!visible.length && <p className="empty">No matching items.</p>}
                <div className="summary" role="status">
                  <span>
                    <CheckCircle2 />
                    {report.items.filter(active).length} active
                  </span>
                  <span className={count ? "warning" : ""}>
                    <TriangleAlert />
                    {count} unresolved
                  </span>
                </div>
              </section>
              {selected && (
                <Evidence
                  key={mode}
                  {...{ report, busy, decide, panel }}
                  item={selected}
                  open={show}
                />
              )}
            </div>
          </>
        )}
      </main>
      {modal && (
        <Modal close={close} wide={modal !== "guide"}>
          {modal === "guide" ? (
            <Guide close={close} />
          ) : (
            <Suspense fallback={<p className="empty">Opening PDF…</p>}>
              <Viewer {...modal} file={pair[modal.document]} close={close} />
            </Suspense>
          )}
        </Modal>
      )}
    </>
  );
}
createRoot(document.getElementById("root")).render(<App />);
