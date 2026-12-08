let count = 0;
const btn = document.getElementById("counter-btn");
const status = document.getElementById("status");
btn?.addEventListener("click", () => {
  count += 1;
  btn.textContent = `Clicks: ${count}`;
  if (status) status.textContent = `Updated at ${new Date().toISOString()}`;
});
