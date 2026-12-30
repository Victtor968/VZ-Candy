import { KEYS, project, normalize, formatDuration } from "./telemetry.mjs";
import { artwork } from "./artwork.mjs";
const css = /* css */ `
:host {
  display: block;
  color: var(--primary-text-color, #e9edf4);
  --muted: var(--secondary-text-color, #a5b2c2);
  --blue: #8ebdf5;
  --border: var(--divider-color, #303945);
  --surface: var(--secondary-background-color, #202630);
}
ha-card {
  display: block;
  width: 100%;
  padding: 18px;
  border-radius: var(--ha-card-border-radius, 14px);
  box-sizing: border-box;
  overflow: hidden;
}
.shell {
  container-type: inline-size;
}
.hero {
  display: grid;
  grid-template-columns: minmax(155px, 0.8fr) minmax(0, 1.3fr);
  gap: 22px;
  align-items: center;
}
.machine {
  display: grid;
  justify-items: center;
  min-width: 0;
}
.machine svg {
  width: min(100%, 255px);
  height: auto;
  overflow: visible;
}
.machine-label {
  color: var(--muted);
  font-size: 11px;
  text-align: center;
  margin-top: 8px;
}
.info {
  min-width: 0;
}
.statusrow {
  display: flex;
  align-items: center;
  gap: 7px;
  justify-content: space-between;
  flex-wrap: wrap;
}
.status {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  border-radius: 20px;
  padding: 5px 10px;
  background: #293444;
  color: #cce5ff;
  font-size: 13px;
  font-weight: 650;
}
.status::before {
  content: "";
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
}
.status.ok {
  background: #253a32;
  color: #9be0b8;
}
.status.warn {
  background: #42331f;
  color: #f5cf8c;
}
.status.error {
  background: #482a30;
  color: #ffb5b5;
}
small,
.secondary {
  color: var(--muted);
}
h2 {
  font-size: 22px;
  margin: 12px 0 4px;
  overflow-wrap: anywhere;
}
p {
  margin: 0;
}
.time {
  font-size: clamp(35px, 5vw, 57px);
  font-weight: 600;
  letter-spacing: -1.5px;
  line-height: 1.04;
  font-variant-numeric: tabular-nums;
  margin: 10px 0 4px;
  overflow-wrap: anywhere;
}
.time small {
  font-size: 19px;
  letter-spacing: 0;
  font-weight: 400;
}
.phase-list {
  display: flex;
  gap: 5px;
  font-size: 11px;
  color: var(--muted);
  margin: 15px 0 16px;
}
.phase-list span {
  flex: 1;
  min-width: 0;
  text-align: center;
  padding-top: 8px;
  border-top: 3px solid var(--border);
  overflow-wrap: anywhere;
}
.phase-list .active {
  color: var(--primary-color, #8ebdf5);
  border-color: var(--primary-color, #8ebdf5);
  font-weight: 700;
}
.meta {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 7px;
  margin: 10px 0;
}
.meta > div {
  padding: 9px;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  overflow-wrap: anywhere;
}
.meta strong {
  display: block;
  font-size: 16px;
}
.meta span {
  font-size: 11px;
  color: var(--muted);
}
.notice {
  font-size: 12px;
  margin-top: 10px;
  color: var(--primary-text-color);
  border-left: 3px solid #d5ab60;
  background: var(--surface);
  padding: 7px 10px;
}
.notice[hidden],
.phase-list span[hidden],
.diagnostic[hidden] {
  display: none !important;
}
.sub {
  color: var(--muted);
  font-size: 12px;
  margin-bottom: 12px;
}
.rotor {
  transform-origin: 191px 219px;
}
.laundry {
  opacity: 0;
}
.running .laundry,
.spinning .laundry,
.drying .laundry {
  opacity: 0.88;
}
.running .rotor {
  animation: tumble 12s ease-in-out infinite alternate;
}
.spinning .rotor {
  animation: rotate 1.6s linear infinite;
}
.drying .rotor {
  animation: tumble 17s ease-in-out infinite alternate;
}
@keyframes tumble {
  0%,
  12% {
    transform: rotate(0);
  }
  88%,
  100% {
    transform: rotate(360deg);
  }
}
@keyframes rotate {
  to {
    transform: rotate(360deg);
  }
}
@media (prefers-reduced-motion: reduce) {
  .rotor {
    animation: none !important;
  }
}
@container (max-width:520px) {
  .hero {
    grid-template-columns: 1fr;
    gap: 12px;
  }
  .machine svg {
    width: min(100%, 168px);
  }
  .machine-label {
    margin: 0;
  }
  .time {
    font-size: 42px;
  }
  .phase-list {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 8px;
    font-size: 11px;
  }
  .phase-list span {
    overflow-wrap: normal;
  }
  .meta strong {
    font-size: 15px;
  }
}
@media (max-width: 550px) {
  ha-card {
    padding: 12px;
  }
  .hero {
    grid-template-columns: 1fr;
    gap: 10px;
  }
  .machine svg {
    width: min(100%, 168px);
  }
}
`;
class VzCandyVisual extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._projection = {};
    this._tz = undefined;
  }
  setConfig(config) {
    if (!config?.entities || typeof config.entities.machine !== "string")
      throw new Error("Configurare entities.machine");
    this.ids = Object.fromEntries(
      KEYS.filter((k) => typeof config.entities[k] === "string").map((k) => [
        k,
        config.entities[k],
      ]),
    );
    this.shadowRoot.innerHTML = /* html */ `
      <style>${css}</style>
      <ha-card class="shell">
        <div class="sub" id="heading">VZ-Candy · Lavaggio e asciugatura</div>
        <div class="hero" id="hero">
          <div class="machine">
            ${artwork}
            <div class="machine-label">Animazione illustrativa della fase comunicata</div>
          </div>
          <div class="info">
            <div class="statusrow">
              <span id="status" class="status" role="status">Attesa dati</span>
              <small id="remote"></small>
            </div>
            <h2 id="program"></h2>
            <p id="phase" class="secondary"></p>
            <div id="time" class="time"><span id="number">—</span> <small id="suffix"></small></div>
            <p id="label" class="secondary"></p>
            <div id="phases" class="phase-list" aria-label="Fase comunicata dalla Candy">
              <span>Prelavaggio</span><span>Lavaggio</span><span>Risciacquo</span>
              <span>Centrifuga</span><span>Asciugatura</span><span>Fine</span>
            </div>
            <div class="meta">
              <div><strong id="temp">—</strong><span>Temperatura</span></div>
              <div><strong id="rpm">—</strong><span>Giri/min impostati</span></div>
              <div><strong id="dry">—</strong><span>Asciugatura</span></div>
            </div>
            <p id="duration" class="secondary" hidden></p>
            <p class="notice" id="warning" hidden></p>
            <small id="read"></small>
          </div>
        </div>
      </ha-card>
    `;
    this._render();
  }
  set hass(hass) {
    if (!this.ids) return;
    this._projection = project(hass.states, this.ids);
    this._tz = hass.config?.time_zone;
    this._render();
  }
  connectedCallback() {
    if (!this._timer) this._timer = setInterval(() => this._render(), 5000);
  }
  disconnectedCallback() {
    clearInterval(this._timer);
    this._timer = null;
  }
  getCardSize() {
    return 7;
  }
  getGridOptions() {
    return { columns: 12, rows: 7, min_columns: 6, min_rows: 3 };
  }
  _render() {
    const r = this.shadowRoot;
    if (!r.querySelector("#hero")) return;
    const d = normalize(this._projection, Date.now(), this._tz);
    const by = (id) => r.querySelector("#" + id);
    const put = (k, v) => {
      const e = by(k);
      if (e.textContent !== v) e.textContent = v;
    };
    by("hero").className = "hero " + d.anim;
    by("status").className = "status " + d.kind;
    put("status", d.status);
    put("remote", d.remoteText);
    put("program", d.program);
    put("phase", "Fase: " + d.phase);
    put("number", d.number);
    put("suffix", d.suffix);
    put("label", d.label);
    put("display", d.display);
    put("temp", d.temp);
    put("rpm", d.rpm);
    put("dry", d.dry);
    put(
      "duration",
      d.duration === null
        ? ""
        : "Durata stimata del ciclo: " + formatDuration(d.duration),
    );
    by("duration").hidden = d.duration === null;
    put("warning", d.warning);
    by("warning").hidden = !d.warning;
    put(
      "read",
      d.readText
        ? "Ultima lettura reale: " + d.readText
        : "In attesa di una lettura reale della lavatrice.",
    );
    Array.from(by("phases").children).forEach((el, i) => {
      el.classList.toggle("active", i === d.idx);
      el.hidden = i === 4 && !d.showDry;
      if (i === d.idx) el.setAttribute("aria-current", "step");
      else el.removeAttribute("aria-current");
    });
  }
}
if (!customElements.get("vz-candy-visual"))
  customElements.define("vz-candy-visual", VzCandyVisual);
