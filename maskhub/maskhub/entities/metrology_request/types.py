from enum import Enum


class MaterialSizes(Enum):
    SZ_300mm = "300 mm (12 in)"
    SZ_200mm = "200 mm (8 in)"
    SZ_150mm = "150 mm (6 in)"
    SZ_100mm = "100 mm (4 in)"
    SZ_76mm = "76 mm (3 in)"
    SZ_51mm = "51 mm (2 in)"
    SZ_25mm = "25 mm (1 in)"
    SZ_10mm_10mm = "10 mm x 10 mm"

    @classmethod
    def _missing_(cls, size):
        for entry in cls:
            if size in entry.value:
                return entry

    @classmethod
    def values(cls):
        return (size.value for size in cls)

    @classmethod
    def valid_sizes(cls):
        out = ""
        for value in cls.values():
            out += value.replace(" (", ",").replace(")", ",")
        return out.split(",")


class ProcessTypes(Enum):
    STO = "STO"
    BTO = "BTO"
    OTH = "OTHER"  # noqa: E741
    QCM = "QCM"
    UNP = "UNPROCESSED"
    SIN = "SiN"

    @classmethod
    def values(cls):
        return (process_type.value for process_type in cls)
