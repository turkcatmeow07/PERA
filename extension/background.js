// Pera tarayıcı eşlikçisi. Sitenin adresi bu dosyadan DIŞARI ÇIKMAZ: tür burada hesaplanır,
// Pera'ya (yalnızca bu bilgisayarda, 127.0.0.1) tek bir etiket gönderilir.
const BUILTIN = {
  video: ["youtube.com", "youtu.be", "netflix.com", "twitch.tv", "primevideo.com", "disneyplus.com", "dailymotion.com"],
  social: ["instagram.com", "x.com", "twitter.com", "facebook.com", "tiktok.com", "reddit.com", "snapchat.com", "threads.net", "linkedin.com"],
  game: ["steampowered.com", "epicgames.com", "roblox.com", "itch.io", "gog.com"]
};

function matches(host, list) {
  return list.some((d) => host === d || host.endsWith("." + d));
}

function classify(host, cfg) {
  const adult = (cfg.adult || []);
  if (matches(host, adult)) return "adult";            // yalnızca kullanıcının kendi listesi
  for (const cat of ["video", "social", "game"]) {
    if (matches(host, BUILTIN[cat]) || matches(host, (cfg.extra && cfg.extra[cat]) || [])) return cat;
  }
  return "other";
}

async function beat() {
  const cfg = await chrome.storage.local.get(["port", "token", "adult", "extra"]);
  if (!cfg.token) return;
  const state = await chrome.idle.queryState(60);
  if (state !== "active") return;
  const tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  const tab = tabs[0];
  if (!tab || !tab.url) return;
  let host;
  try { const u = new URL(tab.url); if (u.protocol !== "http:" && u.protocol !== "https:") return; host = u.hostname.toLowerCase(); }
  catch (e) { return; }
  const cat = classify(host, cfg);
  try {
    await fetch(`http://127.0.0.1:${cfg.port || 47831}/v1/cat`, {
      method: "POST",
      headers: { "X-Pera-Token": cfg.token, "Content-Type": "application/json" },
      body: JSON.stringify({ cat })
    });
  } catch (e) { /* Pera kapalı olabilir; sessizce geç */ }
}

chrome.runtime.onInstalled.addListener(() => chrome.alarms.create("pera-beat", { periodInMinutes: 0.5 }));
chrome.runtime.onStartup.addListener(() => chrome.alarms.create("pera-beat", { periodInMinutes: 0.5 }));
chrome.alarms.onAlarm.addListener((a) => { if (a.name === "pera-beat") beat(); });
