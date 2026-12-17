"""Parser do BootInfo — Python 3."""
import struct
import logging
from .util import bord

logger = logging.getLogger(__name__)

_mcutype_enum = {
    1:  'PIC16',  2: 'PIC18',   3: 'PIC18FJ', 4:  'PIC24',
    10: 'DSPIC',  11: 'DSPIC33',
    20: 'PIC32',  21: 'PIC32MZ',
    30: 'ARM',
    31: 'STELLARIS_M3', 32: 'STELLARIS_M4', 33: 'STELLARIS',
    34: 'STM32L1XX', 35: 'STM32F1XX', 36: 'STM32F2XX', 37: 'STM32F4XX',
    38: 'TIVA_M4',
}

_field = {
    1: ('McuType',    1,  _mcutype_enum),
    2: ('McuId',      4,  None),
    3: ('EraseBlock', 2,  None),
    4: ('WriteBlock', 2,  None),
    5: ('BootRev',    2,  None),
    6: ('BootStart',  4,  None),
    7: ('DevDsc',     20, None),
    8: ('McuSize',    4,  None),
}
assert 0 not in _field

_fieldalign_override = {
    field_name: {mcu: 1 for mcu in ('PIC16', 'PIC18', 'PIC18FJ')}
    for field_name, _, _ in _field.values()
}
for _mcu in ('PIC24', 'DSPIC', 'DSPIC33'):
    for _fn in ('BootStart', 'McuSize'):
        _fieldalign_override[_fn][_mcu] = 2


class BootInfo(dict):
    def __init__(self, buf, endianness='<'):
        def unpack(fmt, b):
            return struct.unpack(endianness + fmt, b)

        bSize = bord(buf[0])
        buf = buf[:bSize]
        pos = 1

        while pos < len(buf):
            pad = 0
            while pos < len(buf) and bord(buf[pos]) == 0:
                pos += 1
                pad += 1
            if pos >= len(buf):
                break

            field_type = bord(buf[pos])
            if field_type not in _field:
                logger.error(f'Campo {field_type} não reconhecido — abortando')
                break

            name, num_bytes, enum_map = _field[field_type]
            pad_bytes = min(num_bytes, 4)

            if 'McuType' in self and name in _fieldalign_override:
                pad_bytes = _fieldalign_override[name].get(self['McuType'], pad_bytes)

            if pad >= pad_bytes or (num_bytes <= 4 and pos % pad_bytes != 0):
                logger.warning(f'Padding inicial {pad} inadequado para campo "{name}"')

            pos += 1
            if num_bytes <= 4:
                pad = (pad_bytes - pos % pad_bytes) % pad_bytes
                pos += pad

            fmt = {1: 'B', 2: 'H', 4: 'L'}
            value = buf[pos:pos + num_bytes]
            if num_bytes in fmt:
                value, = unpack(fmt[num_bytes], value)
            pos += num_bytes

            if enum_map:
                if value in enum_map:
                    value = enum_map[value]
                else:
                    logger.warning(f'Campo "{name}" contém valor {value} não mapeado')
            if name in self:
                logger.warning(f'Campo "{name}" duplicado — descartando valor anterior')
            self[name] = value

    def __repr__(self):
        s = ''
        for _, (k, _, _) in _field.items():
            if k not in self:
                continue
            v = self[k]
            if isinstance(v, int):
                v = f'0x{v:x}'
            elif isinstance(v, (bytes, bytearray)):
                v = repr(v.split(b'\x00', 1)[0])
            else:
                v = repr(v)
            s += f'{k}: {v}\n'
        return s
