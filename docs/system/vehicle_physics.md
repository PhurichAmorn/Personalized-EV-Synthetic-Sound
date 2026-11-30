# Vehicle physics and pedal behavior

## Purpose

This is the single project guide for the simplified vehicle model, powertrain limits, accelerator/coast behavior, service braking, and regeneration. It states the behavior the simulator intends to provide and notes where values are provisional rather than measured OEM calibrations. Exact implementation belongs in `simulation/vehicle_model.py`.

Keep this document stable. Update it when vehicle behavior or a research assumption changes, not for unrelated UI or sound edits.

The dashboard exposes **BeamNG Vivace E** and **BeamNG eSBR300** only; the simulator starts with the eSBR300, the standard car. Their propulsion specifications derive from BeamNG game files. `SIMULATOR_PRESETS` lists the dashboard cars. For each one, Python code can also load an internal reference version by its full name with `VehicleModel.from_name`. These two versions use different lift-off settings (see [Simulator and BeamNG](#simulator-and-beamng)). The cars are fictional BeamNG vehicles; their settings are not manufacturer calibrations.

The Vivace E has front-wheel drive, but the model only supports rear- or all-wheel drive. It is modeled as rear-wheel drive, with the front weight share used for the driven wheels.

## Normal two-pedal driving

At road speeds above 7.2 km/h, accelerator position maps to:

- 0–8%: progressively less regenerative braking as the pedal increases.
- 8–12%: zero requested motor torque (coasting).
- 12–100%: progressively increasing positive torque, reaching the existing available torque at full pedal.

The boundaries shrink with speed below 7.2 km/h and disappear at standstill, permitting a light-pedal launch. Existing controller deadzone and raw pedal visualization are unchanged. Torque follows the existing 80 ms response, crossing zero continuously on ordinary pedal changes. Thus actual regeneration starts after positive torque crosses zero, rather than instantly reversing torque.

Full lift-off requests motor braking equivalent to **0.03 g in addition to rolling resistance and aerodynamic drag**. This is a simulator comfort calibration, not a measured manufacturer pedal map. Low-speed regeneration fades smoothly; no lift-off friction braking, creep, stop-hold, or one-pedal stopping feature is added. Passive road resistance can still bring the forward-only model to rest.

## Service brake and limits

The brake blends from the current accelerator-derived braking demand toward the existing full-brake target. It overrides positive propulsion immediately. Available regeneration supplies part of the requested braking and friction supplies the remainder. Maximum stopping calibration is unchanged.

Regeneration is limited by generator torque and power, a fixed battery charging-power limit, tire grip and low-speed fade. Battery charge (SOC) is tracked, but does not limit driving or regeneration. Battery temperature is not modeled. Limited lift-off regen is not replaced with friction braking; limited service-brake regen is. Shaft RPM remains mechanically tied to road speed and gear ratio in drive, coast and regeneration. Net battery charging also depends on drivetrain losses and auxiliary demand.

## Simulator and BeamNG

In Simulator mode, this model controls the car. In BeamNG mode, the game does.

Both dashboard cars use the two-pedal behavior above, with a **0.03 g** lift-off setting. The internal reference versions use a simpler pedal response and different lift-off settings: **0.17 g** for the eSBR300 and **0.06 g** for the Vivace E. The eSBR300 value is based on BeamNG's default one-pedal mode. In the reference versions, this is the target for total slowing, including road resistance. On the dashboard, it is added to road resistance, so the values are not directly comparable.

Regeneration may therefore feel and sound different in Simulator and BeamNG. Do not combine their study sessions as if driving conditions were the same. Session records save which mode was used.

## Method references

- [BMW i3: accelerator neutral position and coasting](https://www.press.bmwgroup.com/united-kingdom/article/detail/T0144135EN_GB/the-new-bmw-i3-%E2%80%93-born-to-be-electric?showMedia=photo)
- [Porsche Taycan powertrain: coasting and brake regeneration](https://newsroom.porsche.com/en/products/taycan/powertrain-18555.html)
- [van Boekel et al. (2015): speed-dependent pedal regions](https://doi.org/10.3390/wevj7020226)

These sources support the control concepts, not the chosen 8/12% boundaries or 0.03 g setting.
