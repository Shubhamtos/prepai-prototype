// Camera answers. The video stays in this browser tab: only the sound (for typing out) and
// a few counted numbers are sent to the app.
const LIB = "https://cdn.jsdelivr.net/npm/@mediapipe/tasks-vision@1.4.0";
const MODELS = "https://storage.googleapis.com/mediapipe-models";
const MAX_SECONDS = 180;
const STEP_MS = 200;

async function loadModels() {
  const vision = await import(`${LIB}/vision_bundle.mjs`);
  const files = await vision.FilesetResolver.forVisionTasks(`${LIB}/wasm`);
  const options = (path, extra) => ({ baseOptions: { modelAssetPath: `${MODELS}/${path}` }, runningMode: "VIDEO", ...extra });
  const face = await vision.FaceLandmarker.createFromOptions(files,
    options("face_landmarker/face_landmarker/float16/1/face_landmarker.task", { outputFacialTransformationMatrixes: true, outputFaceBlendshapes: true, numFaces: 2 }));
  const pose = await vision.PoseLandmarker.createFromOptions(files,
    options("pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task", {}));
  return { face, pose };
}

function sample(models, video) {
  const now = performance.now();
  const face = models.face.detectForVideo(video, now);
  const pose = models.pose.detectForVideo(video, now);
  const out = { face: null, body: null, others: face.faceLandmarks.length > 1, light: brightness(video) };
  const matrix = face.facialTransformationMatrixes?.[0]?.data;
  if (face.faceLandmarks.length && matrix) {
    const deg = 180 / Math.PI;
    const points = face.faceLandmarks[0];
    const xs = points.map(p => p.x), ys = points.map(p => p.y);
    const shapes = face.faceBlendshapes?.[0]?.categories ?? [];
    out.face = { yaw: Math.atan2(matrix[8], matrix[10]) * deg,
                 pitch: Math.asin(Math.max(-1, Math.min(1, -matrix[9]))) * deg,
                 eyesAway: shapes.some(c => /^eyeLook(In|Out|Up|Down)/.test(c.categoryName) && c.score > 0.6),
                 smile: pair(shapes, "mouthSmile") > 0.4,
                 tense: pair(shapes, "browDown") > 0.5 || pair(shapes, "mouthPress") > 0.5,
                 width: Math.max(...xs) - Math.min(...xs),
                 x: (Math.max(...xs) + Math.min(...xs)) / 2, y: (Math.max(...ys) + Math.min(...ys)) / 2 };
  }
  const p = pose.landmarks?.[0];
  if (p && p[11].visibility > 0.5 && p[12].visibility > 0.5) {
    const w = video.videoWidth, h = video.videoHeight;
    const dx = (p[11].x - p[12].x) * w, dy = (p[11].y - p[12].y) * h;
    const width = Math.hypot(dx, dy);
    const hand = [15, 16, 19, 20].some(i => p[i].visibility > 0.5 &&
      Math.hypot((p[i].x - p[0].x) * w, (p[i].y - p[0].y) * h) < 0.7 * width);
    const wrists = [15, 16].filter(i => p[i].visibility > 0.5).map(i => [i, p[i].x * w / width, p[i].y * h / width]);
    // mid: where the shoulders are; neck: nose height above them (shrinks when shoulders are raised);
    // span: shoulder width in the picture (grows when leaning in). All but span are in shoulder widths.
    const mid = [(p[11].x + p[12].x) / 2 * w / width, (p[11].y + p[12].y) / 2 * h / width];
    const neck = mid[1] - p[0].y * h / width;
    // facing the camera, the left wrist is normally to the right of the right wrist in the picture
    const both = p[15].visibility > 0.5 && p[16].visibility > 0.5;
    out.body = { tilt: Math.atan2(dy, dx) * 180 / Math.PI, hand, wrists, mid, neck, span: width / w,
                 crossed: both && p[15].x < p[16].x };
  }
  return out;
}

const pair = (shapes, name) => shapes.filter(c => c.categoryName.startsWith(name))
  .reduce((sum, c) => sum + c.score / 2, 0);

// Speeds between neighbouring samples, in shoulder widths per second.
function speeds(samples, points) {
  const out = [];
  for (let i = 1; i < samples.length; i++) {
    for (const [id, x, y] of points(samples[i])) {
      const before = points(samples[i - 1]).find(w => w[0] === id);
      if (before) out.push(Math.hypot(x - before[1], y - before[2]) * 1000 / STEP_MS);
    }
  }
  return out;
}

const average = values => values.length ? Math.round(values.reduce((a, b) => a + b, 0) / values.length * 100) / 100 : null;

function brightness(video) {
  const canvas = (brightness.canvas ||= Object.assign(document.createElement("canvas"), { width: 32, height: 24 }));
  const g = canvas.getContext("2d", { willReadFrequently: true });
  g.drawImage(video, 0, 0, 32, 24);
  const px = g.getImageData(0, 0, 32, 24).data;
  let sum = 0;
  for (let i = 0; i < px.length; i += 4) sum += 0.299 * px[i] + 0.587 * px[i + 1] + 0.114 * px[i + 2];
  return sum / (px.length / 4);
}

const median = values => values.length ? [...values].sort((a, b) => a - b)[Math.floor(values.length / 2)] : 0;
const percent = (part, whole) => whole ? Math.round(100 * part / whole) : null;

function summarise(samples, start) {
  const faces = samples.filter(s => s.face), bodies = samples.filter(s => s.body);
  const base = { yaw: median(start.filter(s => s.face).map(s => s.face.yaw)),
                 pitch: median(start.filter(s => s.face).map(s => s.face.pitch)),
                 tilt: median(start.filter(s => s.body).map(s => s.body.tilt)),
                 neck: median(start.filter(s => s.body).map(s => s.body.neck)),
                 span: median(start.filter(s => s.body).map(s => s.body.span)) };
  const wrists = speeds(samples, s => s.body?.wrists ?? []);
  let moved = 0, pairs = 0;
  for (let i = 1; i < samples.length; i++) {
    const a = samples[i - 1].face, b = samples[i].face;
    if (a && b) { moved += Math.abs(b.yaw - a.yaw) + Math.abs(b.pitch - a.pitch); pairs++; }
  }
  return {
    samples: samples.length,
    face_missing_pct: percent(samples.length - faces.length, samples.length),
    away_pct: percent(faces.filter(s => Math.abs(s.face.yaw - base.yaw) > 20 ||
                                        Math.abs(s.face.pitch - base.pitch) > 15).length, faces.length),
    head_movement: pairs ? Math.round(moved / pairs * 1000 / STEP_MS) : null,
    shoulders_pct: percent(bodies.length, samples.length),
    tilted_pct: percent(bodies.filter(s => Math.abs(s.body.tilt - base.tilt) > 8).length, bodies.length),
    hand_face_pct: percent(bodies.filter(s => s.body.hand).length, bodies.length),
    hands_seen_pct: percent(bodies.filter(s => s.body.wrists.length).length, bodies.length),
    hand_movement: average(wrists),
    fast_hands_pct: percent(wrists.filter(v => v > 1.5).length, wrists.length),
    arms_crossed_pct: percent(bodies.filter(s => s.body.crossed).length, bodies.length),
    shoulder_sway: average(speeds(samples, s => s.body ? [[0, ...s.body.mid]] : [])),
    raised_shoulders_pct: base.neck ? percent(bodies.filter(s => s.body.neck < 0.85 * base.neck).length, bodies.length) : null,
    lean_change_pct: base.span ? percent(bodies.filter(s => Math.abs(s.body.span / base.span - 1) > 0.15).length,
                                         bodies.length) : null,
    smile_pct: percent(faces.filter(s => s.face.smile).length, faces.length),
    tense_face_pct: percent(faces.filter(s => s.face.tense).length, faces.length),
    eyes_away_pct: percent(faces.filter(s => s.face.eyesAway).length, faces.length),
    off_centre_pct: percent(faces.filter(s => Math.abs(s.face.x - 0.5) > 0.2 || s.face.y > 0.65 || s.face.y < 0.2).length,
                            faces.length),
    too_far_pct: percent(faces.filter(s => s.face.width < 0.15).length, faces.length),
    too_close_pct: percent(faces.filter(s => s.face.width > 0.5).length, faces.length),
    others_pct: percent(samples.filter(s => s.others).length, samples.length),
    brightness: Math.round(median(samples.map(s => s.light))),
  };
}

// The recorder gives webm or mp4; the app wants 16 kHz mono WAV.
async function toWavBase64(blob) {
  const context = new AudioContext();
  const decoded = await context.decodeAudioData(await blob.arrayBuffer());
  await context.close();
  const rate = 16000;
  const offline = new OfflineAudioContext(1, Math.max(1, Math.ceil(decoded.duration * rate)), rate);
  const source = offline.createBufferSource();
  source.buffer = decoded;
  source.connect(offline.destination);
  source.start();
  const samples = (await offline.startRendering()).getChannelData(0);
  const view = new DataView(new ArrayBuffer(44 + samples.length * 2));
  const text = (at, s) => [...s].forEach((c, i) => view.setUint8(at + i, c.charCodeAt(0)));
  text(0, "RIFF"); view.setUint32(4, 36 + samples.length * 2, true); text(8, "WAVEfmt ");
  view.setUint32(16, 16, true); view.setUint16(20, 1, true); view.setUint16(22, 1, true);
  view.setUint32(24, rate, true); view.setUint32(28, rate * 2, true);
  view.setUint16(32, 2, true); view.setUint16(34, 16, true);
  text(36, "data"); view.setUint32(40, samples.length * 2, true);
  samples.forEach((s, i) => view.setInt16(44 + i * 2, Math.max(-1, Math.min(1, s)) * 32767, true));
  const bytes = new Uint8Array(view.buffer);
  let binary = "";
  for (let i = 0; i < bytes.length; i += 32768) binary += String.fromCharCode(...bytes.subarray(i, i + 32768));
  return btoa(binary);
}

export default function ({ parentElement, data, setTriggerValue }) {
  const root = parentElement.querySelector(".cam");
  if (root.dataset.wired) return;
  root.dataset.wired = "1";
  const $ = name => root.querySelector(`[data-${name}]`);
  const live = $("live"), status = $("status"), start = $("start"), stop = $("stop");
  // Recordings live on the page, not on the server, so they survive Streamlit reruns until a refresh.
  const kept = (window.__prepaiVideos ||= {});
  let stream, timer, limit, recorders = [], cancelled = false;

  function show() {
    const rec = kept[data.key];
    $("replay").hidden = !rec;
    if (!rec) return;
    $("playback").src = rec.url;
    $("download").href = rec.url;
    $("download").download = `prepai_answer.${rec.ext}`;
  }

  function release() {
    clearInterval(timer);
    clearTimeout(limit);
    stream?.getTracks().forEach(t => t.stop());
    live.hidden = true;
    stop.hidden = true;
    start.hidden = false;
  }

  function record(source) {
    const recorder = new MediaRecorder(source);
    const chunks = [];
    recorder.ondataavailable = e => e.data.size && chunks.push(e.data);
    const done = new Promise(resolve => recorder.onstop = () => resolve(new Blob(chunks, { type: recorder.mimeType })));
    recorder.start(1000);
    return { recorder, done };
  }

  start.onclick = async () => {
    start.hidden = true;
    cancelled = false;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ video: { width: 640, height: 480 }, audio: true });
    } catch (e) {
      status.textContent = "The camera or microphone could not be opened. Allow access, or use microphone only.";
      start.hidden = false;
      return;
    }
    live.srcObject = stream;
    live.hidden = false;
    await live.play();

    status.textContent = "Loading camera analysis…";
    let models = null;
    try { models = await (window.__prepaiModels ||= loadModels()); }
    catch (e) { window.__prepaiModels = null; console.warn("camera analysis unavailable", e); }

    const first = [], samples = [];
    const take = into => { if (models && live.videoWidth) try { into.push(sample(models, live)); } catch (e) { console.warn(e); } };
    for (let left = 3; left > 0; left--) {
      status.textContent = `Look at the camera. Recording starts in ${left}…`;
      for (let i = 0; i < 1000 / STEP_MS; i++) { take(first); await new Promise(r => setTimeout(r, STEP_MS)); }
      if (cancelled) return;
    }

    stop.samples = samples;
    stop.first = first;
    const video = record(stream), audio = record(new MediaStream(stream.getAudioTracks()));
    recorders = [video, audio];
    timer = setInterval(() => take(samples), STEP_MS);
    limit = setTimeout(() => stop.onclick(), MAX_SECONDS * 1000);
    status.textContent = "● Recording. Press Stop when you have finished (3 minutes at most).";
    stop.hidden = false;
  };

  stop.onclick = async () => {
    stop.hidden = true;
    clearInterval(timer);
    clearTimeout(limit);
    status.textContent = "Preparing your answer…";
    const [video, audio] = recorders;
    recorders.forEach(r => r.recorder.state !== "inactive" && r.recorder.stop());
    const [videoBlob, audioBlob] = await Promise.all([video.done, audio.done]);
    const numbers = stop.samples.length ? summarise(stop.samples, stop.first) : null;
    release();
    if (kept[data.key]) URL.revokeObjectURL(kept[data.key].url);
    kept[data.key] = { url: URL.createObjectURL(videoBlob), ext: videoBlob.type.includes("mp4") ? "mp4" : "webm" };
    show();
    try {
      setTriggerValue("answer", { audio: await toWavBase64(audioBlob), camera: numbers });
      status.textContent = "Sent the sound to be typed out. Your video stayed on this computer.";
    } catch (e) {
      status.textContent = "The sound could not be read. Record again.";
    }
  };

  $("discard").onclick = () => {
    if (kept[data.key]) URL.revokeObjectURL(kept[data.key].url);
    delete kept[data.key];
    $("playback").removeAttribute("src");
    show();
  };

  show();
  return () => { cancelled = true; recorders.forEach(r => r.recorder.state !== "inactive" && r.recorder.stop()); release(); };
}
