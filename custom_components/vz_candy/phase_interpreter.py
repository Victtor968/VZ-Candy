"""Conservative cycle-phase interpretation for the verified CBDO profile."""

from .client.model import (
    MachineState,
    WashingMachineStatus,
    WashingMachineWashProgram,
    WashProgramState,
    confirmed_error_code,
)
from .model_profiles import CBDO485TWME_PROFILE, WasherModelProfile


class CyclePhaseInterpreter:
    """Observe only confirmed readings, retaining evidence within one cycle."""

    def __init__(
        self, profile: WasherModelProfile, programs: list[WashingMachineWashProgram]
    ) -> None:
        self.enabled = profile is CBDO485TWME_PROFILE
        self.programs = programs
        self.reset()

    def reset(self) -> None:
        self.identity: tuple[int, int | None, str | None] | None = None
        self.last_rinse = False
        self.spin_disabled: bool | None = None
        self.interpreted_phase: str | None = None

    def observe(self, status: WashingMachineStatus) -> str | None:
        self.interpreted_phase = None
        phase = status.program_state
        if (
            not self.enabled
            or status.machine_state not in {MachineState.RUNNING, MachineState.PAUSED}
            or confirmed_error_code(status) not in (None, 0, 255)
            or phase
            not in {
                WashProgramState.PRE_WASH,
                WashProgramState.WASH,
                WashProgramState.RINSE,
                WashProgramState.LAST_RINSE,
            }
        ):
            self.reset()
            return None

        identity = (status.program, status.program_code, status.recipe_id)
        if identity != self.identity or phase is WashProgramState.PRE_WASH:
            self.reset()
            self.identity = identity

        # A conflicting PrCode must never fall back to the selector alone.
        candidates = [
            p
            for p in self.programs
            if p.selector_position == status.program
            and (status.program_code is None or p.pr_code == status.program_code)
        ]
        standalone = (
            status.recipe_id in (None, "", "0")
            and len(candidates) == 1
            and candidates[0].name == "DRAIN_SPIN"
        )
        if standalone and (self.spin_disabled is None or status.spin_speed > 0):
            self.spin_disabled = status.spin_speed == 0
        if phase is WashProgramState.WASH and (self.last_rinse or standalone):
            self.interpreted_phase = "drain" if self.spin_disabled else "spin"
        elif phase is WashProgramState.LAST_RINSE:
            # Freeze the earlier setting: a zero near drying can be transient.
            self.last_rinse = True
        else:
            self.last_rinse = False
            if self.spin_disabled is None or status.spin_speed > 0:
                self.spin_disabled = status.spin_speed == 0
        return self.interpreted_phase
