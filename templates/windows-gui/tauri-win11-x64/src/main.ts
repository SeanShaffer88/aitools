import { invoke } from "@tauri-apps/api/core";

const btn = document.getElementById("ping-btn");
const out = document.getElementById("out");

btn?.addEventListener("click", async () => {
  const res = await invoke<string>("greet", { name: "Windows 11 x64" });
  if (out) out.textContent = res;
});
