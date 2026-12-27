(function () {
  const MAX_PDF_BYTES = 4 * 1024 * 1024;
  const form = document.getElementById("form");
  const statusEl = document.getElementById("status");
  const resultsEl = document.getElementById("results");
  const button = form.querySelector("button");

  function setStatus(message, isError) {
    statusEl.textContent = message;
    statusEl.classList.toggle("error", Boolean(isError));
  }

  // Text only: AI output is never inserted as HTML.
  function add(parent, tag, text) {
    const el = document.createElement(tag);
    el.textContent = text;
    parent.appendChild(el);
    return el;
  }

  function showResult({ track, result, good_to_have: goodToHave }) {
    const body = document.getElementById("result-body");
    body.textContent = "";
    add(body, "h3", `${result.match_score}/100 - ${result.verdict}`);
    add(body, "p", track);
    add(body, "p", result.summary);
    const lists = [
      ["Matched skills", result.matched_skills],
      ["Missing required skills", result.missing_skills.filter((s) => !goodToHave.includes(s))],
      ["Missing good-to-have skills", result.missing_skills.filter((s) => goodToHave.includes(s))],
      ["Strengths", result.strengths],
      ["Tips to improve", result.improvement_suggestions],
    ];
    for (const [title, items] of lists) {
      add(body, "h3", title);
      const list = add(body, "ul", "");
      for (const item of items.length ? items : ["None found"]) add(list, "li", item);
    }
    resultsEl.hidden = false;
    resultsEl.scrollIntoView({ block: "start" });
  }

  // Returns a message if the file cannot be used, or "" if it is fine.
  // The server repeats these checks.
  async function checkFile(file) {
    if (!file || !file.name) return "Please choose your resume PDF.";
    if (!file.name.toLowerCase().endsWith(".pdf")) return "Please upload a PDF file.";
    if (file.size > MAX_PDF_BYTES) return "Your PDF is larger than 4 MB. Please upload a smaller file.";
    if (file.size === 0) return "This file is empty. Please choose another PDF.";
    const start = await file.slice(0, 1024).text();
    if (!start.includes("%PDF-")) return "This file is not a real PDF. Please upload a PDF file.";
    return "";
  }

  form.elements.resume.addEventListener("change", async (event) => {
    const file = event.target.files[0];
    setStatus(file ? await checkFile(file) : "", true);
  });

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (button.disabled) return;
    button.disabled = true;
    let stillWorking;
    try {
      const problem = await checkFile(form.elements.resume.files[0]);
      if (problem) {
        setStatus(problem, true);
        return;
      }
      resultsEl.hidden = true;
      setStatus("Analyzing your resume. This can take up to a minute...");
      stillWorking = setTimeout(() => {
        setStatus("Still working. The AI service is slower than usual, so please keep this page open...");
      }, 8000);
      const response = await fetch("/analyze", { method: "POST", body: new FormData(form) });
      const reply = await response.json().catch(() => ({}));
      clearTimeout(stillWorking);
      if (!response.ok) {
        setStatus(reply.error || "Something went wrong. Please try again.", true);
        const field = reply.field && form.elements[reply.field];
        if (field) field.focus();
        return;
      }
      const emailNote = reply.email_sent === "Yes"
        ? "The result was emailed to you. Check your Spam folder if you do not see it."
        : "We could not send the email, but your full result is shown below.";
      const saveNotes = {
        No: "This result was not saved to our records.",
        Unsure: "Saving took too long, so this result may not have been saved.",
      };
      setStatus(["Analysis complete.", emailNote, saveNotes[reply.saved], reply.note].filter(Boolean).join(" "));
      showResult(reply);
    } catch (err) {
      console.error(err);
      setStatus("Could not reach the server. Check your connection and try again.", true);
    } finally {
      clearTimeout(stillWorking);
      button.disabled = false;
    }
  });
})();
