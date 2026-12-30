// Shows the latest result of .github/workflows/aur.yml, read from GitHub's public API
const $ = (id) => document.getElementById(id);
const api = async (path) => { const r = await fetch(`https://api.github.com/repos/Ahmedxsaad/g502-hub/${path}`); if (!r.ok) throw new Error(`GitHub answered ${r.status}`); return r.json(); };
const mark = (id, how, words) => { $(id).className = how; if (words) $(id).querySelector("span").textContent = words; };
const ago = (date) => {
  const minutes = (Date.now() - new Date(date)) / 60000, f = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  return minutes < 90 ? f.format(-Math.max(1, Math.round(minutes)), "minute") : minutes < 2880 ? f.format(-Math.round(minutes / 60), "hour") : f.format(-Math.round(minutes / 1440), "day");
};

try {
  const [{ workflow_runs: [run] }, release] = await Promise.all([
    api("actions/workflows/aur.yml/runs?branch=main&status=completed&per_page=1"), api("releases/latest")]);
  const latest = release.tag_name.slice(1), { jobs } = await api(`actions/runs/${run.id}/jobs`);
  const check = jobs.find((j) => j.name === "check"), ran = (name) => check?.steps.some((s) => s.name === name && s.conclusion === "success");
  const good = check?.conclusion === "success", old = Date.now() - new Date(run.updated_at) > 3 * 864e5;
  $("when").textContent = `Last checked ${ago(run.updated_at)}.`; $("log").href = run.html_url;
  if (good) {
    for (const id of ["same", "hands", "file"]) mark(id, "good");
    $("verdict").textContent = old ? "It matched, but that was a while ago" : "The AUR package matches ours";
  } else {
    $("verdict").textContent = "Hold off on the AUR package";
    mark("same", "bad", "The last check didn’t pass. Something is different, or the check itself broke: the link below says which.");
    for (const id of ["hands", "file"]) mark(id, "", "Not sure while the check doesn’t pass.");
  }
  if (ran("The AUR has the latest release") && new Date(release.published_at) < new Date(run.updated_at)) mark("fresh", "good", `It has the latest release, ${latest}.`);
  else if (ran("The AUR is behind the latest release")) mark("fresh", "late", `The latest release is ${latest}, and the AUR doesn’t have it yet. The install script does.`);
  else mark("fresh", "", `The latest release is ${latest}. The AUR’s page shows which one it has.`);
} catch (error) {
  console.warn(error); $("verdict").textContent = "Couldn’t check just now";
  $("when").textContent = "GitHub didn’t answer. The link below has the latest result.";
  for (const id of ["same", "hands", "file", "fresh"]) mark(id, "", "Not checked just now.");
}

document.querySelectorAll("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
  const pre = b.parentElement.querySelector("pre");
  try { await navigator.clipboard.writeText(pre.textContent.trim()); b.textContent = "Copied"; }
  catch { getSelection().selectAllChildren(pre); b.textContent = "Press Ctrl+C"; }
  setTimeout(() => { b.textContent = "Copy"; }, 1800);
}));
