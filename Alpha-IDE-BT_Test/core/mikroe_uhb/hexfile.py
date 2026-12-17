"""Parser de Intel HEX — Python 3."""
import struct
import logging
from binascii import unhexlify
from .util import bord

logger = logging.getLogger(__name__)


def load(f, devkit):
    """Carrega um arquivo Intel HEX para o devkit (que implementa write(addr, data))."""
    lineno = 0
    base_addr = 0
    for line in f:
        lineno += 1
        line = line.strip()
        if not line:
            continue
        if isinstance(line, bytes):
            first = line[0]
        else:
            first = ord(line[0])
        if first != ord(':'):
            raise IOError(f'linha {lineno}: malformada')
        raw = line[1:] if isinstance(line, str) else line[1:]
        line = unhexlify(raw)
        byte_count, address, record_type = struct.unpack('>BHB', line[:4])
        correct_len = byte_count + 5
        if len(line) != correct_len:
            logger.warning(f'linha {lineno}: deveria ter {correct_len} bytes')
            line = line[:correct_len]
        if sum(bord(b) for b in line) & 0xFF != 0:
            raise IOError(f'linha {lineno}: checksum incorreto')
        data = line[4:-1]
        if record_type == 0x00:
            devkit.write(base_addr + address, data)
        elif record_type == 0x01:
            break
        elif record_type == 0x04:
            if byte_count != 2:
                raise IOError(f'linha {lineno}: extended linear address deve ter 2 bytes')
            base_addr, = struct.unpack('>H', data)
            base_addr <<= 16
        elif record_type == 0x02:
            base_addr, = struct.unpack('>H', data)
            base_addr <<= 4
        elif record_type not in (0x03, 0x05):
            raise IOError(f'linha {lineno}: tipo de registro não suportado: {record_type}')
