const $ = (id) => document.getElementById(id);
let cameraStream = null;
let liveTimer = null;
let busy = false;

document.querySelectorAll(".tab").forEach(btn => btn.addEventListener("click", () => {
  document.querySelectorAll(".tab").forEach(x => x.classList.toggle("active", x === btn));
  $("video-panel").classList.toggle("hidden", btn.dataset.tab !== "video");
  $("live-panel").classList.toggle("hidden", btn.dataset.tab !== "live");
}));

const fileInput = $("video-file");
fileInput.addEventListener("change", () => {
  const file = fileInput.files[0];
  $("file-name").textContent = file ? `${file.name} · ${(file.size/1024/1024).toFixed(1)} Mt` : "Ei tiedostoa valittuna";
  $("analyze-btn").disabled = !file;
  $("video-status").textContent = file ? "Valmis analysoitavaksi." : "Valitse ensin videotiedosto.";
});
const dropzone = $("dropzone");
dropzone.addEventListener("dragover", e => { e.preventDefault(); dropzone.style.borderColor = "#5bd7ac"; });
dropzone.addEventListener("dragleave", () => dropzone.style.borderColor = "");
dropzone.addEventListener("drop", e => {
  e.preventDefault(); dropzone.style.borderColor = "";
  if (e.dataTransfer.files.length) {
    fileInput.files = e.dataTransfer.files;
    fileInput.dispatchEvent(new Event("change"));
  }
});

$("analyze-btn").addEventListener("click", async () => {
  const file = fileInput.files[0];
  if (!file) return;
  const btn = $("analyze-btn");
  btn.disabled = true; btn.textContent = "Analysoidaan…";
  $("video-status").textContent = "Video käsitellään palvelimella. Pitkä video voi kestää hetken.";
  $("video-result").classList.add("hidden");
  const data = new FormData(); data.append("file", file);
  try {
    const response = await fetch("/api/analyze-video", {method:"POST", body:data});
    if (!response.ok) {
      const err = await response.json().catch(() => ({}));
      throw new Error(err.detail || "Analysointi epäonnistui");
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    $("result-video").src = url;
    $("video-result").classList.remove("hidden");
    $("video-status").textContent = "Analysointi valmis.";
  } catch (e) {
    $("video-status").textContent = e.message;
  } finally {
    btn.disabled = false; btn.textContent = "Analysoi video";
  }
});

async function sendFrame() {
  if (!cameraStream || busy) return;
  const video = $("camera"), canvas = $("capture");
  if (video.readyState < 2) return;
  busy = true;
  try {
    const w = Math.min(video.videoWidth, 960);
    const h = Math.round(video.videoHeight * w / video.videoWidth);
    canvas.width = w; canvas.height = h;
    canvas.getContext("2d").drawImage(video, 0, 0, w, h);
    const blob = await new Promise(resolve => canvas.toBlob(resolve, "image/jpeg", .78));
    const data = new FormData(); data.append("file", blob, "frame.jpg");
    const response = await fetch("/api/live-frame", {method:"POST", body:data});
    if (!response.ok) throw new Error("Kuvankäsittely epäonnistui");
    const count = response.headers.get("X-Tracked-Count");
    if (count !== null) $("object-count").textContent = count;
    const imageBlob = await response.blob();
    const old = $("processed").src;
    const url = URL.createObjectURL(imageBlob);
    $("processed").src = url;
    if (old.startsWith("blob:")) URL.revokeObjectURL(old);
    $("processed").classList.remove("hidden");
    $("camera").classList.add("hidden");
    $("camera-placeholder").classList.add("hidden");
    $("live-state").textContent = "Seuranta käynnissä";
    $("live-status").textContent = "Käsitellään kamerakuvaa.";
  } catch (e) {
    $("live-status").textContent = e.message;
  } finally { busy = false; }
}

$("start-camera").addEventListener("click", async () => {
  try {
    cameraStream = await navigator.mediaDevices.getUserMedia({video:{width:{ideal:1280},height:{ideal:720}},audio:false});
    $("camera").srcObject = cameraStream;
    $("camera").classList.remove("hidden");
    $("processed").classList.add("hidden");
    $("camera-placeholder").classList.add("hidden");
    $("start-camera").disabled = true; $("stop-camera").disabled = false;
    $("live-state").textContent = "Käynnistyy";
    $("live-status").textContent = "Kamera käynnissä.";
    await fetch("/api/live-reset", {method:"POST"});
    liveTimer = setInterval(sendFrame, 250);
  } catch (e) {
    $("live-status").textContent = "Kameran avaaminen epäonnistui. Tarkista selaimen käyttöoikeus.";
  }
});
$("stop-camera").addEventListener("click", () => {
  if (liveTimer) clearInterval(liveTimer);
  liveTimer = null;
  if (cameraStream) cameraStream.getTracks().forEach(t => t.stop());
  cameraStream = null;
  $("camera").srcObject = null;
  $("camera").classList.add("hidden");
  $("processed").classList.add("hidden");
  $("camera-placeholder").classList.remove("hidden");
  $("start-camera").disabled = false; $("stop-camera").disabled = true;
  $("live-state").textContent = "Pysäytetty";
  $("live-status").textContent = "Kamera pysäytetty.";
});
