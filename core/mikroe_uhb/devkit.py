"""Modelos de DevKit e protocolo de flash — Python 3."""
import struct
import logging
from .util import hexlify, maketrans, bord
from .device import Device, Command, HID_buf_size

logger = logging.getLogger(__name__)


def encode_instruction(template, field=None, endianness='<'):
    _map = {8: 'B', 16: 'H', 24: 'L', 32: 'L'}
    assert len(template) in _map and endianness in '<>'
    a, z = ord('a'), ord('z')
    max_c = 0
    for c in template:
        if c not in '01':
            co = ord(c)
            if co < a or co > z:
                raise ValueError(f'char "{c}" não permitido no template')
            max_c = max(max_c, co - a + 1)
    if max_c != 0:
        if field is None:
            raise ValueError('template requer um field')
        orig = ''.join([chr(a + i) for i in range(max_c)])
        field = bin(field)[2:].rjust(max_c, '0')
        template = template.translate(maketrans(orig, field))
    instruction = int(template, 2)
    instruction = struct.pack(endianness + _map[len(template)], instruction)
    if len(template) == 24:
        instruction = instruction[:-1] if endianness == '<' else instruction[1:]
    return instruction


class DevKitModel:
    flash_mem_offset = 0
    config_data_addr = None

    def __init__(self, bootinfo):
        self.BootStart = bootinfo['BootStart']
        self.EraseBlock = bootinfo['EraseBlock']
        self.McuSize = bootinfo['McuSize']
        assert self.EraseBlock % HID_buf_size == 0
        self.blocks = {}
        self._init_blockaddr()

    def _init_blockaddr(self):
        self.blockaddr = []
        self._init_blockrange(0, self.BootStart)

    def _init_blockrange(self, range_start, range_end):
        assert (range_end - range_start) % self.EraseBlock == 0
        self.blockaddr += [
            (addr, addr + self.EraseBlock)
            for addr in range(range_start, range_end, self.EraseBlock)
        ]

    def _lazy_block(self, blk):
        if blk not in self.blocks:
            start_addr, end_addr = self.blockaddr[blk]
            blk_len = end_addr - start_addr
            self.blocks[blk] = bytearray(b'\xff' * blk_len)

    def _write_addr(self, blk, blk_off=0):
        start_addr, end_addr = self.blockaddr[blk]
        addr = start_addr + blk_off
        assert addr < end_addr
        return addr

    def _erase_addr(self, blk):
        return self._write_addr(blk)

    _ptr = 0

    def _find_blk(self, addr):
        blk = self._ptr
        while True:
            try:
                start_addr, end_addr = self.blockaddr[blk]
            except IndexError:
                raise IndexError(f'bloco inválido {blk} no endereço 0x{addr:x}')
            if addr >= end_addr:
                blk += 1
            elif addr < start_addr:
                blk -= 1
            else:
                break
        self._ptr = blk
        return blk, start_addr, end_addr

    def _write_phy(self, addr, data):
        blk, start_addr, end_addr = self._find_blk(addr)
        self._lazy_block(blk)
        write_len = min(end_addr - addr, len(data))
        write_off = addr - start_addr
        self.blocks[blk][write_off:write_off + write_len] = data[:write_len]
        data = data[write_len:]
        if data:
            self._write_phy(addr + write_len, data)

    def _read_phy(self, addr, size):
        blk, start_addr, end_addr = self._find_blk(addr)
        read_len = min(end_addr - addr, size)
        read_off = addr - start_addr
        if blk in self.blocks:
            data = bytes(self.blocks[blk][read_off:read_off + read_len])
        else:
            data = b'\xff' * read_len
        if size > read_len:
            data += self._read_phy(addr + read_len, size - read_len)
        return data

    def write(self, addr, data):
        if self.config_data_addr is None or addr < self.config_data_addr:
            self._write_phy(addr - self.flash_mem_offset, data)

    def fix_bootloader(self, disable_bootloader=False):
        pass

    _write_max = 0x8000

    def _blk_interval(self, dev, start, end):
        assert isinstance(dev, Device)
        dev_buf_size = self.EraseBlock
        dev.send(Command.from_attr(Command.ERASE, self._erase_addr(end - 1), end - start))
        dev.recv().expect(Command.ERASE)
        for blk in range(start, end):
            blk_data = self.blocks[blk]
            for blk_off in range(0, len(blk_data), self._write_max):
                data = blk_data[blk_off:blk_off + self._write_max]
                address = self._write_addr(blk, blk_off)
                logger.debug(f'WRITE {len(data)} bytes no endereço 0x{address:x}')
                dev.send(Command.from_attr(Command.WRITE, address, len(data)))
                dev_buf_rem = dev_buf_size
                for i in range(0, len(data), HID_buf_size):
                    pkt = data[i:i + HID_buf_size]
                    dev.send_data(pkt)
                    dev_buf_rem -= len(pkt)
                    if dev_buf_rem == 0:
                        dev.recv().expect(Command.WRITE)
                        dev_buf_rem = dev_buf_size
                if dev_buf_rem != dev_buf_size:
                    dev.recv().expect(Command.WRITE)

    def transfer(self, dev, on_progress=None):
        """Grava todos os blocos sujos no dispositivo.

        on_progress(done, total) — chamada após cada intervalo de blocos gravado.
        """
        logger.debug('iniciando transferência')
        assert isinstance(dev, Device)
        blocks = sorted(self.blocks.keys())
        if not blocks:
            return
        total = len(blocks)
        done = 0
        previous_end = self.blockaddr[blocks[0]][0]
        frontier_blk = blocks[0]
        previous_blk = blocks[0]
        for blk in blocks:
            start_addr, end_addr = self.blockaddr[blk]
            if start_addr != previous_end:
                self._blk_interval(dev, frontier_blk, previous_blk + 1)
                done += previous_blk + 1 - frontier_blk
                if on_progress:
                    on_progress(done, total)
                frontier_blk = blk
            previous_end = end_addr
            previous_blk = blk
        self._blk_interval(dev, frontier_blk, previous_blk + 1)
        done += previous_blk + 1 - frontier_blk
        if on_progress:
            on_progress(done, total)


class ARMDevKit(DevKitModel):
    _supported = ['ARM', 'STELLARIS_M3', 'STELLARIS_M4', 'STELLARIS', 'TIVA_M4']

    def fix_bootloader(self, disable_bootloader=False):
        reset_vec = self._read_phy(0, 8)
        stackp, resetaddr = struct.unpack('<LL', reset_vec)
        if resetaddr & 1 != 1:
            logger.warning(f'reset address 0x{resetaddr:x} sem marca Thumb — forçando')
            resetaddr |= 1
        if not disable_bootloader:
            self._write_phy(4, struct.pack('<L', self.BootStart | 1))

        def load_r0(value):
            return b''.join([
                encode_instruction('0fgh0000ijklmnop11110e100100abcd', value & 0xffff),
                encode_instruction('0fgh0000ijklmnop11110e101100abcd', (value >> 16) & 0xffff),
            ])

        program = b''.join([
            load_r0(stackp),
            encode_instruction('0100011010000101'),
            load_r0(resetaddr),
            encode_instruction('0100011100000000'),
        ])
        assert len(program) == 20
        self._write_phy(self.BootStart - len(program), program)


class STM32DevKit(ARMDevKit):
    _supported = ['STM32L1XX', 'STM32F1XX', 'STM32F2XX', 'STM32F4XX']
    flash_mem_offset = 0x8000000

    def _init_blockaddr(self):
        block_list = [(4, 16 * 1024), (1, 64 * 1024), (6, 128 * 1024)]
        self.blockaddr = []
        start_addr = 0
        for number_of_blocks, block_size in block_list:
            for i in range(number_of_blocks):
                end_addr = start_addr + block_size
                self.blockaddr.append((start_addr, end_addr))
                start_addr = end_addr
        assert end_addr == self.BootStart


class PIC18DevKit(DevKitModel):
    _supported = ['PIC18', 'PIC18FJ']
    config_data_addr = 0x300000

    def fix_bootloader(self, disable_bootloader=False):
        jump_to_main_prog = self._read_phy(0, 4)
        logger.debug('reset code antes do fix: ' + hexlify(jump_to_main_prog))
        if not disable_bootloader:
            assert self.BootStart & 1 == 0
            k = self.BootStart >> 1
            self._write_phy(0, encode_instruction('11101111abcdefgh', k & 0xff))
            self._write_phy(2, encode_instruction('1111abcdefghijkl', k >> 8))
        logger.debug('reset code após fix: ' + hexlify(self._read_phy(0, 4)))
        self._write_phy(self.BootStart - len(jump_to_main_prog), jump_to_main_prog)


class PIC24DevKit(DevKitModel):
    _supported = ['PIC24', 'DSPIC', 'DSPIC33']
    config_data_addr = 0x1f00008

    def _pic24_addr_to_phy(self, addr):
        assert addr % 2 == 0
        return 3 * addr // 2

    def _phy_addr_to_pic24(self, addr):
        assert addr % 3 == 0
        return 2 * addr // 3

    def _hex_addr_to_phy(self, addr):
        assert addr % 4 == 0
        return 3 * addr // 4

    def _init_blockaddr(self):
        origBootStart = self.BootStart
        self.BootStart = self._pic24_addr_to_phy(self.BootStart)
        DevKitModel._init_blockaddr(self)
        self.BootStart = self._phy_addr_to_pic24(self.BootStart)
        assert self.BootStart == origBootStart

    def _write_addr(self, blk, blk_off=0):
        return self._phy_addr_to_pic24(DevKitModel._write_addr(self, blk, blk_off))

    def write(self, addr, data):
        if addr >= self.config_data_addr:
            return
        assert len(data) % 4 == 0
        newd = []
        for i in range(0, len(data), 4):
            newd += list(data[i:i + 3])
            padbyte = bord(data[i + 3])
            if padbyte != 0:
                logger.warning(f'padding byte em 0x{addr+i+3:x} ({padbyte:02X}) não é null')
        self._write_phy(self._hex_addr_to_phy(addr), bytearray(newd))

    def fix_bootloader(self, disable_bootloader=False):
        jump_to_main_prog = self._read_phy(0, 6)
        if not disable_bootloader:
            assert self.BootStart & 1 == 0
            self._write_phy(0, encode_instruction('00000100abcdefghijklmnop', self.BootStart & 0xffff))
            self._write_phy(3, encode_instruction('00000000000000000abcdefg', self.BootStart >> 16))
        self._write_phy(
            self._pic24_addr_to_phy(self.BootStart) - len(jump_to_main_prog),
            jump_to_main_prog
        )


class PIC32DevKit(DevKitModel):
    _supported = ['PIC32']
    main_flash_addr = 0x1d000000
    boot_rom_addr   = 0x1fc00000
    config_data_addr = 0x1fc00000 | 0x2ff0

    def _init_blockaddr(self):
        self.blockaddr = []
        self._init_blockrange(self.main_flash_addr, self.main_flash_addr + self.McuSize)
        config_offset_in_block = (self.config_data_addr - self.boot_rom_addr) % self.EraseBlock
        config_block_start = self.config_data_addr - config_offset_in_block
        self._init_blockrange(self.boot_rom_addr, config_block_start)

    def _pic32_addr_to_phy(self, addr):
        return addr & 0x1fffffff

    def _phy_addr_to_pic32(self, addr, use_cache=True):
        if addr >= self.boot_rom_addr:
            return addr + 0xa0000000
        elif addr >= self.main_flash_addr:
            return addr + (0x80000000 if use_cache else 0xa0000000)
        else:
            return addr + 0x80000000

    def fix_bootloader(self, disable_bootloader=False):
        boot_rom_first_instr, = struct.unpack('<L', self._read_phy(self.boot_rom_addr, 4))

        def jump_to(addr):
            return struct.pack('<4L',
                0x3c1e0000 | (addr >> 16),
                0x37de0000 | (addr & 0xffff),
                0x03c00008,
                0x70000000)

        startprogram_routine = jump_to(
            self._phy_addr_to_pic32(self.boot_rom_addr + 0x50))
        startprogram_routine_len = len(startprogram_routine)
        startprogram_routine_addr = self._pic32_addr_to_phy(
            self.BootStart - startprogram_routine_len)
        if boot_rom_first_instr in (0x27bdfffc, 0x70000000):
            jump_bootstart_displ = 0x40
        else:
            jump_bootstart_displ = 0
            startprogram_routine = self._read_phy(self.boot_rom_addr, startprogram_routine_len)
        self._write_phy(startprogram_routine_addr, startprogram_routine)
        if not disable_bootloader:
            jump_bootstart_addr = self.boot_rom_addr + jump_bootstart_displ
            jump_bootstart_code = jump_to(self.BootStart)
            self._write_phy(jump_bootstart_addr, jump_bootstart_code)


class PIC32MZDevKit(PIC32DevKit):
    _supported = ['PIC32MZ']
    boot_rom_addr = 0x1fc00000
    config_data_addr = 0x1fc00000 | 0xff00


_map = {}


def factory(bootinfo):
    global _map
    if not _map:
        for clsname, cls in globals().items():
            if hasattr(cls, '_supported'):
                for mcu in cls._supported:
                    assert mcu not in _map
                    _map[mcu] = cls
    mcu = bootinfo['McuType']
    if mcu not in _map:
        raise NotImplementedError(f'suporte para {mcu} não implementado')
    return _map[mcu](bootinfo)
