// Araya giren sayfa: bekletir, kısa bir mesaj gösterir. Bu bir kilit değil, bir duraklamadır.
const CALM = [
  ["Bir dur.", "Bunu şu an gerçekten istiyor musun? Nefes al, sonra karar ver."],
  ["Küçük bir mola.", "Bir bardak su, iki dakika yürüyüş. İstersen sonra yine gelirsin."],
  ["Hazır mısın?", "Bu sayfa senin kendi listende. Karar yine senin; sadece bir kez daha düşün."]
];
const TEASE = [
  ["Yakalandın :D", "Bu siteyi listene sen yazdın, ben de seni burada bekletiyorum. Kontrol bende bir süre."],
  ["Hop, nereye?", "Kendi koyduğun kuralı kendin delmeye çalışıyorsun. Sayaç bitene kadar mizah benden."],
  ["Pera bakıyor :P", "Sıradaki 15 saniye bana ait. Geri dönersen herkes kazanır."]
];
const $ = (id) => document.getElementById(id);
(async () => {
  const cfg = await chrome.storage.local.get(["adultTone", "waitSec"]);
  const wait = Math.max(5, Math.min(120, parseInt(cfg.waitSec, 10) || 15));
  const pool = cfg.adultTone === "tease" ? TEASE : CALM;
  const [title, msg] = pool[Math.floor(Math.random() * pool.length)];
  $("title").textContent = title; $("msg").textContent = msg;
  const tab = await chrome.tabs.getCurrent();
  const key = "pending:" + tab.id;
  const url = (await chrome.storage.session.get(key))[key];
  $("back").onclick = () => chrome.tabs.update(tab.id, { url: "chrome://newtab/" });
  let left = wait;
  const tick = () => {
    $("count").textContent = left > 0 ? String(left) : "";
    if (left <= 0) { $("go").disabled = false; return; }
    left -= 1; setTimeout(tick, 1000);
  };
  tick();
  $("go").onclick = async () => {
    if (!url) { chrome.tabs.update(tab.id, { url: "chrome://newtab/" }); return; }
    const host = new URL(url).hostname.toLowerCase();
    await chrome.storage.session.set({ ["allow:" + host]: Date.now() + 10 * 60 * 1000 });   // 10 dk geçiş izni
    chrome.runtime.sendMessage({ type: "proceed" });
    chrome.tabs.update(tab.id, { url });
  };
})();
