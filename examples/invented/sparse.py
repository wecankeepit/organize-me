"""Files of full size that take almost no space. Mac and Linux make them by themselves; Windows has to be told for each file."""
import os

SET_SPARSE = 0x900C4        # FSCTL_SET_SPARSE


def sparse(file):
    """Call it on a file that was just opened for writing, before anything is written. A drive that can't do it keeps the file as it is."""
    if os.name == "nt":
        import ctypes
        import msvcrt
        from ctypes import wintypes
        control = ctypes.WinDLL("kernel32").DeviceIoControl
        control.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
        control(msvcrt.get_osfhandle(file.fileno()), SET_SPARSE, None, 0, None, 0, ctypes.byref(wintypes.DWORD()), None)
    return file
