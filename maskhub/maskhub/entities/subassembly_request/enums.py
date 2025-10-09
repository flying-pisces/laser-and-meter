from enum import Enum


class Systems(str, Enum):
    pa2 = "PA2"
    pa3 = "PA3"
    gen_0_alpha = "Gen0alpha"
    pipe_clean = "PipeClean"
    design_characterization = "Design Characterization"
    psi_fau = "PsiFAU"


class SubassemblyProcess(str, Enum):
    room_temperature = "Room Temperature"
    cryo = "Cryo"
