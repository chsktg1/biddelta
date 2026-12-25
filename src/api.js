async function request(path, options) {
  const response = await fetch("/api/" + path, options);
  if (!response.ok) {
    const info = await response.json().catch(() => null);
    throw new Error(
      typeof info?.detail === "string"
        ? info.detail
        : "Could not read this PDF pair.",
    );
  }
  return response;
}

export async function fixtures(mode) {
  const get = async (name) =>
    new File([await (await request("fixtures/" + name)).blob()], name, {
      type: "application/pdf",
    });
  const [original, addendum] = await Promise.all([
    get("tender.pdf"),
    get(mode === "conflict" ? "conflict.pdf" : "addendum.pdf"),
  ]);
  return { original, addendum };
}

export async function submit(pair, decisions, csv = false) {
  const body = new FormData();
  for (const [role, file] of Object.entries(pair)) {
    if (file.size > 2000000)
      throw new Error("Select a synthetic PDF under 2 MB.");
    body.append(role, file);
  }
  body.append("decisions", JSON.stringify(decisions));
  const res = await request(csv ? "checklist.csv" : "review", {
    method: "POST",
    body,
  });
  if (!csv) return res.json();
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = "biddelta.csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}
