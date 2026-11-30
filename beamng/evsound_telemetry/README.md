# BeamNG setup tutorial

Connect BeamNG.drive to EV Sound Lab with the telemetry mod in this folder. BeamNG runs the car, while EV Sound Lab plays the sound and shows an overlay. The mod doesn't change the vehicle's physics.

These steps are for Windows.

## Before you start

- Follow the [main setup guide](../../README.md#getting-started) and check that EV Sound Lab opens. Close it before continuing.
- Use BeamNG.drive 0.32 or later on the **same computer** as EV Sound Lab. The mod only sends data within that computer.

## Install the mod

1. **Open the BeamNG user folder.** In the BeamNG launcher, choose **Manage User Folder → Open in Explorer**. This is not the folder where the game is installed.

2. **Open `mods`, then `unpacked`.** Create either folder if it doesn't exist.

3. **Copy the mod.** In the EV Sound Lab project, open `beamng`. Copy the whole `evsound_telemetry` folder into BeamNG's `mods/unpacked` folder.

4. **Check the folder structure.** Starting from the BeamNG user folder, the path should be:

   ```text
   mods/unpacked/evsound_telemetry/lua/vehicle/protocols/evsound_telemetry.lua
   ```

   If you see `evsound_telemetry/evsound_telemetry`, move the inner folder up one level.

## Connect and drive

1. **Load the eSBR300.** Start BeamNG, open a map and choose the **Hirochi SBR4 eSBR300**.

   > **Use only the eSBR300 for study sessions.** The app doesn't detect which car you're driving. It always uses eSBR300 settings with BeamNG and saves eSBR300 in the session record. Other cars may connect, but motor load, regen and the Evolving sound may not match the car. Some cars may have no motor load or regen data.

2. **Reload the car.** Press **Ctrl+R** in the game to load the mod's telemetry protocol.

3. **Start EV Sound Lab.** From the EV Sound Lab project folder, run:

   ```powershell
   .\launch_windows.cmd
   ```

4. **Choose BeamNG** in the first window. The overlay opens.

5. **Check the connection.** Return to the game and make sure it isn't paused. The overlay should show **BEAMNG LINK**.

6. **Start the sound.** Click **Start sound** in the overlay, then drive. The sound fades out if BeamNG data stops, such as when the game is paused. If sound is still on, it returns when data does.

7. **Personalize the sound (optional).** Click **Personalize sound** and follow the steps on screen. Click **X** to leave. During a session, you can pause or end it. Keep the app open if you want to resume a paused session.

To drive with the built-in simulator instead, restart EV Sound Lab and choose **Simulator**.

## Troubleshooting

### The overlay shows DISCONNECTED

1. Make sure the game isn't paused. When data stops arriving, the overlay shows **DISCONNECTED** and the sound fades out.
2. Check the mod's folder path in [Install the mod](#install-the-mod), step 4.
3. Press **Ctrl+R** in the game again.
4. Check that BeamNG and EV Sound Lab are running on the same computer.
5. If it's still disconnected, [check whether data is arriving](#check-whether-data-is-arriving).

### The overlay says "BeamNG telemetry unavailable"

Another program may be using port 4445. Close any other copy of EV Sound Lab and the packet listener described below, then restart the app.

### The overlay shows BEAMNG LINK, but there is no sound

1. Make sure you've clicked **Start sound**. The button should now say **Stop sound**.
2. Press the accelerator and start driving.
3. Check the Windows volume and audio output device. EV Sound Lab's sound is separate from BeamNG's audio, so BeamNG's volume settings don't change it.

### Check whether data is arriving

1. Close EV Sound Lab. The app and the listener can't use port 4445 at the same time.
2. From the EV Sound Lab project folder, run:

   ```powershell
   .\.venv\Scripts\python.exe -m tools.beamng_outgauge_listener --port 4445
   ```

3. Drive in BeamNG. If data is arriving, new lines with values such as `speed_m_s` and `throttle` will appear. If nothing appears, check the mod's folder path and press **Ctrl+R** in the game again.
4. Press **Ctrl+C** to stop the listener before starting EV Sound Lab again.

## Technical notes

- The mod sends fixed-layout `EVS1` binary packets over UDP to `127.0.0.1:4445`, up to 30 times per second.
- The app uses speed, throttle, brake, regen and motor data to control its sound. In the packet listener, `None` means that the vehicle doesn't provide that value. The raw values still need to be validated in the game.
- The mod implements BeamNG's [custom protocol interface](https://docs.beamng.com/modding/protocols/): `getAddress`, `getPort`, `getMaxUpdateRate`, `getStructDefinition` and `fillStruct`.
- For how the integration works and its limits, see the [BeamNG integration guide](../../docs/integrations/beamng_audio_integration.md).
