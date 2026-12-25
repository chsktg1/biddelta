import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Download, X } from "lucide-react";
import * as pdfjs from "pdfjs-dist";
import worker from "pdfjs-dist/build/pdf.worker.min.mjs?url";

pdfjs.GlobalWorkerOptions.workerSrc = worker;

export default function Viewer({ file, page = 1, box, quote, close }) {
  const canvas = useRef(null);
  const [current, go] = useState(page);
  const [doc, setDoc] = useState(null);
  const [url, setUrl] = useState(null);
  const [drawn, setDrawn] = useState(0);
  const [error, setError] = useState(false);
  useEffect(() => {
    const object = URL.createObjectURL(file);
    setUrl(object);
    const load = pdfjs.getDocument({
      url: object,
      standardFontDataUrl: location.origin + "/standard_fonts/",
      isEvalSupported: false,
      useSystemFonts: false,
    });
    load.promise.then(setDoc).catch(() => setError(true));
    return () => {
      load.destroy();
      URL.revokeObjectURL(object);
    };
  }, [file]);
  useEffect(() => {
    if (!doc) return;
    let stopped = false,
      task;
    setDrawn(0);
    doc
      .getPage(current)
      .then(async (p) => {
        if (stopped) return;
        const viewport = p.getViewport({
          scale: Math.min(2.5, 1800 / Math.max(...p.view.slice(2))),
        });
        const el = canvas.current;
        el.width = viewport.width;
        el.height = viewport.height;
        task = p.render({ canvasContext: el.getContext("2d"), viewport });
        await task.promise;
        if (!stopped) setDrawn(current);
      })
      .catch(() => {
        if (!stopped) setError(true);
      });
    return () => {
      stopped = true;
      task?.cancel();
    };
  }, [doc, current]);
  const highlighted = box && current === page && drawn === page;
  return (
    <>
      <div className="modalhead">
        <h2>{file.name}</h2>
        {url && (
          <a
            className="icon"
            href={url}
            download={file.name}
            aria-label="Download PDF"
          >
            <Download />
          </a>
        )}
        <button className="icon" onClick={close} aria-label="Close">
          <X />
        </button>
      </div>
      <div className="paperStage">
        {error ? (
          <p role="alert">
            PDF preview failed. Download the original to inspect it.
          </p>
        ) : (
          <div className="sheet">
            <canvas ref={canvas} aria-label={"PDF page " + current} />
            {highlighted && (
              <span
                className="highlight"
                style={{
                  left: box[0] * 100 + "%",
                  top: box[1] * 100 + "%",
                  width: (box[2] - box[0]) * 100 + "%",
                  height: (box[3] - box[1]) * 100 + "%",
                }}
              />
            )}
          </div>
        )}
      </div>
      {highlighted && <p className="caption">{quote}</p>}
      <div className="pager">
        <button
          className="icon"
          aria-label="Previous page"
          disabled={current === 1}
          onClick={() => go(current - 1)}
        >
          <ChevronLeft />
        </button>
        Page {current} of {doc?.numPages ?? "…"}
        <button
          className="icon"
          aria-label="Next page"
          disabled={!doc || current >= doc.numPages}
          onClick={() => go(current + 1)}
        >
          <ChevronRight />
        </button>
      </div>
    </>
  );
}
