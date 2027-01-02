export const KEYS = [
  "machine",
  "phase",
  "remaining",
  "program",
  "temp",
  "rpm",
  "dry",
  "duration",
  "scheduled",
  "selected_program",
  "selected_mode",
  "selected_temp",
  "selected_rpm",
  "selected_dry",
  "delay",
];
const INVALID = new Set([
  "unknown",
  "unavailable",
  "",
  "none",
  "None",
  "null",
  "NaN",
]);
const state = (e) =>
  typeof e?.state === "string" && !INVALID.has(e.state) ? e.state : null;
const integer = (x, min = 0, max = 99999) => {
  if (
    (typeof x !== "number" && typeof x !== "string") ||
    String(x).trim() === ""
  )
    return null;
  const n = Number(x);
  return Number.isSafeInteger(n) && n >= min && n <= max ? n : null;
};
const minutes = (e) => {
  const s = state(e);
  if (s === null) return null;
  const unit = e.attributes?.unit_of_measurement ?? "min";
  const factor = { min: 1, h: 60, s: 1 / 60 }[unit];
  if (!factor) return null;
  const n = Number(s) * factor;
  return Number.isFinite(n) &&
    n >= 0 &&
    n <= 10080 &&
    Math.abs(n - Math.round(n)) < 1e-6
    ? Math.round(n)
    : null;
};
const iso = (x) =>
  typeof x === "string" && /T\d\d:\d\d.*(?:Z|[+-]\d\d:\d\d)$/.test(x)
    ? Date.parse(x)
    : NaN;
const DRY = {
  no_dry: "Nessuna asciugatura",
  extra_dry: "Extra asciutto",
  iron_dry: "Pronto stiro",
  cupboard_dry: "Pronto armadio",
  "120_minutes": "120 min",
  "90_minutes": "90 min",
  "60_minutes": "60 min",
  "30_minutes": "30 min",
  cooldown: "Raffreddamento",
};
const STATUS = {
  Running: "In corso",
  Idle: "In attesa",
  Ready: "Pronta",
  Off: "Spenta",
  Paused: "In pausa",
  Finished: "Terminato",
  End: "Terminato",
  "Delayed start selection": "Impostazione partenza ritardata",
  "Delayed start programmed": "Partenza programmata",
  Error: "Errore",
  "Sending command": "Invio comando",
};
const PHASE = {
  Stopped: "Arrestato",
  "Pre-wash": "Prelavaggio",
  Wash: "Lavaggio",
  Rinse: "Risciacquo",
  "Last rinse": "Ultimo risciacquo",
  Spin: "Centrifuga",
  Drain: "Scarico",
  Dry: "Asciugatura",
  Drying: "Asciugatura",
  End: "Fine",
  Idle: "In attesa",
  Error: "Errore",
  Steam: "Vapore",
  "Good Night rinse hold": "Pausa risciacquo notturna",
};
const PHASE_INDEX = {
  "Pre-wash": 0,
  Wash: 1,
  Rinse: 2,
  "Last rinse": 2,
  Spin: 3,
  Drain: 3,
  Dry: 4,
  Drying: 4,
  End: 5,
};
const attrsFor = {
  machine: [
    "telemetry_confirmed",
    "last_successful_read",
    "command_pending",
    "statistics_pending",
    "remote_control",
    "program",
    "program_code",
    "remaining_minutes",
    "temperature",
    "spin_speed",
  ],
  phase: ["interpreted_phase"],
  program: ["ambiguous_program"],
  remaining: ["unit_of_measurement"],
  duration: ["unit_of_measurement"],
};
export function project(states, ids) {
  const o = {};
  for (const k of KEYS) {
    const e = states?.[ids[k]];
    if (!e) continue;
    const attributes = {};
    for (const key of attrsFor[k] || []) {
      const v = e.attributes?.[key];
      if (
        typeof v === "string" ||
        typeof v === "number" ||
        typeof v === "boolean" ||
        v === null
      )
        attributes[key] = v;
    }
    o[k] = { state: e.state, attributes };
  }
  return o;
}
const dateFmt = (stamp, tz, now, seconds = false) => {
  if (!Number.isFinite(stamp)) return null;
  try {
    const day = (d) =>
      new Intl.DateTimeFormat("it-IT", {
        timeZone: tz,
        day: "2-digit",
        month: "2-digit",
        year: "numeric",
      }).format(d);
    const time = new Intl.DateTimeFormat("it-IT", {
      timeZone: tz,
      hour: "2-digit",
      minute: "2-digit",
      ...(seconds ? { second: "2-digit" } : {}),
    }).format(stamp);
    return day(stamp) === day(now) ? time : day(stamp) + " · " + time;
  } catch {
    return null;
  }
};
const unit = (x, suff) => (x === null ? "—" : x + suff);
export function formatDuration(minutes) {
  const hours = Math.floor(minutes / 60);
  const remainder = minutes % 60;
  return [
    hours ? `${hours} h` : "",
    remainder || !hours ? `${remainder} min` : "",
  ]
    .filter(Boolean)
    .join(" ");
}
export function normalize(p, now = Date.now(), tz = "Europe/Rome") {
  const s = state(p.machine),
    a = p.machine?.attributes || {},
    rawPhase = state(p.phase),
    read = iso(a.last_successful_read),
    age = (now - read) / 1000;
  const cmd = a.command_pending === true || s === "Sending command",
    stat = a.statistics_pending === true,
    fresh = Boolean(
      s &&
        a.telemetry_confirmed === true &&
        Number.isFinite(read) &&
        age >= 0 &&
        age <= 90,
    ),
    valid = fresh && !cmd && !stat;
  const running = s === "Running",
    paused = s === "Paused",
    delayed = s === "Delayed start programmed",
    finished = ["Finished", "End"].includes(s),
    live = running || paused || delayed || finished;
  const interpreted = p.phase?.attributes?.interpreted_phase;
  const ph =
    valid && (running || paused) && rawPhase === "Wash" &&
    ["spin", "drain"].includes(interpreted)
      ? (interpreted === "spin" ? "Spin" : "Drain")
      : rawPhase;
  let status = STATUS[s] || "Non disponibile",
    kind = "idle";
  if (cmd) {
    status = "Invio comando";
    kind = "warn";
  } else if (stat) {
    status = "Aggiornamento statistiche";
    kind = "warn";
  } else if (!valid) {
    status =
      s === "Off"
        ? "Spenta / non raggiungibile"
        : s
          ? "Ultimo stato: " + status
          : "Non disponibile";
    kind = "warn";
  } else if (s === "Error") {
    kind = "error";
  } else if (running || finished) {
    kind = "ok";
  }
  let program =
    state(live ? p.program : p.selected_program) || "Non disponibile";
  // The Rapid ambiguity is keyed to the selector position, not the separate PrCode register.
  const code = a.program;
  if (
    (running || paused) &&
    (code === 4 || code === "4") &&
    (program === "Rapid 14" ||
      program === "4" ||
      p.program?.attributes?.ambiguous_program === true)
  )
    program = "Rapido · codice 4";
  let phase = valid ? PHASE[ph] || "Non disponibile" : "Non confermata";
  const scheduled =
    delayed && valid ? dateFmt(iso(state(p.scheduled)), tz, now) : null;
  const rem = integer(a.remaining_minutes, 0, 10080) ?? minutes(p.remaining);
  const duration = minutes(p.duration);
  let number = "—",
    suffix = "",
    label = "In attesa di lettura valida dalla Candy";
  if (valid) {
    if (delayed) {
      number = scheduled || "—";
      label = scheduled
        ? "Partenza confermata da Candy"
        : "In attesa dell’orario di partenza da Candy";
    } else if ((running || paused || finished) && rem !== null) {
      number = String(finished ? 0 : rem);
      suffix = "min";
      label = "Tempo residuo rilevato";
    } else if (running || paused || finished) {
      label = "Tempo residuo non disponibile";
    } else if (
      (s === "Ready" || s === "Idle" || s === "Delayed start selection") &&
      duration !== null &&
      duration > 0
    ) {
      number = String(duration);
      suffix = "min";
      label = "Durata stimata del programma";
    } else
      label =
        "Programma " +
        (program === "Non disponibile" ? "non disponibile" : "selezionato");
  } else if (cmd) label = "In attesa di conferma dalla Candy";
  else if (stat) label = "Attendere il termine delle statistiche";
  const remote =
    a.remote_control === true
      ? "Attivo"
      : a.remote_control === false
        ? "Disattivato"
        : "Non disponibile";
  const remoteText =
    "Controllo remoto: " +
    remote +
    (!valid && a.remote_control !== null && a.remote_control !== undefined
      ? " (ultimo dato)"
      : "");
  const dryRaw = live
    ? state(p.dry)
    : state(p.selected_mode) === "washing"
      ? "no_dry"
      : state(p.selected_dry);
  const dry = valid ? DRY[dryRaw] || "Non confermata" : "—";
  const drying = ["Dry", "Drying"].includes(ph);
  let temp = "—",
    rpm = "—";
  if (valid && !drying && !finished) {
    const t = integer(
      live ? (a.temperature ?? state(p.temp)) : state(p.selected_temp),
      0,
      100,
    );
    const r = integer(
      live ? (a.spin_speed ?? state(p.rpm)) : state(p.selected_rpm),
      0,
      2500,
    );
    temp = unit(t, " °C");
    rpm = unit(r, "");
  }
  const anim =
    valid && running
      ? ["Pre-wash", "Wash", "Rinse", "Last rinse"].includes(ph)
        ? "running"
        : ph === "Spin"
          ? "spinning"
          : drying
            ? "drying"
            : ""
      : "";
  const idx =
    valid && (running || paused || finished)
      ? finished
        ? 5
        : (PHASE_INDEX[ph] ?? -1)
      : -1;
  const display = scheduled
    ? scheduled.split(" · ").at(-1)
    : suffix === "min" && number !== "—"
      ? String(Math.floor(Number(number) / 60)).padStart(2, "0") +
        ":" +
        String(Number(number) % 60).padStart(2, "0")
      : "—";
  const warning = cmd
    ? "Invio comando in corso. Attendere conferma."
    : stat
      ? "Aggiornamento statistiche in corso. Attendere il termine."
      : !valid
        ? "Dati non confermati: attendere una nuova lettura."
        : s === "Error"
          ? "Errore comunicato dalla Candy. Consulta i dettagli sottostanti."
          : program === "Rapido · codice 4"
            ? "La Candy non distingue con certezza la variante del programma Rapido."
            : "";
  // The total duration entity is unavailable while running in the installed integration.
  // Never infer a percentage from an unrelated program estimate. Highlight confirmed phase only.
  return {
    status,
    kind,
    program,
    phase,
    number,
    suffix,
    label,
    remoteText,
    dry,
    temp,
    rpm,
    anim,
    idx,
    display,
    warning,
    readText: dateFmt(read, tz, now, true),
    duration: valid && delayed && duration > 0 ? duration : null,
    showDry: dryRaw !== "no_dry" || drying,
  };
}
