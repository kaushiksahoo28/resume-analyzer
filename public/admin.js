(function () {
  const form = document.getElementById("admin-form");
  const input = document.getElementById("admin-key");
  const statusEl = document.getElementById("status");
  const button = form.querySelector("button");

  function setStatus(message, isError) {
    statusEl.textContent = message;
    statusEl.classList.toggle("error", Boolean(isError));
  }

  function saveFile(blob) {
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "applicants.xlsx";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const key = input.value.trim();
    input.value = ""; // typed again for every download, and never stored
    if (!/^[\x20-\x7e]+$/.test(key)) {
      setStatus("Please enter the admin key using English letters, numbers and symbols only.", true);
      return;
    }
    button.disabled = true;
    setStatus("Preparing the Excel file...");
    try {
      const response = await fetch("/export-excel", { headers: { "X-Admin-Key": key } });
      if (!response.ok) {
        const reply = await response.json().catch(() => ({}));
        setStatus(reply.error || "Something went wrong. Please try again.", true);
        return;
      }
      saveFile(await response.blob());
      setStatus("applicants.xlsx has been downloaded.");
    } catch (err) {
      setStatus("Could not reach the server. Check your connection and try again.", true);
    } finally {
      button.disabled = false;
      input.focus();
    }
  });
})();
