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

  const byId = (id) => document.getElementById(id);

  // Everything is added with textContent, so no text can ever run as HTML.
  function fillList(id, items, emptyText) {
    const list = byId(id);
    list.textContent = "";
    for (const text of items.length ? items : [emptyText]) {
      const item = document.createElement("li");
      item.textContent = text;
      if (!items.length) item.className = "none";
      list.appendChild(item);
    }
  }

  function fillChips(id, title, items, emptyText) {
    byId(`${id}-title`).textContent = `${title} (${items.length})`;
    fillList(id, items, emptyText);
  }

  function showBanner(reply) {
    const messages = [
      reply.email_sent === "Yes"
        ? ["Email sent. Check your Spam folder if you do not see it."]
        : ["Email not sent. We could not send it, but your full result is on this page.", true],
      {
        Yes: ["Result saved to our records."],
        Unsure: ["Save not confirmed. Saving took too long, so this result may not have been saved.", true],
      }[reply.saved] || ["Result not saved. We could not add it to our records.", true],
    ];
    if (reply.note) messages.push([reply.note, true]);
    fillList("banner", messages.map(([text]) => text));
    messages.forEach(([, warn], index) => {
      byId("banner").children[index].classList.toggle("warn", Boolean(warn));
    });
  }

  function showResult(reply) {
    const { result, good_to_have: goodToHave } = reply;
    const score = result.match_score;
    resultsEl.dataset.verdict = result.verdict;
    byId("result-track").textContent = reply.track;
    byId("score-value").textContent = score;
    byId("verdict").textContent = result.verdict;
    byId("result-summary").textContent = result.summary;

    const meter = byId("meter");
    meter.setAttribute("aria-valuenow", score);
    meter.setAttribute("aria-valuetext", `${score} out of 100, ${result.verdict}`);
    byId("meter-fill").style.width = `${score}%`;

    showBanner(reply);
    const missing = result.missing_skills;
    fillChips("matched", "Matched skills", result.matched_skills, "No skills from this track were found.");
    fillChips("required", "Missing required skills",
      missing.filter((skill) => !goodToHave.includes(skill)), "None. Every required skill was found.");
    fillChips("optional", "Missing good-to-have skills",
      missing.filter((skill) => goodToHave.includes(skill)), "None. Every good-to-have skill was found.");
    fillList("strengths", result.strengths, "No specific strengths were picked out this time.");
    fillList("tips", result.improvement_suggestions, "No tips this time.");

    form.hidden = true;
    resultsEl.hidden = false;
    resultsEl.scrollIntoView({ block: "start" });
    byId("results-title").focus({ preventScroll: true });
  }

  byId("again").addEventListener("click", () => {
    form.reset(); // clears personal details and consent, in case the device is shared
    setStatus("");
    resultsEl.hidden = true;
    form.hidden = false;
    form.scrollIntoView({ block: "start" });
    form.elements.full_name.focus({ preventScroll: true });
  });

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
      setStatus("");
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
