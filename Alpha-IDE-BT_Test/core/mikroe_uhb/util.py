"""Funções utilitárias — portabilidade Python 3."""
import string
import binascii


def hexlify(data):
    return binascii.hexlify(data).decode('ascii')


def maketrans(fromstr, tostr):
    return str.maketrans(fromstr, tostr)


def bord(c):
    if isinstance(c, int):
        return c
    return ord(c)
