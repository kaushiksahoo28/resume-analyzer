(function () {
  const MAX_PDF_BYTES = 4 * 1024 * 1024;
  const form = document.getElementById("form");
  const statusEl = document.getElementById("status");
  const button = form.querySelector("button");

  function setStatus(message, isError) {
    statusEl.textContent = message;
    statusEl.classList.toggle("error", Boolean(isError));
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
    try {
      const problem = await checkFile(form.elements.resume.files[0]);
      if (problem) {
        setStatus(problem, true);
        return;
      }
      setStatus("Checking your details...");
      const response = await fetch("/analyze", { method: "POST", body: new FormData(form) });
      const reply = await response.json().catch(() => ({}));
      if (!response.ok) {
        setStatus(reply.error || "Something went wrong. Please try again.", true);
        const field = reply.field && form.elements[reply.field];
        if (field) field.focus();
        return;
      }
      setStatus(reply.message);
    } catch (err) {
      console.error(err);
      setStatus("Could not reach the server. Check your connection and try again.", true);
    } finally {
      button.disabled = false;
    }
  });
})();
