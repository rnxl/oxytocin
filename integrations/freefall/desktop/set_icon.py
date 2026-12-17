"""Set the Oxytocin icon in its own unsigned Windows executable."""

import ctypes
import struct
import sys
from ctypes import wintypes
from pathlib import Path


def version_info():
    def node(key, value=b"", children=(), *, text=False):
        body = struct.pack("<HHH", 0, len(value) // 2 if text else len(value), int(text)) + (key + "\0").encode("utf-16le")
        body += b"\0" * (-len(body) % 4) + value
        if children:
            body += b"\0" * (-len(body) % 4)
            for child in children:
                body += child + b"\0" * (-len(child) % 4)
        return struct.pack("<H", len(body)) + body[2:]

    labels = {"CompanyName": "rnxl / Hermes and Freefall contributors", "ProductName": "Oxytocin",
              "FileDescription": "Oxytocin - A fork of Hermes Agent", "InternalName": "Oxytocin",
              "OriginalFilename": "Oxytocin.exe", "FileVersion": "0.1.2.0", "ProductVersion": "0.1.2",
              "LegalCopyright": "MIT - rnxl, Nous Research and Freefall contributors"}
    strings = [node(key, (value + "\0").encode("utf-16le"), text=True) for key, value in labels.items()]
    table = node("StringFileInfo", children=[node("040904B0", children=strings, text=True)], text=True)
    translation = node("VarFileInfo", children=[node("Translation", struct.pack("<HH", 1033, 1200))], text=True)
    fixed = struct.pack("<13I", 0xFEEF04BD, 0x10000, 1, 0x20000, 1, 0x20000, 0x3F, 0, 0x40004, 1, 0, 0, 0)
    return node("VS_VERSION_INFO", fixed, [table, translation])


def set_icon(executable: Path, icon: Path):
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.LoadLibraryExW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD]
    api.LoadLibraryExW.restype = ctypes.c_void_p
    api.FreeLibrary.argtypes = [ctypes.c_void_p]
    enum_callback = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ssize_t)
    api.EnumResourceNamesW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, enum_callback, ctypes.c_ssize_t]
    names = []

    def collect(module, kind, name, data):
        names.append(name if name < 65536 else ctypes.wstring_at(name))
        return True

    module = api.LoadLibraryExW(str(executable), None, 2 | 32)
    if not module:
        raise ctypes.WinError(ctypes.get_last_error())
    callback = enum_callback(collect)
    api.EnumResourceNamesW(module, ctypes.c_void_p(14), callback, 0)
    api.FreeLibrary(module)
    api.BeginUpdateResourceW.argtypes = [wintypes.LPCWSTR, wintypes.BOOL]
    api.BeginUpdateResourceW.restype = ctypes.c_void_p
    api.UpdateResourceW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, wintypes.WORD, ctypes.c_void_p, wintypes.DWORD]
    api.EndUpdateResourceW.argtypes = [ctypes.c_void_p, wintypes.BOOL]
    handle = api.BeginUpdateResourceW(str(executable), False)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    committed = False
    try:
        content = icon.read_bytes()
        reserved, kind, count = struct.unpack_from("<HHH", content)
        if reserved != 0 or kind != 1:
            raise ValueError("Not a Windows ICO file")
        group = struct.pack("<HHH", 0, 1, count)
        for index in range(count):
            entry = struct.unpack_from("<BBBBHHII", content, 6 + index * 16)
            width, height, colors, empty, planes, bits, size, offset = entry
            resource_id = 500 + index
            data = ctypes.create_string_buffer(content[offset:offset + size])
            for language in (0, 1033):
                if not api.UpdateResourceW(handle, ctypes.c_void_p(3), ctypes.c_void_p(resource_id), language, data, size):
                    raise ctypes.WinError(ctypes.get_last_error())
            group += struct.pack("<BBBBHHIH", width, height, colors, empty, planes, bits, size, resource_id)
        data = ctypes.create_string_buffer(group)
        for name in names or [1]:
            pointer = ctypes.c_void_p(name) if isinstance(name, int) else ctypes.cast(ctypes.c_wchar_p(name), ctypes.c_void_p)
            for language in (0, 1033):
                if not api.UpdateResourceW(handle, ctypes.c_void_p(14), pointer, language, data, len(group)):
                    raise ctypes.WinError(ctypes.get_last_error())
        version = version_info()
        data = ctypes.create_string_buffer(version)
        for language in (0, 1033):
            if not api.UpdateResourceW(handle, ctypes.c_void_p(16), ctypes.c_void_p(1), language, data, len(version)):
                raise ctypes.WinError(ctypes.get_last_error())
        if not api.EndUpdateResourceW(handle, False):
            raise ctypes.WinError(ctypes.get_last_error())
        committed = True
    finally:
        if not committed:
            api.EndUpdateResourceW(handle, True)


if __name__ == "__main__":
    set_icon(Path(sys.argv[1]), Path(sys.argv[2]))
