import asyncio
import colorsys
import html
import re
import secrets
import time
from datetime import datetime
from urllib.parse import parse_qs, urlencode, urlsplit

import aiohttp
from aiohttp import web

from dashhub.api import Plugin, action, button, control, field, preset, slider

API = "https://api.smartthings.com/v1"
OAUTH = "https://api.smartthings.com/oauth"
SCOPES = "r:devices:* w:devices:* x:devices:* r:locations:* x:locations:* r:scenes:* x:scenes:*"
LOCAL = {"127.0.0.1", "::1"}
LIST_EVERY = 300
HEX = re.compile(r"#?([0-9a-f]{3}|[0-9a-f]{6})", re.I)
MODES = [["toggle", "smartthings.toggle"], ["on", "smartthings.turn_on"], ["off", "smartthings.turn_off"]]

CATEGORIES = {
    "Light": ("light", "lightbulb"), "Switch": ("switch", "power"), "SmartPlug": ("plug", "plug"), "Outlet": ("plug", "plug"),
    "Television": ("tv", "tv"), "Projector": ("tv", "tv"), "SetTop": ("tv", "tv"), "Speaker": ("speaker", "speaker"),
    "NetworkAudio": ("speaker", "speaker"), "Soundbar": ("speaker", "speaker"), "Thermostat": ("climate", "thermometer"),
    "AirConditioner": ("climate", "snowflake"), "Heater": ("climate", "fire"), "AirPurifier": ("fan", "windy"), "Fan": ("fan", "windy"),
    "Humidifier": ("fan", "drop"), "Dehumidifier": ("fan", "drop"), "SmartLock": ("lock", "lock"), "Blind": ("shade", "window"),
    "Curtain": ("shade", "window"), "GarageDoor": ("garage", "garage"), "Door": ("garage", "door"), "ContactSensor": ("sensor", "door"),
    "MotionSensor": ("sensor", "walk"), "PresenceSensor": ("sensor", "user"), "MobilePresence": ("sensor", "user"),
    "LeakSensor": ("sensor", "water"), "SmokeDetector": ("sensor", "fire"), "CoDetector": ("sensor", "alert"),
    "Thermometer": ("sensor", "thermometer"), "TempSensor": ("sensor", "thermometer"), "MultiFunctionalSensor": ("sensor", "eye"),
    "Washer": ("washer", "water"), "Dryer": ("dryer", "windy"), "Dishwasher": ("dishwasher", "water"), "Oven": ("oven", "fire"),
    "Range": ("oven", "fire"), "Microwave": ("oven", "fire"), "Refrigerator": ("fridge", "snowflake"), "RobotCleaner": ("vacuum", "bot"),
    "WaterValve": ("valve", "water"), "GasValve": ("valve", "fire"), "Siren": ("siren", "siren"), "Camera": ("camera", "video"),
    "Doorbell": ("sensor", "bell"), "Button": ("button", "power"), "RemoteController": ("button", "tv"), "Hub": ("hub", "home"),
}
GUESS = [("thermostatMode", "climate", "thermometer"), ("airConditionerMode", "climate", "snowflake"), ("lock", "lock", "lock"),
         ("windowShade", "shade", "window"), ("garageDoorControl", "garage", "garage"), ("doorControl", "garage", "door"),
         ("tvChannel", "tv", "tv"), ("washerOperatingState", "washer", "water"), ("dryerOperatingState", "dryer", "windy"),
         ("dishwasherOperatingState", "dishwasher", "water"), ("ovenOperatingState", "oven", "fire"),
         ("robotCleanerMovement", "vacuum", "bot"), ("valve", "valve", "water"), ("colorControl", "light", "lightbulb"),
         ("colorTemperature", "light", "lightbulb"), ("mediaPlayback", "speaker", "speaker"), ("audioVolume", "speaker", "speaker"),
         ("switchLevel", "light", "lightbulb"), ("powerMeter", "plug", "plug"), ("switch", "switch", "power"),
         ("contactSensor", "sensor", "door"), ("motionSensor", "sensor", "walk"), ("presenceSensor", "sensor", "user"),
         ("waterSensor", "sensor", "water"), ("smokeDetector", "sensor", "fire"), ("temperatureMeasurement", "sensor", "thermometer")]
APPLIANCES = ("washer", "dryer", "dishwasher", "oven")
MACHINES = ("washerOperatingState", "dryerOperatingState", "dishwasherOperatingState", "ovenOperatingState")
JOBS = {"washerOperatingState": "washerJobState", "dryerOperatingState": "dryerJobState",
        "dishwasherOperatingState": "dishwasherJobState", "ovenOperatingState": "ovenJobState"}
USED = {"switch", "switchLevel", "colorControl", "colorTemperature", "lock", "windowShade", "windowShadeLevel", "garageDoorControl",
        "doorControl", "valve", "mediaPlayback", "mediaTrackControl", "audioVolume", "audioMute", "tvChannel", "mediaInputSource",
        "samsungvd.mediaInputSource", "thermostatMode", "airConditionerMode", "thermostatFanMode", "airConditionerFanMode",
        "thermostatHeatingSetpoint", "thermostatCoolingSetpoint", "robotCleanerMovement", "alarm", "refresh", *MACHINES}
COMMANDS = [
    ("on", "switch", "on", ()), ("off", "switch", "off", ()),
    ("lock", "lock", "lock", ()), ("unlock", "lock", "unlock", ()),
    ("open", "windowShade", "open", ()), ("close", "windowShade", "close", ()), ("pause", "windowShade", "pause", ()),
    ("open", "garageDoorControl", "open", ()), ("close", "garageDoorControl", "close", ()),
    ("open", "doorControl", "open", ()), ("close", "doorControl", "close", ()),
    ("open", "valve", "open", ()), ("close", "valve", "close", ()),
    ("play", "mediaPlayback", "play", ()), ("pause", "mediaPlayback", "pause", ()), ("stop", "mediaPlayback", "stop", ()),
    ("next", "mediaTrackControl", "nextTrack", ()), ("previous", "mediaTrackControl", "previousTrack", ()),
    ("volume_up", "audioVolume", "volumeUp", ()), ("volume_down", "audioVolume", "volumeDown", ()),
    ("mute", "audioMute", "mute", ()), ("unmute", "audioMute", "unmute", ()),
    ("channel_up", "tvChannel", "channelUp", ()), ("channel_down", "tvChannel", "channelDown", ()),
    *[(name, cap, "setMachineState", (value,)) for cap in MACHINES[:3] for name, value in (("start", "run"), ("pause", "pause"), ("stop", "stop"))],
    ("start", "robotCleanerMovement", "setRobotCleanerMovement", ("cleaning",)),
    ("pause", "robotCleanerMovement", "setRobotCleanerMovement", ("pause",)),
    ("dock", "robotCleanerMovement", "setRobotCleanerMovement", ("homing",)),
    ("siren", "alarm", "siren", ()), ("strobe", "alarm", "strobe", ()), ("silence", "alarm", "off", ()),
    ("refresh", "refresh", "refresh", ()),
]
PATCH = {("switch", "on"): ("switch", "switch", "on"), ("switch", "off"): ("switch", "switch", "off"),
         ("lock", "lock"): ("lock", "lock", "locked"), ("lock", "unlock"): ("lock", "lock", "unlocked"),
         ("audioMute", "mute"): ("audioMute", "mute", "muted"), ("audioMute", "unmute"): ("audioMute", "mute", "unmuted"),
         ("mediaPlayback", "play"): ("mediaPlayback", "playbackStatus", "playing"),
         ("mediaPlayback", "pause"): ("mediaPlayback", "playbackStatus", "paused")}


class SmartThingsError(Exception):
    def __init__(self, problem, message):
        super().__init__(message)
        self.problem = problem


def number(value, digits=1):
    try:
        n = round(float(value), digits)
    except (TypeError, ValueError, OverflowError):
        return None
    if n != n or abs(n) == float("inf"):
        return None
    return int(n) if n == int(n) else n


def stamp(text):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def to_hex(hue, sat):
    if hue is None or sat is None:
        return None
    r, g, b = colorsys.hsv_to_rgb(float(hue) / 100, float(sat) / 100, 1)
    return "#%02x%02x%02x" % (round(r * 255), round(g * 255), round(b * 255))


def hue_sat(color):
    m = HEX.fullmatch(str(color or "").strip())
    if not m:
        return None
    h = m.group(1)
    h = "".join(c * 2 for c in h) if len(h) == 3 else h
    hue, sat, _ = colorsys.rgb_to_hsv(*(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)))
    return {"hue": round(hue * 100, 2), "saturation": round(sat * 100, 2)}


def status_of(item):
    """The device's status as {component: {capability: {attribute: {"value": …}}}}, whatever shape the list gave it in."""
    if isinstance(item.get("status"), dict):
        return item["status"].get("components") or item["status"]
    out = {}
    for comp in item.get("components") or []:
        if isinstance(comp.get("status"), dict):
            out[comp.get("id", "main")] = comp["status"]
        for cap in comp.get("capabilities") or []:
            if isinstance(cap, dict) and isinstance(cap.get("status"), dict):
                out.setdefault(comp.get("id", "main"), {})[cap.get("id")] = cap["status"]
    return out


def caps_of(item):
    main = next((c for c in item.get("components") or [] if c.get("id") == "main"), None) or {}
    return {c.get("id") if isinstance(c, dict) else c for c in main.get("capabilities") or []}


def kind_of(item, caps):
    main = next((c for c in item.get("components") or [] if c.get("id") == "main"), None) or {}
    for cat in main.get("categories") or []:
        if cat.get("name") in CATEGORIES:
            return CATEGORIES[cat["name"]]
    return next(((kind, icon) for cap, kind, icon in GUESS if cap in caps), ("other", "home"))


def build(item, st, online):
    caps = caps_of(item) | set(st.get("main") or {})
    kind, icon = kind_of(item, caps)

    def v(cap, attr, comp="main"):
        return (((st.get(comp) or {}).get(cap) or {}).get(attr) or {}).get("value")

    def unit(cap, attr):
        return (((st.get("main") or {}).get(cap) or {}).get(attr) or {}).get("unit")

    r = {"name": str(item.get("label") or item.get("name") or item.get("deviceId")), "kind": kind, "icon": icon,
         "room": item.get("roomId"), "online": online, "caps": sorted(caps & USED)}
    if "switch" in caps:
        r["on"] = v("switch", "switch") == "on"
    if "switchLevel" in caps and kind not in ("tv", "speaker"):
        r["level"] = None if v("switchLevel", "level") is None else round(float(v("switchLevel", "level")) / 100, 3)
    if "colorControl" in caps:
        r["color"] = to_hex(v("colorControl", "hue"), v("colorControl", "saturation")) or "#ffffff"
    if "colorTemperature" in caps:
        span = v("colorTemperature", "colorTemperatureRange") or {}
        r.update(kelvin=number(v("colorTemperature", "colorTemperature"), 0), min_k=number(span.get("minimum"), 0) or 2000,
                 max_k=number(span.get("maximum"), 0) or 6500)
    r["temp"], r["humidity"] = number(v("temperatureMeasurement", "temperature")), number(v("relativeHumidityMeasurement", "humidity"), 0)
    r["unit"] = "F" if unit("temperatureMeasurement", "temperature") == "F" else "C"
    if "thermostatHeatingSetpoint" in caps:
        r["heat"] = number(v("thermostatHeatingSetpoint", "heatingSetpoint"))
    if "thermostatCoolingSetpoint" in caps:
        r["cool"] = number(v("thermostatCoolingSetpoint", "coolingSetpoint"))
    if "airConditionerMode" in caps:
        r.update(mode=v("airConditionerMode", "airConditionerMode"), modes=v("airConditionerMode", "supportedAcModes") or [])
    elif "thermostatMode" in caps:
        r.update(mode=v("thermostatMode", "thermostatMode"), modes=v("thermostatMode", "supportedThermostatModes") or [])
    if "airConditionerFanMode" in caps:
        r.update(fan_mode=v("airConditionerFanMode", "fanMode"), fan_modes=v("airConditionerFanMode", "supportedAcFanModes") or [])
    elif "thermostatFanMode" in caps:
        r.update(fan_mode=v("thermostatFanMode", "thermostatFanMode"), fan_modes=v("thermostatFanMode", "supportedThermostatFanModes") or [])
    r["doing"] = v("thermostatOperatingState", "thermostatOperatingState")
    if kind == "climate":
        cooling = "airConditionerMode" in caps or r.get("mode") == "cool" or r.get("heat") is None
        r["target"] = r.get("cool") if cooling and r.get("cool") is not None else r.get("heat")
        r["setpoint"] = "cool" if cooling and r.get("cool") is not None else "heat"
        r["min"], r["max"] = (5, 35) if r["unit"] == "C" else (40, 95)
    if "lock" in caps:
        r["lock"] = v("lock", "lock")
    r["contact"] = v("contactSensor", "contact")
    for key, cap, attr, hit in (("motion", "motionSensor", "motion", "active"), ("presence", "presenceSensor", "presence", "present"),
                                ("water", "waterSensor", "water", "wet"), ("smoke", "smokeDetector", "smoke", "detected"),
                                ("co", "carbonMonoxideDetector", "carbonMonoxide", "detected")):
        if cap in caps:
            r[key] = v(cap, attr) == hit
    r["battery"], r["power"] = number(v("battery", "battery"), 0), number(v("powerMeter", "power"))
    r["energy"], r["lux"] = number(v("energyMeter", "energy"), 2), number(v("illuminanceMeasurement", "illuminance"), 0)
    if "windowShade" in caps:
        r["shade"] = v("windowShade", "windowShade")
        if "windowShadeLevel" in caps:
            r["level"] = None if v("windowShadeLevel", "shadeLevel") is None else round(float(v("windowShadeLevel", "shadeLevel")) / 100, 3)
    r["door"] = v("garageDoorControl", "door") or v("doorControl", "door")
    r["valve"] = v("valve", "valve")
    if "audioVolume" in caps:
        r["level"] = None if v("audioVolume", "volume") is None else round(float(v("audioVolume", "volume")) / 100, 3)
    if "audioMute" in caps:
        r["muted"] = v("audioMute", "mute") == "muted"
    r["playback"] = v("mediaPlayback", "playbackStatus")
    if "samsungvd.mediaInputSource" in caps:
        r["input"] = v("samsungvd.mediaInputSource", "inputSource")
        r["inputs"] = [{"id": s.get("id"), "name": s.get("name") or s.get("id")}
                       for s in v("samsungvd.mediaInputSource", "supportedInputSourcesMap") or [] if isinstance(s, dict)][:20]
    elif "mediaInputSource" in caps:
        r["input"] = v("mediaInputSource", "inputSource")
        r["inputs"] = [{"id": s, "name": s} for s in v("mediaInputSource", "supportedInputSources") or []][:20]
    r["channel"], r["channel_name"] = v("tvChannel", "tvChannel"), v("tvChannel", "tvChannelName")
    track = v("audioTrackData", "audioTrackData") or {}
    if isinstance(track, dict):
        r["title"], r["artist"] = track.get("title"), track.get("artist")
    machine = next((c for c in MACHINES if c in caps), None) or ("samsungce.washerOperatingState" if "samsungce.washerOperatingState" in caps else None)
    if machine:
        r["machine"] = v(machine, "machineState") or v(machine, "operatingState")
        r["job"] = v(machine, JOBS.get(machine, "washerJobState"))
        done = stamp(v(machine, "completionTime"))
        r["ends"] = done if r["machine"] == "run" and done and done > time.time() else None
        r["progress"] = number(v(machine, "progress"), 0)
    if "robotCleanerMovement" in caps:
        r["movement"] = v("robotCleanerMovement", "robotCleanerMovement")
    if "alarm" in caps:
        r["alarm"] = v("alarm", "alarm")
    zones = {comp: number(((caps_.get("temperatureMeasurement") or {}).get("temperature") or {}).get("value"))
             for comp, caps_ in st.items() if comp != "main" and isinstance(caps_, dict)}
    if any(n is not None for n in zones.values()):
        r["zones"] = {k: n for k, n in zones.items() if n is not None}
    return {k: val for k, val in r.items() if val is not None}


def devices_field(key, label, kinds=None, caps=None, **extra):
    query = "&".join(q for q in (kinds and "k=" + ",".join(kinds), caps and "c=" + ",".join(caps)) if q)
    return field(key, label, kind="remote", url="/p/smartthings/devices" + (f"?{query}" if query else ""), **extra)


DEVICE = devices_field("device", "smartthings.device")
TOGGLES = ("light", "switch", "plug", "fan", "tv", "speaker", "siren")
LEVELS = ("switchLevel", "windowShadeLevel", "audioVolume")
CLIMATE = ("climate",)


class SmartThings(Plugin):
    id = "smartthings"
    opt_in = True
    always = True
    interval = 10
    private_storage = True
    name = "smartthings.name"
    description = "smartthings.description"
    icon = "home"
    settings = [
        field("token", "smartthings.token", kind="secret", help="smartthings.token_help"),
        field("client_id", "smartthings.client_id", help="smartthings.client_id_help", advanced=True),
        field("client_secret", "smartthings.client_secret", kind="secret", advanced=True),
        field("redirect", "smartthings.redirect", default="https://httpbin.org/get", help="smartthings.redirect_help", advanced=True),
        field("location", "smartthings.location", kind="remote", url="/p/smartthings/locations", help="smartthings.location_help"),
        field("alerts", "smartthings.alerts", kind="bool", default=True, help="smartthings.alerts_help"),
    ]
    widgets = [
        dict(type="smartthings.device", label="smartthings.device_tile", icon="home", w=2, h=2, fields=[
            DEVICE, field("name", "smartthings.name_shown"), field("icon", "smartthings.icon", kind="icon"),
            field("tap", "smartthings.on_tap", kind="select", default="auto", choices=[
                ["auto", "smartthings.the_usual"], ["toggle", "smartthings.toggle"], ["sheet", "smartthings.open_the_controls"],
                ["none", "smartthings.nothing"]]),
        ]),
        dict(type="smartthings.room", label="smartthings.room", icon="sofa", w=4, h=4, fields=[
            field("room", "smartthings.room", kind="remote", url="/p/smartthings/rooms"), field("name", "smartthings.name_shown"),
            devices_field("devices", "smartthings.devices_shown", multi=True, help="smartthings.devices_shown_help"),
        ]),
        dict(type="smartthings.climate", label="smartthings.climate", icon="thermometer", w=4, h=2, fields=[
            devices_field("device", "smartthings.thermostat", CLIMATE), field("name", "smartthings.name_shown"),
        ]),
        dict(type="smartthings.tv", label="smartthings.tv_remote", icon="tv", w=4, h=6, fields=[
            devices_field("device", "smartthings.tv", caps=("audioVolume", "tvChannel", "mediaPlayback")), field("name", "smartthings.name_shown"),
        ]),
        dict(type="smartthings.appliance", label="smartthings.appliance", icon="water", w=4, h=2, fields=[
            devices_field("device", "smartthings.appliance", (*APPLIANCES, "fridge", "vacuum")), field("name", "smartthings.name_shown"),
        ]),
        dict(type="smartthings.scenes", label="smartthings.scenes", icon="star", w=4, h=4, fields=[
            field("scenes", "smartthings.scenes_shown", kind="remote", url="/p/smartthings/scenes", multi=True, help="smartthings.scenes_shown_help"),
        ]),
        dict(type="smartthings.mode", label="smartthings.home_mode", icon="home", w=4, h=2, fields=[]),
        dict(type="smartthings.home", label="smartthings.home_status", icon="shield", w=4, h=4, fields=[
            field("battery", "smartthings.low_battery_below", kind="range", default=20, min=5, max=50, step=5, plus="smartthings.percent"),
        ]),
        dict(type="smartthings.energy", label="smartthings.energy", icon="bolt", w=4, h=4, fields=[]),
        dict(type="smartthings.activity", label="smartthings.activity", icon="bell", w=4, h=4, fields=[]),
    ]
    presets = [
        button("smartthings.switch", "power", "smartthings.device", mode="toggle"),
        slider("smartthings.level", "sliders", "smartthings.level"),
        button("smartthings.scene", "star", "smartthings.scene"),
        button("smartthings.all_lights_off", "lightbulb", "smartthings.room_lights", mode="off"),
        preset("smartthings.lights_on", "lightbulb", "value", text="{smartthings.lights_on}", label="smartthings.lights_on", icon="lightbulb"),
        preset("smartthings.open_now", "door", "value", text="{smartthings.open}", label="smartthings.open_now", icon="door"),
        preset("smartthings.power_now", "bolt", "value", text="{smartthings.power} W", label="smartthings.power_now", icon="bolt"),
    ]

    async def start(self):
        self.oauth = await self.storage.get("oauth")
        self.pending = set()
        self.lock = asyncio.Lock()
        self.until = 0.0
        self.problem, self.message = "connecting", None
        self.items, self.statuses, self.health = {}, {}, {}
        self.locations, self.rooms, self.scenes, self.modes = {}, {}, [], []
        self.mode, self.home, self.wanted = None, None, []
        self.listed = 0.0
        self.records = {}
        self.jobs = set()
        self._publish()

    async def stop(self):
        for job in self.jobs:
            job.cancel()

    async def configure(self):
        self.listed = 0.0
        self.refresh()

    def status(self):
        if self.problem in ("ready", "connecting"):
            return None
        return self.message

    # Auth

    def _local(self, name):
        return f"http://127.0.0.1:{self.host.settings['port']}/p/smartthings/{name}"

    def _oauth_ready(self):
        return bool(self.config.get("client_id") and self.config.get("client_secret"))

    def _error(self, problem, **values):
        keys = {"setup": "smartthings.paste_a_token", "signed_out": "smartthings.sign_in_at", "token": "smartthings.token_refused",
                "scope": "smartthings.missing_permission", "offline": "smartthings.isnt_answering", "rate": "smartthings.slow_down",
                "refused": "smartthings.refused", "missing": "smartthings.not_found"}
        return SmartThingsError(problem, self.t(keys[problem], login=self._local("login"), **values))

    def _basic(self):
        return aiohttp.BasicAuth(str(self.config["client_id"]), str(self.config["client_secret"]))

    async def _grant(self, **form):
        try:
            async with self.http.post(OAUTH + "/token", data={**form, "client_id": self.config["client_id"]}, auth=self._basic()) as r:
                status, body = r.status, await r.json(content_type=None)
        except (aiohttp.ClientError, asyncio.TimeoutError, ValueError):
            raise self._error("offline") from None
        if status != 200 or not isinstance(body, dict) or "access_token" not in body:
            if form["grant_type"] == "refresh_token":
                self.oauth = None
                await self.storage.delete("oauth")
                raise self._error("signed_out")
            raise self._error("refused", code=status)
        self.oauth = {"access": body["access_token"], "refresh": body.get("refresh_token") or (self.oauth or {}).get("refresh"),
                      "expires": time.time() + int(body.get("expires_in") or 86400)}
        await self.storage.set("oauth", self.oauth)

    async def _token(self, failed=None):
        if self.config.get("token") and not self.oauth:
            return str(self.config["token"]).strip()
        if not self._oauth_ready():
            raise self._error("setup")
        async with self.lock:
            if not self.oauth:
                raise self._error("signed_out")
            if self.oauth["access"] == failed or self.oauth["expires"] < time.time() + 300:
                await self._grant(grant_type="refresh_token", refresh_token=self.oauth["refresh"])
            return self.oauth["access"]

    def _page(self, body, status=200):
        return web.Response(text='<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
                                 '<title>DashHub · SmartThings</title><body style="font:16px/1.5 system-ui;max-width:640px;margin:40px auto;padding:0 16px">'
                                 + body, content_type="text/html", status=status)

    async def _login(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        if not self._oauth_ready():
            return self._page(f"<p>{html.escape(self.t('smartthings.oauth_needs_app'))}</p>", 400)
        state = secrets.token_urlsafe(16)
        self.pending = {state}
        link = OAUTH + "/authorize?" + urlencode({"client_id": self.config["client_id"], "response_type": "code",
                                                  "redirect_uri": self._redirect(), "scope": SCOPES, "state": state})
        return self._page(
            f"<h1>SmartThings</h1><p>{html.escape(self.t('smartthings.login_step_1'))}</p>"
            f'<p><a href="{html.escape(link)}" target="_blank" rel="noopener" style="font-size:18px">{html.escape(self.t("smartthings.sign_in"))}</a></p>'
            f"<p>{html.escape(self.t('smartthings.login_step_2'))}</p>"
            f'<form method="post" action="code"><input name="url" style="width:100%;font:inherit;padding:8px" autocomplete="off" '
            f'placeholder="https://httpbin.org/get?code=…"><p><button style="font:inherit;padding:8px 18px">'
            f"{html.escape(self.t('smartthings.finish'))}</button></p></form>")

    def _redirect(self):
        return str(self.config.get("redirect") or "").strip() or self._local("callback")

    async def _finish(self, code, state):
        if not code:
            return self._page(f"<p>{html.escape(self.t('smartthings.no_code'))}</p>", 400)
        if state is not None and state not in self.pending:
            return self._page(f"<p>{html.escape(self.t('smartthings.sign_in_expired'))}</p>", 400)
        try:
            await self._grant(grant_type="authorization_code", code=code, redirect_uri=self._redirect())
        except SmartThingsError as e:
            return self._page(f"<p>{html.escape(str(e))}</p>", 400)
        self.pending = set()
        self.listed = 0.0
        self.refresh()
        return self._page(f"<p>{html.escape(self.t('smartthings.signed_in_close_tab'))}</p>")

    async def _code(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        text = str((await req.post()).get("url") or "").strip()
        query = parse_qs(urlsplit(text).query)
        code, state = (query.get("code") or [None])[0], (query.get("state") or [None])[0]
        if not code:
            found, said = re.search(r'"code"\s*:\s*"([^"]+)"', text), re.search(r'"state"\s*:\s*"([^"]+)"', text)
            code, state = (found.group(1) if found else None), (said.group(1) if said else None)
        if not code and re.fullmatch(r"[\w-]{4,64}", text):
            code = text
        return await self._finish(code, state)

    async def _callback(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        return await self._finish(req.query.get("code"), req.query.get("state", ""))

    async def _logout(self, req):
        if req.remote not in LOCAL:
            raise web.HTTPForbidden()
        self.oauth = None
        await self.storage.delete("oauth")
        self.refresh()
        return self._page(f"<p>{html.escape(self.t('smartthings.signed_out_close_tab'))}</p>")

    # API

    async def call(self, method, path, **kw):
        if time.monotonic() < self.until:
            raise self._error("rate")
        token = None
        for _ in range(2):
            token = await self._token(token)
            try:
                async with self.http.request(method, path if path.startswith("http") else API + path,
                                             headers={"Authorization": f"Bearer {token}"}, **kw) as r:
                    status, wait = r.status, r.headers.get("Retry-After", "")
                    try:
                        body = await r.json(content_type=None)
                    except ValueError:
                        body = None
            except (aiohttp.ClientError, asyncio.TimeoutError):
                raise self._error("offline") from None
            if status != 401 or not self.oauth:
                break
        if status == 401:
            raise self._error("signed_out" if self.oauth else "token")
        if status == 403:
            raise self._error("scope")
        if status == 429:
            self.until = time.monotonic() + (int(wait) if wait.isdigit() else 10)
            raise self._error("rate")
        if status == 404:
            raise self._error("missing")
        if status >= 400:
            raise self._error("refused", code=status)
        return body

    async def _all(self, path, **params):
        items, url = [], path
        for _ in range(20):
            body = await self.call("GET", url, params=params if url == path else None) or {}
            items += body.get("items") or []
            url = ((body.get("_links") or {}).get("next") or {}).get("href")
            if not url:
                break
        return items

    async def _list(self):
        chosen = self.config.get("location")
        chosen = chosen.get("value") if isinstance(chosen, dict) else chosen
        self.locations = {loc["locationId"]: str(loc.get("name") or loc["locationId"]) for loc in await self._all("/locations")
                          if loc.get("locationId")}
        wanted = [chosen] if chosen in self.locations else list(self.locations)
        self.home = wanted[0] if wanted else None
        rooms, scenes = {}, []
        for loc in wanted:
            for room in await self._all(f"/locations/{loc}/rooms"):
                rooms[room["roomId"]] = {"name": str(room.get("name") or ""), "location": loc}
            scenes += [{"id": s["sceneId"], "name": str(s.get("sceneName") or ""), "icon": s.get("sceneIcon"), "color": s.get("sceneColor")}
                       for s in await self._all("/scenes", locationId=loc) if s.get("sceneId")]
        self.rooms, self.scenes = rooms, scenes
        self.modes = [{"id": m["id"], "name": str(m.get("label") or m.get("name") or m["id"])}
                      for m in (await self._all(f"/locations/{self.home}/modes") if self.home else []) if m.get("id")]
        self.wanted = wanted
        self.listed = time.monotonic()

    async def poll(self):
        try:
            if time.monotonic() - self.listed > LIST_EVERY:
                await self._list()
            items = []
            for loc in self.wanted:
                items += await self._all("/devices", locationId=loc, includeStatus="true", includeHealth="true")
            found = {i["deviceId"]: i for i in items if i.get("deviceId")}
            missing = []
            for did, item in found.items():
                st = status_of(item)
                if st:
                    self.statuses[did] = st
                else:
                    missing.append(did)
                self.health[did] = ((item.get("healthState") or {}).get("state") or "ONLINE") != "OFFLINE"
            for chunk in [missing[i:i + 6] for i in range(0, len(missing), 6)]:
                for did, st in zip(chunk, await asyncio.gather(*(self.call("GET", f"/devices/{d}/status") for d in chunk))):
                    self.statuses[did] = (st or {}).get("components") or {}
            self.items = found
            if self.home:
                current = await self.call("GET", f"/locations/{self.home}/modes/current") or {}
                self.mode = current.get("id")
            self.problem, self.message = "ready", None
        except SmartThingsError as e:
            self.problem, self.message = e.problem, str(e)
        self._publish()

    def _publish(self):
        ready = self.problem == "ready"
        old = self.records
        self.records = {did: build(item, self.statuses.get(did) or {}, self.health.get(did, True)) for did, item in self.items.items()} if ready else {}
        if ready and old:
            self._alerts(old, self.records)
        recs = self.records.values()
        rooms = {rid: {**room, "devices": sorted((d for d, r in self.records.items() if r.get("room") == rid),
                                                 key=lambda d: (self.records[d]["kind"] != "light", self.records[d]["name"]))}
                 for rid, room in self.rooms.items()}
        self.publish({
            "connected": ready, "status": self.problem,
            "mode": self.mode if ready else None, "mode_name": next((m["name"] for m in self.modes if m["id"] == self.mode), None) if ready else None,
            "modes": self.modes if ready else [], "location": self.locations.get(self.home),
            "lights_on": sum(1 for r in recs if r["kind"] == "light" and r.get("on")) if ready else None,
            "open": sum(1 for r in recs if r.get("contact") == "open" or r.get("door") in ("open", "opening")) if ready else None,
            "unlocked": sum(1 for r in recs if r.get("lock") == "unlocked") if ready else None,
            "leaks": sum(1 for r in recs if r.get("water") or r.get("smoke") or r.get("co")) if ready else None,
            "offline": sum(1 for r in recs if not r["online"]) if ready else None,
            "power": number(sum(r.get("power") or 0 for r in recs), 0) if ready else None,
        })
        self.publish(self.records, part="devices")
        self.publish(rooms if ready else {}, part="rooms")
        self.publish(self.scenes if ready else [], part="scenes")

    def _alerts(self, old, new):
        for did, r in new.items():
            was = old.get(did)
            if not was:
                continue
            name = r["name"]
            if r.get("contact") == "open" and was.get("contact") == "closed":
                self._say("door", self.t("smartthings.opened", name=name))
            if r.get("door") == "open" and was.get("door") == "closed":
                self._say("garage", self.t("smartthings.opened", name=name))
            if r.get("lock") == "unlocked" and was.get("lock") == "locked":
                self._say("lock-open", self.t("smartthings.unlocked", name=name), banner=False)
            for key, icon, text in (("water", "water", "smartthings.leak"), ("smoke", "fire", "smartthings.smoke"), ("co", "alert", "smartthings.co")):
                if r.get(key) and not was.get(key):
                    self._say(icon, self.t(text, name=name), sticky=True)
            if r["kind"] in APPLIANCES and was.get("machine") == "run" and r.get("machine") in ("stop", "ready", "finished"):
                self._say("check", self.t("smartthings.is_done", name=name))
            if r.get("presence") is not None and was.get("presence") is not None and r["presence"] != was["presence"]:
                self._say("user", self.t("smartthings.arrived" if r["presence"] else "smartthings.left", name=name), banner=False)

    def _say(self, icon, title, banner=True, sticky=False):
        loud = banner and self.config.get("alerts", True)
        self.record(icon, title, banner=False)
        if loud:
            self.notify(title, sticky=sticky)

    # Routes

    def routes(self):
        return [("GET", "login", self._login), ("POST", "code", self._code), ("GET", "callback", self._callback),
                ("GET", "logout", self._logout), ("GET", "devices", self._devices), ("GET", "rooms", self._rooms),
                ("GET", "scenes", self._scenes), ("GET", "modes", self._modes), ("GET", "locations", self._locations),
                ("GET", "commands", self._commands), ("GET", "inputs", self._inputs), ("GET", "climate_modes", self._climate_modes)]

    async def _devices(self, req):
        kinds = [k for k in req.query.get("k", "").split(",") if k]
        caps = [c for c in req.query.get("c", "").split(",") if c]
        rows = sorted(((r["kind"], r["name"], did) for did, r in self.records.items()
                       if (not kinds or r["kind"] in kinds) and (not caps or set(caps) & set(r["caps"]))), key=lambda x: (x[0], x[1].lower()))
        return web.json_response([{"value": did, "label": name, "icon": self.records[did]["icon"],
                                   "group": self.t(f"smartthings.k_{kind}")} for kind, name, did in rows])

    async def _rooms(self, _):
        return web.json_response([{"value": rid, "label": room["name"], "icon": "sofa", "group": self.locations.get(room["location"])}
                                  for rid, room in sorted(self.rooms.items(), key=lambda x: x[1]["name"].lower())])

    async def _scenes(self, _):
        return web.json_response([{"value": s["id"], "label": s["name"], "icon": "star"} for s in self.scenes])

    async def _modes(self, _):
        return web.json_response([{"value": m["id"], "label": m["name"], "icon": "home"} for m in self.modes])

    async def _locations(self, _):
        if not self.locations:
            try:
                await self._list()
            except SmartThingsError:
                pass
        return web.json_response([{"value": lid, "label": name, "icon": "home"} for lid, name in self.locations.items()])

    async def _commands(self, req):
        caps = set((self.records.get(req.query.get("device", "")) or {}).get("caps") or [])
        seen = []
        for name, cap, _, _ in COMMANDS:
            if cap in caps and name not in seen:
                seen.append(name)
        return web.json_response([{"value": n, "label": self.t(f"smartthings.c_{n}")} for n in seen])

    async def _inputs(self, req):
        r = self.records.get(req.query.get("device", "")) or {}
        return web.json_response([{"value": s["id"], "label": s["name"]} for s in r.get("inputs") or []])

    async def _climate_modes(self, req):
        r = self.records.get(req.query.get("device", "")) or {}
        return web.json_response([{"value": m, "label": self.t(f"smartthings.m_{m}") if self._known(m) else m} for m in r.get("modes") or []])

    def _known(self, mode):
        return self.t(f"smartthings.m_{mode}") != f"smartthings.m_{mode}"

    # Commands

    def _need(self, device, pick="smartthings.pick_a_device"):
        if not device:
            raise ValueError(self.t(pick))
        if self.problem != "ready":
            raise RuntimeError(self.message or self.t("smartthings.isnt_connected"))
        r = self.records.get(device)
        if r is None:
            raise ValueError(self.t("smartthings.unknown_device"))
        return r

    def _cant(self, r):
        return ValueError(self.t("smartthings.cant_do_that", name=r["name"]))

    async def _send(self, device, cap, command, args=(), patch=None):
        await self.call("POST", f"/devices/{device}/commands",
                        json={"commands": [{"component": "main", "capability": cap, "command": command, "arguments": list(args)}]})
        if patch:
            pcap, attr, value = patch
            self.statuses.setdefault(device, {}).setdefault("main", {}).setdefault(pcap, {})[attr] = {"value": value}
        elif (cap, command) in PATCH:
            pcap, attr, value = PATCH[(cap, command)]
            self.statuses.setdefault(device, {}).setdefault("main", {}).setdefault(pcap, {})[attr] = {"value": value}
        self._publish()
        self._later()

    def _later(self):
        async def again():
            await asyncio.sleep(2.5)
            self.refresh()
        task = asyncio.create_task(again())
        self.jobs.add(task)
        task.add_done_callback(self.jobs.discard)

    @action("device", "smartthings.switch_a_device", icon="power", active="smartthings_devices.{device}.on", fields=[
        devices_field("device", "smartthings.device", caps=("switch", "lock", "windowShade", "garageDoorControl", "doorControl", "valve")),
        field("mode", "smartthings.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def device(self, device="", mode="toggle"):
        r = self._need(device)
        caps = set(r["caps"])
        if "switch" in caps:
            on = mode == "on" or (mode == "toggle" and not r.get("on"))
            return await self._send(device, "switch", "on" if on else "off")
        for cap, state, yes, no, opened in (("lock", "lock", "lock", "unlock", "locked"), ("windowShade", "shade", "open", "close", "open"),
                                            ("garageDoorControl", "door", "open", "close", "open"), ("doorControl", "door", "open", "close", "open"),
                                            ("valve", "valve", "open", "close", "open")):
            if cap in caps:
                on = mode == "on" or (mode == "toggle" and r.get(state) != opened)
                return await self._send(device, cap, yes if on else no)
        raise self._cant(r)

    @action("command", "smartthings.device_command", icon="bolt", fields=[
        devices_field("device", "smartthings.device"),
        field("command", "smartthings.command", kind="remote", url="/p/smartthings/commands?device={device}"),
    ])
    async def command(self, device="", command=""):
        r = self._need(device)
        if not command:
            raise ValueError(self.t("smartthings.pick_a_command"))
        match = next(((cap, cmd, args) for name, cap, cmd, args in COMMANDS if name == command and cap in r["caps"]), None)
        if match is None:
            raise self._cant(r)
        await self._send(device, *match)

    async def _level(self, device, ratio):
        r = self._need(device)
        caps, pct = set(r["caps"]), round(max(0.0, min(1.0, float(ratio))) * 100)
        if "audioVolume" in caps:
            return await self._send(device, "audioVolume", "setVolume", (pct,), ("audioVolume", "volume", pct))
        if "windowShadeLevel" in caps:
            return await self._send(device, "windowShadeLevel", "setShadeLevel", (pct,), ("windowShadeLevel", "shadeLevel", pct))
        if "switchLevel" in caps:
            if not pct and "switch" in caps:
                return await self._send(device, "switch", "off")
            await self._send(device, "switchLevel", "setLevel", (pct,), ("switchLevel", "level", pct))
            if "switch" in caps and not r.get("on"):
                self.statuses[device]["main"].setdefault("switch", {})["switch"] = {"value": "on"}
                self._publish()
            return
        raise self._cant(r)

    @control("level", "smartthings.level_of_a_device", icon="sliders", value="smartthings_devices.{device}.level",
             muted="smartthings_devices.{device}.muted", tap="smartthings.device", fields=[devices_field("device", "smartthings.device", caps=LEVELS)])
    async def level(self, value=0, device=""):
        await self._level(device, value)

    @action("set_level", "smartthings.set_a_level", icon="sliders", fields=[
        devices_field("device", "smartthings.device", caps=LEVELS),
        field("percent", "smartthings.level", kind="range", default=50, min=0, max=100, step=5, plus="smartthings.percent"),
    ])
    async def set_level(self, device="", percent=50):
        await self._level(device, float(percent) / 100)

    @action("color", "smartthings.light_color", icon="lightbulb", fields=[
        devices_field("device", "smartthings.light", caps=("colorControl", "colorTemperature")),
        field("kind", "smartthings.color_or_white", kind="select", default="color",
              choices=[["color", "smartthings.a_color"], ["white", "smartthings.white"]]),
        field("color", "smartthings.color", kind="bgcolor", default="#ff8a3d"),
        field("kelvin", "smartthings.white_temperature", kind="range", default=4000, min=2000, max=6500, step=100, plus="smartthings.kelvin"),
    ])
    async def color(self, device="", kind="color", color="#ff8a3d", kelvin=4000):
        r = self._need(device, "smartthings.pick_a_light")
        if kind == "white":
            if "colorTemperature" not in r["caps"]:
                raise ValueError(self.t("smartthings.no_white_temperature"))
            k = int(max(r.get("min_k", 2000), min(r.get("max_k", 6500), int(kelvin))))
            return await self._send(device, "colorTemperature", "setColorTemperature", (k,), ("colorTemperature", "colorTemperature", k))
        if "colorControl" not in r["caps"]:
            raise ValueError(self.t("smartthings.no_color"))
        value = hue_sat(color)
        if value is None:
            raise ValueError(self.t("smartthings.pick_a_color"))
        await self._send(device, "colorControl", "setColor", (value,))
        main = self.statuses[device].setdefault("main", {}).setdefault("colorControl", {})
        main["hue"], main["saturation"] = {"value": value["hue"]}, {"value": value["saturation"]}
        self._publish()

    @action("climate", "smartthings.set_a_temperature", icon="thermometer", fields=[
        devices_field("device", "smartthings.thermostat", CLIMATE),
        field("kind", "smartthings.how", kind="select", default="set", choices=[["set", "smartthings.set_to"], ["step", "smartthings.change_by"]]),
        field("value", "smartthings.degrees", kind="number", default=21, help="smartthings.degrees_help"),
    ])
    async def climate(self, device="", kind="set", value=21):
        r = self._need(device, "smartthings.pick_a_thermostat")
        if r.get("setpoint") is None or (r.get("heat") is None and r.get("cool") is None):
            raise self._cant(r)
        wanted = number(value)
        if wanted is None:
            raise ValueError(self.t("smartthings.write_a_temperature"))
        if kind == "step":
            wanted = (r.get("target") or 0) + wanted
        wanted = number(max(r["min"], min(r["max"], wanted)))
        cap, cmd, attr = (("thermostatCoolingSetpoint", "setCoolingSetpoint", "coolingSetpoint") if r["setpoint"] == "cool"
                          else ("thermostatHeatingSetpoint", "setHeatingSetpoint", "heatingSetpoint"))
        await self._send(device, cap, cmd, (wanted,), (cap, attr, wanted))

    @action("climate_mode", "smartthings.set_a_mode", icon="thermometer", fields=[
        devices_field("device", "smartthings.thermostat", CLIMATE),
        field("mode", "smartthings.mode", kind="remote", url="/p/smartthings/climate_modes?device={device}"),
    ])
    async def climate_mode(self, device="", mode=""):
        r = self._need(device, "smartthings.pick_a_thermostat")
        if mode not in (r.get("modes") or []):
            raise ValueError(self.t("smartthings.no_such_option", name=r["name"], option=mode or "?"))
        if "airConditionerMode" in r["caps"]:
            await self._send(device, "airConditionerMode", "setAirConditionerMode", (mode,), ("airConditionerMode", "airConditionerMode", mode))
        else:
            await self._send(device, "thermostatMode", "setThermostatMode", (mode,), ("thermostatMode", "thermostatMode", mode))

    @action("fan_mode", "smartthings.set_the_fan", icon="windy", hidden=True, fields=[DEVICE, field("mode", "smartthings.mode")])
    async def fan_mode(self, device="", mode=""):
        r = self._need(device)
        if mode not in (r.get("fan_modes") or []):
            raise ValueError(self.t("smartthings.no_such_option", name=r["name"], option=mode or "?"))
        if "airConditionerFanMode" in r["caps"]:
            await self._send(device, "airConditionerFanMode", "setFanMode", (mode,), ("airConditionerFanMode", "fanMode", mode))
        else:
            await self._send(device, "thermostatFanMode", "setThermostatFanMode", (mode,), ("thermostatFanMode", "thermostatFanMode", mode))

    @action("input", "smartthings.change_the_input", icon="tv", fields=[
        devices_field("device", "smartthings.tv", caps=("mediaInputSource", "samsungvd.mediaInputSource")),
        field("source", "smartthings.input", kind="remote", url="/p/smartthings/inputs?device={device}"),
    ])
    async def input(self, device="", source=""):
        r = self._need(device)
        if source not in [s["id"] for s in r.get("inputs") or []]:
            raise ValueError(self.t("smartthings.no_such_option", name=r["name"], option=source or "?"))
        cap = "samsungvd.mediaInputSource" if "samsungvd.mediaInputSource" in r["caps"] else "mediaInputSource"
        await self._send(device, cap, "setInputSource", (source,), (cap, "inputSource", source))

    @action("channel", "smartthings.go_to_a_channel", icon="tv", fields=[
        devices_field("device", "smartthings.tv", caps=("tvChannel",)),
        field("channel", "smartthings.channel"),
    ])
    async def channel(self, device="", channel=""):
        r = self._need(device)
        if "tvChannel" not in r["caps"]:
            raise self._cant(r)
        if not str(channel).strip():
            raise ValueError(self.t("smartthings.write_a_channel"))
        await self._send(device, "tvChannel", "setTvChannel", (str(channel).strip(),), ("tvChannel", "tvChannel", str(channel).strip()))

    @action("scene", "smartthings.run_a_scene", icon="star", fields=[
        field("scene", "smartthings.scene", kind="remote", url="/p/smartthings/scenes"),
    ])
    async def scene(self, scene=""):
        if not scene or not re.fullmatch(r"[0-9A-Za-z-]+", str(scene)):
            raise ValueError(self.t("smartthings.pick_a_scene"))
        await self.call("POST", f"/scenes/{scene}/execute")
        name = next((s["name"] for s in self.scenes if s["id"] == scene), "")
        self.record("star", self.t("smartthings.scene_ran", name=name or "?"), banner=False)
        self._later()

    @action("mode", "smartthings.change_the_home_mode", icon="home", active="smartthings.mode", fields=[
        field("mode", "smartthings.home_mode", kind="remote", url="/p/smartthings/modes"),
    ])
    async def mode_action(self, mode=""):
        if mode not in [m["id"] for m in self.modes]:
            raise ValueError(self.t("smartthings.pick_a_mode"))
        await self.call("PUT", f"/locations/{self.home}/modes/current", json={"modeId": mode})
        self.mode = mode
        self._publish()

    @action("room_lights", "smartthings.lights_of_a_room", icon="lightbulb", fields=[
        field("room", "smartthings.room", kind="remote", url="/p/smartthings/rooms", help="smartthings.room_lights_help"),
        field("mode", "smartthings.what_to_do", kind="select", default="toggle", choices=MODES),
    ])
    async def room_lights(self, room="", mode="toggle"):
        if self.problem != "ready":
            raise RuntimeError(self.message or self.t("smartthings.isnt_connected"))
        found = [d for d, r in self.records.items() if r["kind"] == "light" and "switch" in r["caps"] and (not room or r.get("room") == room)]
        if not found:
            raise ValueError(self.t("smartthings.no_lights_there"))
        on = mode == "on" or (mode == "toggle" and not any(self.records[d].get("on") for d in found))
        results = await asyncio.gather(*(self._send(d, "switch", "on" if on else "off") for d in found), return_exceptions=True)
        failed = [self.records[d]["name"] for d, res in zip(found, results) if isinstance(res, Exception)]
        if failed:
            return {"errors": [self.t("smartthings.didnt_answer", names=", ".join(failed))]}
