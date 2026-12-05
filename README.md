# SmartThings for DashHub

Control your SmartThings home from a DashHub screen: lights, plugs, thermostats and air conditioners, Samsung TVs, locks, blinds, garage doors, washers, dryers, dishwashers, fridges, robot vacuums, scenes and home modes.

![SmartThings widgets on a DashHub screen: home status, a room, a TV remote, an air conditioner, a washer, power use, scenes and home modes](screenshots/overview.png)

![The controls of a SmartThings light](screenshots/controls.png)

## Widgets

| Widget | What it does |
|---|---|
| SmartThings device | Any device. A tap does the usual thing (switch a light, open the controls of a lock), a long press opens every control the device has. |
| Room | A room with its temperature, a switch for all its lights and a chip for each device. |
| Thermostat or air conditioner | Target temperature with plus and minus. Modes and fan speed in its controls. |
| TV remote | Power, volume, mute, channels, playback and inputs. |
| Appliance | State and time left of a washer, dryer, dishwasher or oven, fridge and freezer temperatures, robot vacuum. |
| SmartThings scenes | Your scenes and manual routines as buttons. |
| Home mode | Home, Away, Night or your own modes. |
| Home status | Open doors, unlocked locks, leaks and smoke, motion, low batteries and offline devices. |
| Power use | Live power of the whole home and of each plug that measures it. |
| SmartThings activity | Doors opened, leaks, arrivals and finished appliances. |

Actions work in buttons and automations too: switch a device, set a level, a color or a temperature, change a mode, an input or a channel, send any command, run a scene, change the home mode, turn a room's lights on or off.

The extension publishes `smartthings.lights_on`, `smartthings.open`, `smartthings.unlocked`, `smartthings.leaks`, `smartthings.offline`, `smartthings.power` and `smartthings.mode_name`, plus every device under `smartthings_devices.<device id>`, for the core widgets and for automations.

## Sign in

Two ways:

1. **Personal access token.** Create one at [account.smartthings.com/tokens](https://account.smartthings.com/tokens) with every Devices, Locations and Scenes permission and paste it in the settings. Tokens made since late 2024 expire after 24 hours, so this is best for a quick try.
2. **OAuth app**, for a sign-in that lasts. Install the [SmartThings CLI](https://github.com/SmartThingsCommunity/smartthings-cli), run `smartthings apps:create`, choose **OAuth-In App**, tick the `r:devices:*`, `w:devices:*`, `x:devices:*`, `r:locations:*`, `x:locations:*`, `r:scenes:*` and `x:scenes:*` scopes and give it the redirect URI `https://httpbin.org/get`. Paste the client ID and secret under **Advanced options**, then open `http://127.0.0.1:<port>/p/smartthings/login` on the PC and follow the two steps. DashHub refreshes the sign-in by itself.

## Development

`python test_smartthings.py` runs the tests against a fake SmartThings API. It expects the DashHub source next to this folder, or its path in `DASHHUB_SRC`.
