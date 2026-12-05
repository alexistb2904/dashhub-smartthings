import asyncio
import importlib.util
import json
import os
import sys
import tempfile
from pathlib import Path

import aiohttp
from aiohttp import web

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(os.environ.get("DASHHUB_SRC", HERE.parents[1] / "DashHub")) / "server"))
os.environ["DASHHUB_DATA"] = tempfile.mkdtemp()
spec = importlib.util.spec_from_file_location("st_plugin", HERE / "plugin.py")
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)

PAT = "pat-secret-123"
LOC, ROOM = "loc-1", "room-1"


def cap(*names):
    return [{"id": n, "version": 1} for n in names]


def dev(did, label, category, caps, status, room=ROOM, health="ONLINE"):
    return {"deviceId": did, "label": label, "roomId": room, "locationId": LOC, "healthState": {"state": health},
            "components": [{"id": "main", "capabilities": cap(*caps), "categories": [{"name": category}], "status": status}]}


class Fake:
    def __init__(self):
        self.commands, self.modes_put, self.scenes_run, self.auth = [], [], [], f"Bearer {PAT}"
        self.lamp = {"switch": {"switch": {"value": "off"}}, "switchLevel": {"level": {"value": 40}},
                     "colorControl": {"hue": {"value": 0}, "saturation": {"value": 100}},
                     "colorTemperature": {"colorTemperature": {"value": 2700}}}
        self.door = {"contactSensor": {"contact": {"value": "closed"}}, "battery": {"battery": {"value": 12}},
                     "temperatureMeasurement": {"temperature": {"value": 21.46, "unit": "C"}}}

    def devices(self):
        return [
            dev("lamp", "Lamp", "Light", ["switch", "switchLevel", "colorControl", "colorTemperature", "refresh"], self.lamp),
            dev("door", "Front door", "ContactSensor", ["contactSensor", "battery", "temperatureMeasurement"], self.door),
            dev("ac", "Living AC", "AirConditioner", ["switch", "airConditionerMode", "thermostatCoolingSetpoint", "temperatureMeasurement",
                                                      "airConditionerFanMode"],
                {"switch": {"switch": {"value": "on"}}, "airConditionerMode": {"airConditionerMode": {"value": "cool"},
                                                                               "supportedAcModes": {"value": ["cool", "dry", "auto"]}},
                 "thermostatCoolingSetpoint": {"coolingSetpoint": {"value": 23}},
                 "temperatureMeasurement": {"temperature": {"value": 26, "unit": "C"}},
                 "airConditionerFanMode": {"fanMode": {"value": "auto"}, "supportedAcFanModes": {"value": ["auto", "high"]}}}),
            dev("tv", "TV", "Television", ["switch", "audioVolume", "audioMute", "tvChannel", "mediaPlayback", "samsungvd.mediaInputSource"],
                {"switch": {"switch": {"value": "on"}}, "audioVolume": {"volume": {"value": 15}}, "audioMute": {"mute": {"value": "unmuted"}},
                 "tvChannel": {"tvChannel": {"value": "5"}}, "mediaPlayback": {"playbackStatus": {"value": "playing"}},
                 "samsungvd.mediaInputSource": {"inputSource": {"value": "dtv"},
                                                "supportedInputSourcesMap": {"value": [{"id": "dtv", "name": "TV"}, {"id": "HDMI1", "name": "PS5"}]}}}),
            dev("washer", "Washer", "Washer", ["washerOperatingState", "powerMeter"],
                {"washerOperatingState": {"machineState": {"value": "run"}, "washerJobState": {"value": "rinse"},
                                          "completionTime": {"value": "2099-01-01T10:00:00Z"}}, "powerMeter": {"power": {"value": 450.7}}},
                room=None),
            dev("plug", "Heater plug", "SmartPlug", ["switch", "powerMeter"], {}, health="OFFLINE"),
        ]

    async def handle(self, req):
        if req.headers.get("Authorization") != self.auth:
            return web.json_response({"error": "unauthorized"}, status=401)
        p = req.path.removeprefix("/v1")
        if p == "/locations":
            return web.json_response({"items": [{"locationId": LOC, "name": "Home"}]})
        if p == f"/locations/{LOC}/rooms":
            return web.json_response({"items": [{"roomId": ROOM, "name": "Living room"}]})
        if p == "/scenes":
            return web.json_response({"items": [{"sceneId": "sc-1", "sceneName": "Movie"}]})
        if p == f"/locations/{LOC}/modes":
            return web.json_response({"items": [{"id": "m-home", "label": "Home"}, {"id": "m-away", "label": "Away"}]})
        if p == f"/locations/{LOC}/modes/current":
            if req.method == "PUT":
                self.modes_put.append(await req.json())
                return web.json_response({})
            return web.json_response({"id": "m-home", "label": "Home"})
        if p == "/devices":
            assert req.query["includeStatus"] == "true" and req.query["locationId"] == LOC
            items = self.devices()
            for item in items:
                if item["deviceId"] == "plug":
                    item["components"][0].pop("status")
            return web.json_response({"items": items})
        if p == "/devices/plug/status":
            return web.json_response({"components": {"main": {"switch": {"switch": {"value": "on"}}, "powerMeter": {"power": {"value": 1200}}}}})
        if p.startswith("/devices/") and p.endswith("/commands"):
            self.commands.append((p.split("/")[2], (await req.json())["commands"][0]))
            return web.json_response({"results": []})
        if p == "/scenes/sc-1/execute":
            self.scenes_run.append(1)
            return web.json_response({"status": "success"})
        return web.json_response({}, status=404)


class Host:
    def __init__(self):
        self.state, self.data, self.http = {}, Path(tempfile.mkdtemp()), aiohttp.ClientSession()
        self.settings, self.plugins, self.notes = {"port": 47615}, {}, []

    def set_state(self, key, value):
        self.state[key] = value

    def kick(self, *_):
        pass

    def notify(self, app, title, *rest, **kw):
        self.notes.append(title)


async def main():
    fake = Fake()
    app = web.Application()
    app.router.add_route("*", "/{tail:.*}", fake.handle)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]
    st.API = f"http://127.0.0.1:{port}/v1"

    host = Host()
    plugin = st.SmartThings(host, HERE)
    host.plugins["smartthings"] = plugin
    plugin.config = {"token": "", "alerts": True}
    await plugin.start()
    await plugin.poll()
    assert plugin.problem == "setup" and "token" in plugin.status().lower()

    plugin.config["token"] = "wrong"
    await plugin.poll()
    assert plugin.problem == "token" and "24 hours" in plugin.status()

    plugin.config["token"] = PAT
    await plugin.poll()
    assert plugin.problem == "ready", plugin.message
    s, d = host.state["smartthings"], host.state["smartthings_devices"]
    assert s["connected"] and s["mode"] == "m-home" and s["mode_name"] == "Home" and s["lights_on"] == 0 and s["offline"] == 1
    assert s["power"] == 1651 and s["open"] == 0
    assert d["lamp"]["kind"] == "light" and d["lamp"]["level"] == 0.4 and d["lamp"]["color"] == "#ff0000" and d["lamp"]["kelvin"] == 2700
    assert d["door"] == {**d["door"], "kind": "sensor", "contact": "closed", "battery": 12, "temp": 21.5}
    assert d["ac"]["target"] == 23 and d["ac"]["setpoint"] == "cool" and d["ac"]["modes"] == ["cool", "dry", "auto"]
    assert d["tv"]["level"] == 0.15 and d["tv"]["inputs"][1] == {"id": "HDMI1", "name": "PS5"} and d["tv"]["muted"] is False
    assert d["washer"]["machine"] == "run" and d["washer"]["ends"] > 0 and d["washer"]["job"] == "rinse"
    assert d["plug"]["online"] is False and d["plug"]["power"] == 1200 and d["plug"]["on"] is True
    assert host.state["smartthings_rooms"][ROOM]["devices"][0] == "lamp"
    assert host.state["smartthings_scenes"] == [{"id": "sc-1", "name": "Movie", "icon": None, "color": None}]
    assert PAT not in json.dumps(host.state)

    labels = json.loads((await plugin._devices(type("R", (), {"query": {"c": "audioVolume"}})())).body)
    assert [i["value"] for i in labels] == ["tv"]
    cmds = json.loads((await plugin._commands(type("R", (), {"query": {"device": "tv"}})())).body)
    assert {"on", "off", "volume_up", "mute", "channel_up", "play"} <= {c["value"] for c in cmds}

    await plugin.device("lamp")
    assert host.state["smartthings_devices"]["lamp"]["on"] is True
    await plugin.level(0.5, device="lamp")
    await plugin.level(0.3, device="tv")
    await plugin.color("lamp", color="#00ff00")
    await plugin.color("lamp", kind="white", kelvin=9000)
    await plugin.climate("ac", kind="step", value=-1)
    await plugin.climate_mode("ac", mode="dry")
    await plugin.fan_mode("ac", mode="high")
    await plugin.input("tv", source="HDMI1")
    await plugin.channel("tv", channel="12")
    await plugin.command("tv", command="mute")
    await plugin.command("washer", command="pause")
    await plugin.room_lights(ROOM, mode="off")
    sent = [(d_, c["capability"], c["command"], c["arguments"]) for d_, c in fake.commands]
    assert sent == [
        ("lamp", "switch", "on", []), ("lamp", "switchLevel", "setLevel", [50]), ("tv", "audioVolume", "setVolume", [30]),
        ("lamp", "colorControl", "setColor", [{"hue": 33.33, "saturation": 100.0}]), ("lamp", "colorTemperature", "setColorTemperature", [6500]),
        ("ac", "thermostatCoolingSetpoint", "setCoolingSetpoint", [22]), ("ac", "airConditionerMode", "setAirConditionerMode", ["dry"]),
        ("ac", "airConditionerFanMode", "setFanMode", ["high"]), ("tv", "samsungvd.mediaInputSource", "setInputSource", ["HDMI1"]),
        ("tv", "tvChannel", "setTvChannel", ["12"]), ("tv", "audioMute", "mute", []),
        ("washer", "washerOperatingState", "setMachineState", ["pause"]), ("lamp", "switch", "off", []),
    ], sent
    assert host.state["smartthings_devices"]["tv"]["muted"] is True and host.state["smartthings_devices"]["tv"]["input"] == "HDMI1"
    await plugin.scene("sc-1")
    await plugin.mode_action("m-away")
    assert fake.scenes_run == [1] and fake.modes_put == [{"modeId": "m-away"}] and host.state["smartthings"]["mode_name"] == "Away"

    fake.commands.clear()
    await fails(plugin.color("door", color="#fff"), "no color")
    await fails(plugin.command("door", command="unlock"), "can't do that")
    await fails(plugin.input("tv", source="nope"), "no option")
    await fails(plugin.scene("../x"), "pick a scene")
    await fails(plugin.device("ghost"), "gone")
    assert not fake.commands

    fake.door["contactSensor"]["contact"]["value"] = "open"
    fake.lamp["switch"]["switch"]["value"] = "on"
    await plugin.poll()
    assert host.notes == ["Front door opened"] and host.state["smartthings"]["open"] == 1
    assert host.state["smartthings_feed"][-1]["title"] == "Front door opened"

    plugin.config.update(client_id="cid", client_secret="cs")
    page = await plugin._login(type("R", (), {"remote": "127.0.0.1"})())
    assert "oauth/authorize" in page.text and "cid" in page.text
    await fails(plugin._login(type("R", (), {"remote": "10.0.0.5"})()), "")

    await plugin.stop()
    await host.http.close()
    await runner.cleanup()


async def fails(call, words):
    try:
        await call
    except web.HTTPForbidden:
        return
    except (ValueError, RuntimeError) as e:
        assert words in str(e).lower(), str(e)
        return
    raise AssertionError("did not fail")


asyncio.run(main())
print("smartthings: ok")
