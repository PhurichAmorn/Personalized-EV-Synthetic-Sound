# BeamNG integration

## Purpose and status

**Status:** in use. Participants drive a BeamNG car while EV Sound Lab plays its sound through the desktop app. The sound does **not** play through BeamNG. BeamNG controls the car's physics; the app only receives vehicle data and sends nothing back to the game.

To install and run it, follow the [BeamNG setup tutorial](../../beamng/evsound_telemetry/README.md).

## How it works

```text
BeamNG car (physics)
    | EVS1 packets, up to 30 per second, over local UDP (127.0.0.1:4445)
    v
Python backend (checks packets and calculates motor load and regen)
    | app state
    v
Overlay and browser sound path
    |
    v
Computer's audio output (separate from BeamNG's audio)
```

- **Mod:** `beamng/evsound_telemetry/` uses BeamNG's custom protocol interface to send vehicle data.
- **Backend:** `backend/sidecar.py` receives packets and ignores any that aren't from the same computer. `backend/beamng_telemetry.py` rejects packets with the wrong size or marker, non-finite values, or invalid speed, pedal, regen or load values. `backend/controller.py` turns valid data into app state.
- **Overlay:** choosing **BeamNG** in the startup chooser opens an always-on-top overlay with live data, Start/Stop and the personalization session. To use the simulator, restart the app and choose **Simulator**.
- **Sound:** **Start sound** and personalization sessions use the [browser sound path](../system/sound_behavior.md#browser-source-path), with the native C++ engine muted.

## Vehicle data

| Data | How the app uses it |
| --- | --- |
| Speed | Converted from m/s to km/h. Acceleration is calculated from changes in speed. |
| Throttle and brake | Uses the game's pedal values. For sound, the brake overrides the throttle. |
| RPM | Uses BeamNG's `rpm` value to help bring in the sound at low speed. The separate motor RPM value is not used for sound. |
| Motor load | When driving, motor torque is divided by the eSBR300's peak torque. If torque is unavailable, the app uses BeamNG's motor-load value if it is available, or 0 otherwise. |
| Regen | Calculated from regen power when motor torque is negative, using eSBR300 limits. The packet's `regen` value is a setting, not a measurement of braking force. |

Small torque values and torque at a standstill are treated as 0. Calculated load and regen are lightly smoothed. The packet has no timestamp or sequence number, so the app uses the time it receives each packet. The raw values still need to be validated in the game.

## Supported car

Use only the **Hirochi SBR4 eSBR300** for study sessions. BeamNG mode always uses eSBR300 settings. The packet doesn't identify the car, so the app saves eSBR300 in the session record even if another car is driven.

The mod reads `rearMotor`, or `frontMotor` if there is no rear motor. It doesn't combine two motors. Other cars may connect, but their motor load, regen and Evolving sound may not match the car. If neither motor is found, motor load is 0 and regen is not heard.

## Limits

- **Disconnects:** after 0.5 seconds without valid data, the overlay shows **DISCONNECTED** and the browser sound fades out. If sound is still on when data returns, it follows the car again. The app keeps the last vehicle values while disconnected, but they do not keep the sound playing. Pausing and resuming still needs to be checked in the game.
- **Delay:** packet timing, app updates, the operating system and the audio device all add delay. Total delay has not been measured.
- **Game audio:** BeamNG's audio plays alongside the app's sound and has separate volume controls. The mod tries to mute the car's low-speed pedestrian warning (AVAS). This depends on the car and game version and needs to be checked in the game. The mod does not intentionally mute other game sounds.
- **Physics:** the integration does not change the car's motor torque or physics.

## Reference

- [BeamNG protocols](https://docs.beamng.com/modding/protocols/)
