import test from "node:test";
import assert from "node:assert/strict";
import {
  project,
  normalize,
  formatDuration,
} from "../../custom_components/vz_candy/dashboard/frontend/telemetry.mjs";

const now = Date.parse("2026-12-30T10:00:00Z");
const entity = (state, attributes = {}) => ({ state, attributes });
function fixture(state = "Idle", phase = "Stopped", attributes = {}) {
  return {
    machine: entity(state, {
      telemetry_confirmed: true,
      last_successful_read: new Date(now - 1000).toISOString(),
      remote_control: true,
      program: 15,
      remaining_minutes: 129,
      temperature: 30,
      spin_speed: 1200,
      ...attributes,
    }),
    phase: entity(phase),
    program: entity("Special 49'"),
    remaining: entity("129"),
    duration: entity("129"),
    dry: entity("iron_dry"),
    selected_program: entity("Special 49'"),
    selected_temp: entity("30"),
    selected_rpm: entity("1200"),
    selected_dry: entity("iron_dry"),
    scheduled: entity("2026-12-30T12:00:00Z"),
  };
}

test("delay displays confirmed local time and estimated cycle duration independently", () => {
  const result = normalize(
    fixture("Delayed start programmed"),
    now,
    "Europe/Rome",
  );
  assert.equal(result.number, "13:00");
  assert.equal(result.duration, 129);
  assert.equal(formatDuration(result.duration), "2 h 9 min");
  assert.equal(formatDuration(120), "2 h");
  assert.equal(formatDuration(30), "30 min");
  assert.equal(result.dry, "Pronto stiro");
  assert.equal(result.anim, "");
});

test("selector ambiguity uses program, not the unrelated firmware PrCode", () => {
  const data = fixture("Running", "Wash", { program: 4, program_code: 136 });
  data.program = entity("4", { ambiguous_program: true });
  const result = normalize(data, now);
  assert.equal(result.program, "Rapido · codice 4");
  assert.equal(result.anim, "running");
  assert.match(result.warning, /non distingue/);
  data.machine.attributes.program = 15;
  data.machine.attributes.program_code = 4;
  assert.equal(normalize(data, now).program, "4");
});

test("drying and cooldown omit wash settings and respect firmware target", () => {
  const data = fixture("Running", "Drying", {
    temperature: 0,
    spin_speed: 0,
    remaining_minutes: 48,
  });
  data.dry = entity("cooldown");
  const result = normalize(data, now);
  assert.equal(result.number, "48");
  assert.equal(result.dry, "Raffreddamento");
  assert.equal(result.temp, "—");
  assert.equal(result.rpm, "—");
  assert.equal(result.anim, "drying");
});

test("cached or busy states never animate or show values as confirmed", () => {
  for (const attrs of [
    { telemetry_confirmed: false },
    { last_successful_read: new Date(now - 91_000).toISOString() },
    { command_pending: true },
    { statistics_pending: true },
  ]) {
    const result = normalize(fixture("Running", "Spin", attrs), now);
    assert.equal(result.anim, "");
    assert.equal(result.number, "—");
    assert.equal(result.idx, -1);
    assert.ok(result.warning);
  }
});

test("only the configured entities and whitelisted scalar attributes are projected", () => {
  assert.deepEqual(
    project(
      {
        private: entity("secret"),
        washer: entity("Idle", {
          remote_control: true,
          token: "secret",
          program: 15,
          unrelated: { x: 1 },
        }),
      },
      { machine: "washer", password: "private" },
    ),
    {
      machine: {
        state: "Idle",
        attributes: { remote_control: true, program: 15 },
      },
    },
  );
});

test("unavailable and completed states do not invent remaining time or animation", () => {
  assert.equal(normalize({}, now).number, "—");
  const result = normalize(
    fixture("Finished", "End", { remaining_minutes: 0 }),
    now,
  );
  assert.equal(result.number, "0");
  assert.equal(result.idx, 5);
  assert.equal(result.anim, "");
});

test("wash-only selection ignores stale drying options and hides the drying phase", () => {
  const data = fixture();
  data.selected_mode = entity("washing");
  data.selected_dry = entity("90_minutes");
  const result = normalize(data, now);
  assert.equal(result.dry, "Nessuna asciugatura");
  assert.equal(result.showDry, false);
});

test("interpreted phase is projected and drives the existing step and animation", () => {
  const data = fixture("Running", "Wash");
  const ids = Object.fromEntries(Object.keys(data).map(k => [k, k]));
  for (const [phase, label, animation] of [
    ["spin", "Centrifuga", "spinning"],
    ["drain", "Scarico", ""],
  ]) {
    data.phase.attributes.interpreted_phase = phase;
    const projected = project(data, ids);
    assert.equal(projected.phase.state, "Wash");
    assert.equal(projected.phase.attributes.interpreted_phase, phase);
    const result = normalize(projected, now);
    assert.equal(result.phase, label);
    assert.equal(result.idx, 3);
    assert.equal(result.anim, animation);
    assert.equal(normalize(projected, now + 91000).idx, -1);
    assert.equal(normalize(projected, now + 91000).anim, "");
    projected.machine.state = "Paused";
    assert.equal(normalize(projected, now).idx, 3);
    assert.equal(normalize(projected, now).anim, "");
    projected.phase.state = "Drying";
    assert.equal(normalize(projected, now).phase, "Asciugatura");
    projected.machine.attributes.telemetry_confirmed = false;
    assert.equal(normalize(projected, now).phase, "Non confermata");
  }
});
