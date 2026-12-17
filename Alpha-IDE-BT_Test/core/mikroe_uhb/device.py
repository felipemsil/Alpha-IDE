"""Comunicação HID de baixo nível — Python 3."""
import re
import struct
import logging
from .util import hexlify
from .bootinfo import BootInfo

logger = logging.getLogger(__name__)

HID_buf_size = 64
STX = 0x0f


class Command:
    SYNC = 1
    INFO = 2
    BOOT = 3
    REBOOT = 4
    WRITE = 11
    ERASE = 21

    stx, cmd, addr, counter = 0, 0, 0, 0
    _fmt = '<BBLH'

    @staticmethod
    def from_buf(buf):
        self = Command()
        self.stx, self.cmd, self.addr, self.counter = struct.unpack(
            Command._fmt, buf[:8]
        )
        if self.stx != STX:
            logger.error('stx ausente: ' + hexlify(buf))
        return self

    @staticmethod
    def from_attr(cmd, addr=0, counter=0):
        self = Command()
        self.stx, self.cmd, self.addr, self.counter = STX, cmd, addr, counter
        return self

    def buf(self):
        b = struct.pack(self._fmt, self.stx, self.cmd, self.addr, self.counter)
        return b.ljust(HID_buf_size, b'\x00')

    def send(self, f):
        f.write(b'\x00' + self.buf())

    @staticmethod
    def recv(f):
        return Command.from_buf(f.read(HID_buf_size))

    _map = None

    def _init_map(self):
        if not self._map:
            self._map = {}
            for attr in dir(self):
                value = getattr(self, attr)
                if re.match(r'^[A-Z]+$', attr) and isinstance(value, int):
                    self._map[value] = attr

    def __repr__(self):
        self._init_map()
        return '{}, cmd={}, addr=0x{:08x}, counter=0x{:04x}'.format(
            'stx' if self.stx == STX else 'invalid',
            self._map.get(self.cmd, hex(self.cmd)),
            self.addr, self.counter
        )

    def expect(self, cmd):
        if self.cmd != cmd:
            self._init_map()
            logger.error('Esperava %s, recebeu %d (%s)' % (
                self._map.get(cmd, '?'), self.cmd,
                self._map.get(self.cmd, 'invalid')
            ))
            return False
        return True


class Device:
    bootinfo = None

    def __init__(self, fileObj):
        self.f = fileObj

    def send(self, cmd):
        logger.debug('send cmd: ' + repr(cmd))
        cmd.send(self.f)

    def send_data(self, data):
        logger.debug('send data: ' + hexlify(data))
        self.f.write(b'\x00' + data.ljust(HID_buf_size, b'\xff'))

    def recv(self):
        cmd = Command.recv(self.f)
        logger.debug('recv cmd: ' + repr(cmd))
        return cmd

    def recv_data(self):
        data = self.f.read(HID_buf_size)
        logger.debug('recv data: ' + hexlify(data))
        return data

    def _simple_cmd(self, cmd):
        self.send(Command.from_attr(cmd))
        self.recv().expect(cmd)

    def cmd_sync(self):
        self._simple_cmd(Command.SYNC)

    def cmd_info(self):
        self.send(Command.from_attr(Command.INFO))
        self.bootinfo = BootInfo(self.recv_data())
        return self.bootinfo

    def cmd_boot(self):
        self._simple_cmd(Command.BOOT)

    def cmd_reboot(self):
        self.send(Command.from_attr(Command.REBOOT))

    def program(self, hexf=None, print_info=True, disable_bootloader=False):
        from . import devkit as devkit_mod
        from . import hexfile as hexfile_mod
        bootinfo = self.cmd_info()
        if print_info:
            print(repr(bootinfo))
        if hexf:
            self.cmd_boot()
            self.cmd_sync()
            kit = devkit_mod.factory(bootinfo)
            hexfile_mod.load(hexf, kit)
            kit.fix_bootloader(disable_bootloader)
            kit.transfer(self)
            self.cmd_reboot()
