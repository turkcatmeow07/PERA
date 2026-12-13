const $ = (id) => document.getElementById(id);
const clean = (text) => text.split(/\r?\n/).map((l) => l.trim().toLowerCase().replace(/^https?:\/\//, "").replace(/\/.*$/, "")).filter(Boolean);
chrome.storage.local.get(["port", "token", "adult", "adultAction", "adultTone", "waitSec"]).then((c) => {
  $("action").value = c.adultAction || "off"; $("tone").value = c.adultTone || "calm"; $("wait").value = c.waitSec || 15;
  $("port").value = c.port || 47831; $("token").value = c.token || ""; $("adult").value = (c.adult || []).join("\n");
});
$("save").onclick = async () => {
  await chrome.storage.local.set({ port: parseInt($("port").value, 10) || 47831, token: $("token").value.trim(), adult: clean($("adult").value),
    adultAction: $("action").value, adultTone: $("tone").value, waitSec: Math.max(5, Math.min(120, parseInt($("wait").value, 10) || 15)) });
  $("msg").textContent = "Kaydedildi.";
};
$("test").onclick = async () => {
  try {
    const r = await fetch(`http://127.0.0.1:${parseInt($("port").value, 10) || 47831}/v1/cat`, {
      method: "POST", headers: { "X-Pera-Token": $("token").value.trim(), "Content-Type": "application/json" }, body: JSON.stringify({ cat: "other" }) });
    $("msg").textContent = r.status === 204 ? "Bağlandı." : r.status === 403 ? "Anahtar yanlış." : "Pera yanıt verdi ama beklenmedik: " + r.status;
  } catch (e) { $("msg").textContent = "Pera'ya ulaşılamadı. Pera açık mı ve eklenti Pera'da açık mı?"; }
};
