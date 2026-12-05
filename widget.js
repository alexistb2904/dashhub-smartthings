const { html, hooks, state, editing, now, registerWidget, Icon, Key, Feed, Empty, run, openSheet, t, locale } = window.DashHub;
const { useState, useEffect, useRef } = hooks;

const SWATCHES = ["#ff3b30", "#ff8a3d", "#ffd60a", "#34c759", "#32d3e6", "#3478f6", "#af52de", "#ff5fa2"];
const TOGGLES = ["light", "switch", "plug", "fan", "siren"];
const PASSIVE = ["sensor", "hub", "camera", "button", "other"];
const WORDS = ["on", "off", "open", "closed", "opening", "closing", "partially open", "locked", "unlocked", "playing", "paused", "stopped",
  "run", "pause", "stop", "ready", "finished", "cleaning", "homing", "charging", "idle", "heating", "cooling", "fan only"];
const KEY = (word) => `smartthings.s_${word.replace(/ /g, "_")}`;

const link = () => state.value.smartthings ?? {};
const dev = (id) => state.value.smartthings_devices?.[id];
const fmt = (n, digits = 1) => Number(n).toLocaleString(locale(), { maximumFractionDigits: digits });
const pct = (ratio) => t("smartthings.n_percent", { n: Math.round((ratio ?? 0) * 100) });
const degrees = (n, unit = "C") => (n === undefined || n === null ? "…" : `${fmt(n)}°${unit}`);
const word = (value) => (value === undefined || value === null ? "" : WORDS.includes(value) ? t(KEY(value)) : String(value));
const mode = (value) => {
  const key = `smartthings.m_${value}`;
  const text = t(key);
  return text === key ? String(value).replace(/([a-z])([A-Z])/g, "$1 $2") : text;
};
const act = (w, name, params) => !editing.value && run(w, `smartthings.${name}`, params);
const command = (w, device, name) => act(w, "command", { device, command: name });
const has = (r, cap) => r.caps?.includes(cap);
const clock = (s) => {
  const m = Math.max(0, Math.round(s / 60));
  return m >= 60 ? `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")}` : t("smartthings.n_min", { n: m });
};

function describe(r) {
  if (!r.online) return t("smartthings.offline");
  switch (r.kind) {
    case "light":
      return r.on ? (r.level ? pct(r.level) : word("on")) : word("off");
    case "climate":
      return [r.mode && mode(r.mode), r.target !== undefined && degrees(r.target, r.unit)].filter(Boolean).join(", ");
    case "lock":
      return word(r.lock);
    case "shade":
      return r.level !== undefined && r.shade !== "closed" ? pct(r.level) : word(r.shade);
    case "garage":
      return word(r.door);
    case "valve":
      return word(r.valve);
    case "tv":
    case "speaker":
      if (r.on === false) return word("off");
      if (r.title) return r.artist ? `${r.title}, ${r.artist}` : r.title;
      return [r.input && (r.inputs?.find((s) => s.id === r.input)?.name ?? r.input), r.level !== undefined && pct(r.level)].filter(Boolean).join(", ");
    case "washer":
    case "dryer":
    case "dishwasher":
    case "oven":
      return r.ends ? t("smartthings.ends_in", { time: clock(r.ends - now()) }) : word(r.machine);
    case "fridge":
      return Object.values(r.zones ?? {}).map((n) => degrees(n, r.unit)).join(" · ") || word(r.on ? "on" : "off");
    case "vacuum":
      return word(r.movement);
  }
  if (r.water) return t("smartthings.leak_detected");
  if (r.smoke) return t("smartthings.smoke_detected");
  if (r.contact) return word(r.contact);
  if (r.motion !== undefined) return t(r.motion ? "smartthings.motion" : "smartthings.no_motion");
  if (r.presence !== undefined) return t(r.presence ? "smartthings.present" : "smartthings.away");
  if (r.temp !== undefined) return [degrees(r.temp, r.unit), r.humidity !== undefined && `${r.humidity}%`].filter(Boolean).join(" · ");
  if (r.power !== undefined && r.on !== undefined) return r.on ? `${fmt(r.power, 0)} W` : word("off");
  if (r.on !== undefined) return word(r.on ? "on" : "off");
  if (r.battery !== undefined) return t("smartthings.battery_n", { n: r.battery });
  return "";
}

const active = (r) => Boolean(r.on || r.lock === "unlocked" || r.contact === "open" || r.door === "open" || r.shade === "open"
  || r.valve === "open" || r.motion || r.water || r.smoke || r.machine === "run" || r.movement === "cleaning");

function onRelease(open) {
  const done = (ev) => {
    removeEventListener("pointerup", done);
    removeEventListener("pointercancel", done);
    if (ev.type === "pointerup") open();
  };
  addEventListener("pointerup", done);
  addEventListener("pointercancel", done);
}

function useTick(on) {
  const [, tick] = useState(0);
  useEffect(() => {
    if (!on) return;
    const timer = setInterval(() => tick((n) => n + 1), 15000);
    return () => clearInterval(timer);
  }, [on]);
}

function Missing({ picked, icon, pick }) {
  if (!link().connected) return html`<${Empty} icon="home" title=${t("smartthings.not_connected")} hint=${t("smartthings.check_the_extension")} />`;
  if (!picked) return html`<${Empty} icon=${icon} title=${pick} hint=${t("smartthings.in_the_editor")} />`;
  return html`<${Empty} icon=${icon} title=${t("smartthings.not_found")} hint=${t("smartthings.removed_or_other_home")} />`;
}

function tapOf(w, id, r) {
  const how = w.tap ?? "auto";
  const sheet = () => openSheet(Sheet, { w, id });
  if (how === "none") return null;
  if (how === "sheet") return sheet;
  if (how === "toggle" || TOGGLES.includes(r.kind) || (r.kind === "tv" && has(r, "switch"))) return () => act(w, "device", { device: id, mode: "toggle" });
  if (PASSIVE.includes(r.kind)) return null;
  return sheet;
}

function Tile({ w }) {
  const id = w.device;
  const r = dev(id);
  useTick(Boolean(r?.ends));
  if (!r) return html`<${Missing} picked=${id} icon="home" pick=${t("smartthings.pick_a_device_first")} />`;
  const name = w.name || r.name;
  const text = describe(r);
  const tap = tapOf(w, id, r);
  if (!tap) {
    return html`
      <button class="value st-value${active(r) ? " st-alert" : ""}" onClick=${() => openSheet(Sheet, { w, id })}
        aria-label=${`${name}, ${text}`}>
        <span class="value-head"><${Icon} name=${w.icon || r.icon} size=${18} /><span>${name}</span></span>
        <span class="value-text" style=${{ "--n": Math.max(4, text.length) }}>${text}</span>
      </button>`;
  }
  return html`
    <${Key} class="st-tile${r.online ? "" : " st-off"}" active=${active(r)} label=${text ? `${name}, ${text}` : name} onPress=${tap}
      onHold=${() => onRelease(() => openSheet(Sheet, { w, id }))}>
      <${Icon} name=${w.icon || r.icon} size=${30} />
      <span class="key-label">${name}</span>
      ${text && html`<span class="st-state">${text}</span>`}
    <//>`;
}

function Range({ label, value, min = 0, max = 100, step = 1, show, onSet }) {
  const [local, setLocal] = useState(null);
  const shown = local ?? value ?? min;
  return html`
    <label class="st-range">
      <span class="st-range-head"><span>${label}</span><span>${show(shown)}</span></span>
      <input type="range" min=${min} max=${max} step=${step} value=${shown}
        style=${{ "--v": `${max > min ? ((shown - min) / (max - min)) * 100 : 0}%` }}
        onInput=${(ev) => setLocal(Number(ev.currentTarget.value))}
        onChange=${(ev) => { onSet(Number(ev.currentTarget.value)); setTimeout(() => setLocal(null), 2500); }} />
    </label>`;
}

function Button({ icon, text, on, onClick, wide, label }) {
  return html`
    <button class="st-btn${on ? " on" : ""}${wide ? " wide" : ""}" aria-pressed=${on === undefined ? undefined : Boolean(on)}
      aria-label=${label} onClick=${onClick}>
      ${icon && html`<${Icon} name=${icon} size=${22} />`}${text && html`<span>${text}</span>`}
    </button>`;
}

function Choices({ title, options, current, onPick, show = String }) {
  if (!options?.length) return null;
  return html`
    <div class="st-group" role="group" aria-label=${title}>
      <span class="st-group-title">${title}</span>
      <div class="st-chips">
        ${options.map((o) => html`<${Button} key=${o} text=${show(o)} on=${o === current} onClick=${() => onPick(o)} />`)}
      </div>
    </div>`;
}

function Stepper({ w, id, r, big }) {
  const step = (by) => act(w, "climate", { device: id, kind: "step", value: by * (r.unit === "F" ? 1 : 0.5) });
  return html`
    <div class="st-stepper${big ? " big" : ""}">
      <button class="st-round" aria-label=${t("smartthings.cooler")} onClick=${() => step(-1)}><${Icon} name="minus" size=${24} /></button>
      <span class="st-target">
        <span class="st-target-now">${degrees(r.target ?? r.temp, r.unit)}</span>
        <span class="st-target-sub">${r.temp === undefined ? mode(r.mode ?? "") : t("smartthings.now_n", { n: degrees(r.temp, r.unit) })}</span>
      </span>
      <button class="st-round" aria-label=${t("smartthings.warmer")} onClick=${() => step(1)}><${Icon} name="plus" size=${24} /></button>
    </div>`;
}

function Facts({ r }) {
  const facts = [
    r.temp !== undefined && r.kind !== "climate" && ["thermometer", degrees(r.temp, r.unit)],
    r.humidity !== undefined && ["drop", `${r.humidity}%`],
    r.power !== undefined && ["bolt", `${fmt(r.power, 0)} W`],
    r.energy !== undefined && ["chart", `${fmt(r.energy, 1)} kWh`],
    r.lux !== undefined && ["sun", `${fmt(r.lux, 0)} lx`],
    r.battery !== undefined && [r.battery < 20 ? "battery-low" : "battery", `${r.battery}%`],
    r.contact && ["door", word(r.contact)],
    r.motion !== undefined && ["walk", t(r.motion ? "smartthings.motion" : "smartthings.no_motion")],
    r.presence !== undefined && ["user", t(r.presence ? "smartthings.present" : "smartthings.away")],
    r.water !== undefined && ["water", t(r.water ? "smartthings.leak_detected" : "smartthings.dry")],
    r.smoke !== undefined && ["fire", t(r.smoke ? "smartthings.smoke_detected" : "smartthings.clear")],
    !r.online && ["wifi", t("smartthings.offline")],
  ].filter(Boolean);
  if (!facts.length) return null;
  return html`<div class="st-facts">${facts.map(([icon, text]) => html`<span key=${icon}><${Icon} name=${icon} size=${16} />${text}</span>`)}</div>`;
}

function row(w, id, ...items) {
  return html`<div class="st-row">${items.map(([name, icon, text]) => html`
    <${Button} key=${name} icon=${icon} text=${text} onClick=${() => command(w, id, name)} />`)}</div>`;
}

function Media({ w, id, r }) {
  const playing = r.playback === "playing";
  return html`
    ${has(r, "mediaPlayback") && row(w, id,
      ...(has(r, "mediaTrackControl") ? [["previous", "prev", t("smartthings.c_previous")]] : []),
      [playing ? "pause" : "play", playing ? "pause" : "play", t(playing ? "smartthings.c_pause" : "smartthings.c_play")],
      ...(has(r, "mediaTrackControl") ? [["next", "next", t("smartthings.c_next")]] : [["stop", "stop", t("smartthings.c_stop")]]))}
    ${has(r, "audioVolume") && html`<${Range} label=${t("smartthings.volume")} value=${Math.round((r.level ?? 0) * 100)} show=${(v) => pct(v / 100)}
      onSet=${(v) => act(w, "set_level", { device: id, percent: v })} />`}
    <div class="st-row">
      ${has(r, "audioMute") && html`<${Button} icon=${r.muted ? "volume-off" : "volume"} text=${t("smartthings.mute_or_unmute")} on=${r.muted}
        onClick=${() => command(w, id, r.muted ? "unmute" : "mute")} />`}
      ${has(r, "switch") && html`<${Button} icon="power" text=${t(r.on ? "smartthings.turn_off" : "smartthings.turn_on")} on=${r.on}
        onClick=${() => act(w, "device", { device: id, mode: "toggle" })} />`}
    </div>
    ${has(r, "tvChannel") && row(w, id, ["channel_down", "chevron-down", t("smartthings.c_channel_down")],
      ["channel_up", "chevron-up", t("smartthings.c_channel_up")])}
    <${Choices} title=${t("smartthings.input")} options=${r.inputs?.map((s) => s.id)} current=${r.input}
      show=${(o) => r.inputs.find((s) => s.id === o)?.name ?? o} onPick=${(o) => act(w, "input", { device: id, source: o })} />`;
}

function Controls({ w, id, r }) {
  const toggle = has(r, "switch") && html`<${Button} wide icon="power" text=${t(r.on ? "smartthings.turn_off" : "smartthings.turn_on")} on=${r.on}
    onClick=${() => act(w, "device", { device: id, mode: "toggle" })} />`;
  const level = (name) => r.level !== undefined && html`<${Range} label=${name} value=${Math.round(r.level * 100)} show=${(v) => pct(v / 100)}
    onSet=${(v) => act(w, "set_level", { device: id, percent: v })} />`;
  switch (r.kind) {
    case "climate":
      return html`
        ${r.target !== undefined && html`<${Stepper} w=${w} id=${id} r=${r} big />`}
        ${toggle}
        <${Choices} title=${t("smartthings.mode")} options=${r.modes} current=${r.mode} show=${mode}
          onPick=${(o) => act(w, "climate_mode", { device: id, mode: o })} />
        <${Choices} title=${t("smartthings.fan")} options=${r.fan_modes} current=${r.fan_mode} show=${mode}
          onPick=${(o) => act(w, "fan_mode", { device: id, mode: o })} />`;
    case "tv":
    case "speaker":
      return html`<${Media} w=${w} id=${id} r=${r} />`;
    case "lock":
      return row(w, id, ["lock", "lock", t("smartthings.c_lock")], ["unlock", "lock-open", t("smartthings.c_unlock")]);
    case "shade":
      return html`${row(w, id, ["open", "chevron-up", t("smartthings.c_open")], ["pause", "pause", t("smartthings.c_pause")],
        ["close", "chevron-down", t("smartthings.c_close")])}${level(t("smartthings.position"))}`;
    case "garage":
    case "valve":
      return row(w, id, ["open", "chevron-up", t("smartthings.c_open")], ["close", "chevron-down", t("smartthings.c_close")]);
    case "washer":
    case "dryer":
    case "dishwasher":
    case "oven":
      return html`<${Machine} w=${w} id=${id} r=${r} />`;
    case "vacuum":
      return row(w, id, ["start", "play", t("smartthings.c_start")], ["pause", "pause", t("smartthings.c_pause")],
        ["dock", "home", t("smartthings.c_dock")]);
    case "siren":
      return html`${row(w, id, ["siren", "siren", t("smartthings.c_siren")], ["silence", "volume-off", t("smartthings.c_silence")])}`;
  }
  return html`
    ${toggle}
    ${has(r, "switchLevel") && level(t(r.kind === "fan" ? "smartthings.speed" : "smartthings.brightness"))}
    ${r.kelvin !== undefined && html`<${Range} label=${t("smartthings.white_temperature")} value=${r.kelvin} min=${r.min_k} max=${r.max_k} step=${100}
      show=${(v) => `${v} K`} onSet=${(v) => act(w, "color", { device: id, kind: "white", kelvin: v })} />`}
    ${r.color && html`
      <div class="st-group" role="group" aria-label=${t("smartthings.color")}>
        <span class="st-group-title">${t("smartthings.color")}</span>
        <div class="st-chips">
          ${SWATCHES.map((c) => html`<button key=${c} class="st-swatch" style=${{ background: c }} aria-label=${c}
            onClick=${() => act(w, "color", { device: id, kind: "color", color: c })} />`)}
        </div>
      </div>`}`;
}

function Machine({ w, id, r }) {
  useTick(Boolean(r.ends));
  const left = r.ends ? r.ends - now() : 0;
  const can = ["washerOperatingState", "dryerOperatingState", "dishwasherOperatingState"].some((c) => has(r, c));
  return html`
    <div class="st-machine-big">
      <span class="st-machine-state">${word(r.machine) || t("smartthings.s_idle")}</span>
      ${r.job && r.job !== "none" && html`<span class="st-machine-job">${mode(r.job)}</span>`}
      ${r.ends && html`<span class="st-machine-left">${t("smartthings.ends_in", { time: clock(left) })}</span>`}
      ${r.progress !== undefined && html`<span class="st-bar"><span style=${{ width: `${r.progress}%` }} /></span>`}
    </div>
    ${can && row(w, id, ["start", "play", t("smartthings.c_start")], ["pause", "pause", t("smartthings.c_pause")],
      ["stop", "stop", t("smartthings.c_stop")])}`;
}

function Sheet({ w, id }) {
  const r = dev(id);
  if (!r) return html`<div class="sheet-body"><h2 class="sheet-title">${t("smartthings.not_found")}</h2></div>`;
  const room = state.value.smartthings_rooms?.[r.room]?.name;
  return html`
    <div class="sheet-body st-sheet">
      <h2 class="sheet-title">${r.name}</h2>
      <p class="sheet-sub">${[room, describe(r)].filter(Boolean).join(" · ")}</p>
      <div class="st-controls">
        <${Facts} r=${r} />
        <${Controls} w=${w} id=${id} r=${r} />
        ${has(r, "refresh") && html`<${Button} icon="refresh" text=${t("smartthings.c_refresh")} onClick=${() => command(w, id, "refresh")} />`}
      </div>
    </div>`;
}

function Climate({ w }) {
  const id = w.device;
  const r = dev(id);
  if (!r) return html`<${Missing} picked=${id} icon="thermometer" pick=${t("smartthings.pick_a_thermostat_first")} />`;
  return html`
    <div class="st-thermo">
      <button class="st-thermo-name" onClick=${() => openSheet(Sheet, { w, id })} aria-label=${t("smartthings.controls_of", { name: w.name || r.name })}>
        <${Icon} name=${r.icon} size=${16} /><span>${w.name || r.name}</span>
        <span class="st-thermo-mode">${r.on === false ? word("off") : mode(r.doing && r.doing !== "idle" ? r.doing : r.mode ?? "")}</span>
      </button>
      ${r.target !== undefined
        ? html`<${Stepper} w=${w} id=${id} r=${r} />`
        : html`<span class="st-target-now">${degrees(r.temp, r.unit)}</span>`}
    </div>`;
}

function Remote({ w }) {
  const id = w.device;
  const r = dev(id);
  if (!r) return html`<${Missing} picked=${id} icon="tv" pick=${t("smartthings.pick_a_tv_first")} />`;
  const playing = r.playback === "playing";
  const press = (name) => () => command(w, id, name);
  const round = (name, icon, label) => html`<button class="st-round" aria-label=${label} onClick=${press(name)}><${Icon} name=${icon} size=${22} /></button>`;
  return html`
    <div class="st-remote" data-noswipe>
      <div class="st-remote-head">
        <button class="st-power${r.on ? " on" : ""}" aria-pressed=${Boolean(r.on)} aria-label=${t(r.on ? "smartthings.turn_off" : "smartthings.turn_on")}
          onClick=${() => act(w, "device", { device: id, mode: "toggle" })}><${Icon} name="power" size=${22} /></button>
        <span class="st-remote-name"><span>${w.name || r.name}</span><span class="st-state">${describe(r)}</span></span>
        <button class="st-round" aria-label=${t("smartthings.all_controls")} onClick=${() => openSheet(Sheet, { w, id })}><${Icon} name="grid" size=${20} /></button>
      </div>
      <div class="st-remote-pads">
        ${has(r, "audioVolume") && html`
          <div class="st-rocker" role="group" aria-label=${t("smartthings.volume")}>
            ${round("volume_up", "plus", t("smartthings.c_volume_up"))}
            <span class="st-rocker-label">${r.level !== undefined ? Math.round(r.level * 100) : t("smartthings.vol")}</span>
            ${round("volume_down", "minus", t("smartthings.c_volume_down"))}
          </div>`}
        <div class="st-remote-mid">
          ${has(r, "audioMute") && html`<button class="st-round${r.muted ? " on" : ""}" aria-pressed=${Boolean(r.muted)}
            aria-label=${t("smartthings.mute_or_unmute")} onClick=${press(r.muted ? "unmute" : "mute")}><${Icon} name=${r.muted ? "volume-off" : "volume"} size=${22} /></button>`}
          ${has(r, "mediaPlayback") && html`
            <div class="st-transport">
              ${has(r, "mediaTrackControl") && round("previous", "prev", t("smartthings.c_previous"))}
              ${round(playing ? "pause" : "play", playing ? "pause" : "play", t(playing ? "smartthings.c_pause" : "smartthings.c_play"))}
              ${has(r, "mediaTrackControl") ? round("next", "next", t("smartthings.c_next")) : round("stop", "stop", t("smartthings.c_stop"))}
            </div>`}
        </div>
        ${has(r, "tvChannel") && html`
          <div class="st-rocker" role="group" aria-label=${t("smartthings.channel")}>
            ${round("channel_up", "chevron-up", t("smartthings.c_channel_up"))}
            <span class="st-rocker-label">${r.channel ?? t("smartthings.ch")}</span>
            ${round("channel_down", "chevron-down", t("smartthings.c_channel_down"))}
          </div>`}
      </div>
      ${r.inputs?.length > 0 && html`
        <div class="st-inputs">
          ${r.inputs.map((s) => html`<button key=${s.id} class="st-btn${s.id === r.input ? " on" : ""}" aria-pressed=${s.id === r.input}
            onClick=${() => act(w, "input", { device: id, source: s.id })}>${s.name}</button>`)}
        </div>`}
    </div>`;
}

function Appliance({ w }) {
  const id = w.device;
  const r = dev(id);
  useTick(Boolean(r?.ends));
  if (!r) return html`<${Missing} picked=${id} icon="water" pick=${t("smartthings.pick_an_appliance_first")} />`;
  const running = r.machine === "run" || r.movement === "cleaning";
  const zones = Object.entries(r.zones ?? {});
  return html`
    <button class="st-appliance${running ? " on" : ""}" onClick=${() => openSheet(Sheet, { w, id })}
      aria-label=${t("smartthings.controls_of", { name: w.name || r.name })}>
      <span class="st-appliance-head"><${Icon} name=${r.icon} size=${18} /><span>${w.name || r.name}</span></span>
      ${zones.length
        ? html`<span class="st-zones">${zones.map(([k, n]) => html`<span key=${k}><small>${mode(k)}</small>${degrees(n, r.unit)}</span>`)}</span>`
        : html`<span class="st-appliance-state">${describe(r)}</span>`}
      ${r.progress !== undefined && running && html`<span class="st-bar"><span style=${{ width: `${r.progress}%` }} /></span>`}
      ${r.job && r.job !== "none" && running && html`<span class="st-appliance-job">${mode(r.job)}</span>`}
    </button>`;
}

function Chip({ w, id }) {
  const r = dev(id);
  const timer = useRef(0);
  const held = useRef(false);
  if (!r) return null;
  const tap = tapOf({ ...w, tap: "auto" }, id, r) ?? (() => openSheet(Sheet, { w, id }));
  const text = describe(r);
  return html`
    <button class="st-chip${active(r) ? " on" : ""}" aria-pressed=${active(r)} aria-label=${text ? `${r.name}, ${text}` : r.name}
      onPointerDown=${() => { held.current = false; timer.current = setTimeout(() => (held.current = true), 600); }}
      onPointerUp=${() => clearTimeout(timer.current)} onPointerLeave=${() => clearTimeout(timer.current)}
      onPointerCancel=${() => clearTimeout(timer.current)} onContextMenu=${(ev) => ev.preventDefault()}
      onClick=${() => (held.current ? openSheet(Sheet, { w, id }) : tap())}>
      <${Icon} name=${r.icon} size=${20} />
      <span class="st-chip-name">${r.name}</span>
      <span class="st-chip-state">${text}</span>
    </button>`;
}

function Room({ w }) {
  const room = state.value.smartthings_rooms?.[w.room];
  if (!room) return html`<${Missing} picked=${w.room} icon="sofa" pick=${t("smartthings.pick_a_room_first")} />`;
  const all = room.devices.filter((id) => dev(id));
  const lights = all.filter((id) => dev(id).kind === "light" && has(dev(id), "switch"));
  const lit = lights.filter((id) => dev(id).on).length;
  const air = all.map(dev).find((r) => r.temp !== undefined && r.kind !== "fridge");
  const picked = (w.devices ?? []).map((d) => d.value ?? d);
  const shown = picked.length ? picked : all.filter((id) => dev(id).kind !== "hub");
  return html`
    <div class="st-room">
      <div class="st-room-head">
        <span class="st-room-name">${w.name || room.name}</span>
        <span class="st-room-air">
          ${air && html`<span><${Icon} name="thermometer" size=${15} />${degrees(air.temp, air.unit)}</span>`}
          ${air?.humidity !== undefined && html`<span><${Icon} name="drop" size=${15} />${air.humidity}%</span>`}
        </span>
      </div>
      <div class="st-room-list" data-noswipe>
        ${lights.length > 1 && html`
          <button class="st-chip st-chip-all${lit ? " on" : ""}" aria-pressed=${lit > 0}
            onClick=${() => act(w, "room_lights", { room: w.room, mode: "toggle" })}>
            <${Icon} name="lightbulb" size=${20} />
            <span class="st-chip-name">${t("smartthings.the_lights")}</span>
            <span class="st-chip-state">${lit ? t("smartthings.n_on", { n: lit }) : word("off")}</span>
          </button>`}
        ${shown.map((id) => html`<${Chip} key=${id} w=${w} id=${id} />`)}
        ${!shown.length && html`<span class="st-none">${t("smartthings.nothing_in_this_room")}</span>`}
      </div>
    </div>`;
}

function Scenes({ w }) {
  const [ran, setRan] = useState(null);
  const all = state.value.smartthings_scenes ?? [];
  if (!link().connected) return html`<${Missing} picked="x" icon="star" />`;
  const picked = (w.scenes ?? []).map((s) => s.value ?? s);
  const scenes = picked.length ? picked.map((id) => all.find((s) => s.id === id)).filter(Boolean) : all;
  if (!scenes.length) return html`<${Empty} icon="star" title=${t("smartthings.no_scenes")} hint=${t("smartthings.no_scenes_hint")} />`;
  return html`
    <div class="st-scenes" data-noswipe>
      ${scenes.map((s) => html`
        <button key=${s.id} class="st-scene${ran === s.id ? " on" : ""}" onClick=${() => {
          act(w, "scene", { scene: s.id });
          setRan(s.id);
          setTimeout(() => setRan(null), 1500);
        }}>
          <${Icon} name=${ran === s.id ? "check" : "star"} size=${22} /><span>${s.name}</span>
        </button>`)}
    </div>`;
}

const MODE_ICONS = { home: "home", away: "walk", night: "moon", vacation: "rocket", sleep: "moon" };

function Mode({ w }) {
  const s = link();
  if (!s.connected) return html`<${Missing} picked="x" icon="home" />`;
  if (!s.modes?.length) return html`<${Empty} icon="home" title=${t("smartthings.no_modes")} />`;
  return html`
    <div class="st-modes" role="radiogroup" aria-label=${t("smartthings.home_mode")} data-noswipe>
      ${s.modes.map((m) => html`
        <button key=${m.id} role="radio" aria-checked=${m.id === s.mode} class="st-mode${m.id === s.mode ? " on" : ""}"
          onClick=${() => act(w, "mode", { mode: m.id })}>
          <${Icon} name=${MODE_ICONS[m.name.toLowerCase()] ?? "home"} size=${22} /><span>${m.name}</span>
        </button>`)}
    </div>`;
}

function Home({ w }) {
  if (!link().connected) return html`<${Missing} picked="x" icon="shield" />`;
  const all = Object.entries(state.value.smartthings_devices ?? {});
  const low = Number(w.battery ?? 20);
  const groups = [
    ["water", "smartthings.leaks", all.filter(([, r]) => r.water || r.smoke || r.co)],
    ["door", "smartthings.open_doors", all.filter(([, r]) => r.contact === "open" || r.door === "open" || r.door === "opening")],
    ["lock-open", "smartthings.unlocked_locks", all.filter(([, r]) => r.lock === "unlocked")],
    ["walk", "smartthings.motion_now", all.filter(([, r]) => r.motion)],
    ["battery-low", "smartthings.low_batteries", all.filter(([, r]) => r.battery !== undefined && r.battery <= low)],
    ["wifi", "smartthings.offline_devices", all.filter(([, r]) => !r.online)],
  ].filter(([, , list]) => list.length);
  return html`
    <div class="st-home">
      <div class="st-home-head${groups.length ? "" : " ok"}">
        <${Icon} name=${groups.length ? "alert" : "shield"} size=${22} />
        <span>${groups.length ? t("smartthings.needs_a_look") : t("smartthings.all_good")}</span>
      </div>
      <div class="st-home-list" data-noswipe>
        ${groups.map(([icon, title, list]) => html`
          <div key=${title} class="st-home-group">
            <span class="st-group-title"><${Icon} name=${icon} size=${15} />${t(title)}</span>
            ${list.map(([id, r]) => html`
              <button key=${id} class="st-home-item" onClick=${() => openSheet(Sheet, { w, id })}>
                <span>${r.name}</span><span class="st-chip-state">${title === "smartthings.low_batteries" ? `${r.battery}%` : describe(r)}</span>
              </button>`)}
          </div>`)}
        ${!groups.length && html`<span class="st-none">${t("smartthings.all_good_hint")}</span>`}
      </div>
    </div>`;
}

function Energy({ w }) {
  const s = link();
  if (!s.connected) return html`<${Missing} picked="x" icon="bolt" />`;
  const meters = Object.entries(state.value.smartthings_devices ?? {}).filter(([, r]) => r.power !== undefined).sort((a, b) => b[1].power - a[1].power);
  if (!meters.length) return html`<${Empty} icon="bolt" title=${t("smartthings.no_meters")} hint=${t("smartthings.no_meters_hint")} />`;
  const top = Math.max(1, meters[0][1].power);
  return html`
    <div class="st-energy">
      <div class="st-energy-total"><span>${fmt(s.power, 0)}</span><small>W</small></div>
      <div class="st-energy-list" data-noswipe>
        ${meters.map(([id, r]) => html`
          <button key=${id} class="st-energy-item" onClick=${() => openSheet(Sheet, { w, id })}>
            <span class="st-energy-name">${r.name}</span><span>${fmt(r.power, 0)} W</span>
            <span class="st-bar"><span style=${{ width: `${(Math.max(0, r.power) / top) * 100}%` }} /></span>
          </button>`)}
      </div>
    </div>`;
}

function Activity() {
  return html`<${Feed} items=${state.value.smartthings_feed}
    empty=${{ icon: "bell", title: t("smartthings.nothing_yet"), hint: t("smartthings.activity_hint") }} />`;
}

registerWidget("smartthings.device", Tile);
registerWidget("smartthings.room", Room);
registerWidget("smartthings.climate", Climate);
registerWidget("smartthings.tv", Remote);
registerWidget("smartthings.appliance", Appliance);
registerWidget("smartthings.scenes", Scenes);
registerWidget("smartthings.mode", Mode);
registerWidget("smartthings.home", Home);
registerWidget("smartthings.energy", Energy);
registerWidget("smartthings.activity", Activity);
