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

async function send(body) {
  const cfg = await chrome.storage.local.get(["port", "token"]);
  if (!cfg.token) return;
  try {
    await fetch(`http://127.0.0.1:${cfg.port || 47831}/v1/cat`, {
      method: "POST",
      headers: { "X-Pera-Token": cfg.token, "Content-Type": "application/json" },
      body: JSON.stringify(body)
    });
  } catch (e) { /* Pera kapalı olabilir; sessizce geç */ }
}

async function beat() {
  const cfg = await chrome.storage.local.get(["token", "adult", "extra"]);
  if (!cfg.token) return;
  const state = await chrome.idle.queryState(60);
  if (state !== "active") return;
  const tabs = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  const tab = tabs[0];
  if (!tab || !tab.url) return;
  const host = hostOf(tab.url);
  if (!host) return;
  await send({ cat: classify(host, cfg) });
}

function hostOf(url) {
  try { const u = new URL(url); if (u.protocol !== "http:" && u.protocol !== "https:") return null; return u.hostname.toLowerCase(); }
  catch (e) { return null; }
}

// +18 araya giren sayfa: yalnızca kullanıcının KENDİ listesindeki sitelerde ve seçtiği davranışa göre.
// Adres yalnızca bu tarayıcıda (storage.session) tutulur; Pera'ya hiçbir zaman gitmez, yalnızca "yönlendirildi" sayısı gider.
async function maybeIntercept(tabId, url) {
  const cfg = await chrome.storage.local.get(["adult", "adultAction"]);
  const action = cfg.adultAction || "off";
  if (action !== "pause" && action !== "newtab") return;
  const host = hostOf(url);
  if (!host || !matches(host, cfg.adult || [])) return;
  const key = "allow:" + host;
  const allow = (await chrome.storage.session.get(key))[key];
  if (allow && allow > Date.now()) return;                 // "Yine de gir" sonrası kısa süre geçiş izni
  send({ cat: "adult", ev: "redirect" });
  if (action === "newtab") { chrome.tabs.update(tabId, { url: "chrome://newtab/" }); return; }
  await chrome.storage.session.set({ ["pending:" + tabId]: url });
  chrome.tabs.update(tabId, { url: chrome.runtime.getURL("pause.html") });
}

chrome.tabs.onUpdated.addListener((tabId, info) => { if (info.url && !info.url.startsWith("chrome-extension://")) maybeIntercept(tabId, info.url); });

chrome.runtime.onMessage.addListener((msg) => { if (msg && msg.type === "proceed") send({ cat: "adult", ev: "proceed" }); });

chrome.runtime.onInstalled.addListener(() => chrome.alarms.create("pera-beat", { periodInMinutes: 0.5 }));
chrome.runtime.onStartup.addListener(() => chrome.alarms.create("pera-beat", { periodInMinutes: 0.5 }));
chrome.alarms.onAlarm.addListener((a) => { if (a.name === "pera-beat") beat(); });
