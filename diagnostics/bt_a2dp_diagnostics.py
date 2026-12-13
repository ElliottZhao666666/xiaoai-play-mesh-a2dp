#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bluetooth A2DP Reconnect & Automated BTVS/Wireshark Diagnostics Suite
Project: xiaoai-play-mesh-a2dp

Zero third-party Python dependencies (standard library only):
  - Route B (Primary) : Core Audio (IMMDeviceEnumerator -> IDeviceTopology -> IKsControl::KsProperty)
  - Route A (Fallback): CreateFileW + DeviceIoControl(IOCTL_KS_PROPERTY) on BthA2dp KS symlink
  - Automated Capture : btvs.exe -Mode Wireshark -Remote on + tshark.exe -i TCP@127.0.0.1:24352
  - Fixed Offline Filter: !(bthci_evt.code == 0x13) and !(bthci_evt.code == 0x11)
    (retains all HCI_CMD/EVT + L2CAP / AVDTP / AVCTP / AVRCP / SDP frames cleanly)
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import datetime as dt
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import uuid
import winreg
import xml.etree.ElementTree as ET


# ============================================================================
# 0. Constants
# ============================================================================
BTP_DOWNLOAD_URL = "https://learn.microsoft.com/en-us/windows-hardware/drivers/bluetooth/testing-btp-setup-package"

CLSCTX_ALL = 0x17
COINIT_MULTITHREADED = 0x0
E_RENDER = 0
DEVICE_STATEMASK_ALL = 0x0000000F

KSPROPERTY_ONESHOT_RECONNECT = 0
KSPROPERTY_ONESHOT_DISCONNECT = 1
KSPROPERTY_TYPE_GET = 0x00000001
IOCTL_KS_PROPERTY = 0x002F0003

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
FILE_ATTRIBUTE_NORMAL = 0x00000080
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010

STATE_MAP = {
    1: "ACTIVE (1)",
    2: "DISABLED (2)",
    4: "NOTPRESENT (4)",
    8: "UNPLUGGED (8)",
}

BDIF_FLAGS = [
    (0x00000001, "BDIF_ADDRESS"),
    (0x00000002, "BDIF_COD"),
    (0x00000004, "BDIF_NAME"),
    (0x00000008, "BDIF_PAIRED"),
    (0x00000010, "BDIF_PERSONAL"),
    (0x00000020, "BDIF_CONNECTED"),
    (0x00000080, "BDIF_SSP_SUPPORTED"),
    (0x00000100, "BDIF_SSP_PAIRED"),
    (0x00000200, "BDIF_SSP_MITM_PROTECTED"),
    (0x00004000, "BDIF_BR"),
]


# ============================================================================
# 1. Win32 / COM Structures & Bindings
# ============================================================================
class GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]

    @classmethod
    def from_str(cls, text: str) -> "GUID":
        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)


class KSPROPERTY(ctypes.Structure):
    _fields_ = [
        ("Set", GUID),
        ("Id", ctypes.c_uint32),
        ("Flags", ctypes.c_uint32),
    ]


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [
        ("fmtid", GUID),
        ("pid", ctypes.c_uint32),
    ]


class PROPVARIANT(ctypes.Structure):
    _fields_ = [
        ("vt", ctypes.c_uint16),
        ("r1", ctypes.c_uint16),
        ("r2", ctypes.c_uint16),
        ("r3", ctypes.c_uint16),
        ("p1", ctypes.c_void_p),
        ("p2", ctypes.c_void_p),
    ]


class DEVPROPKEY(ctypes.Structure):
    _fields_ = [
        ("fmtid", GUID),
        ("pid", ctypes.c_uint32),
    ]


class SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ("cbSize", ctypes.c_uint32),
        ("InterfaceClassGuid", GUID),
        ("Flags", ctypes.c_uint32),
        ("Reserved", ctypes.c_size_t),
    ]


CLSID_MMDeviceEnumerator = GUID.from_str("BCDE0395-E52F-467C-8E3D-C4579291692E")
IID_IMMDeviceEnumerator = GUID.from_str("A95664D2-9614-4F35-A746-DE8DB63617E6")
IID_IDeviceTopology = GUID.from_str("2A07407E-6497-4A18-9787-32F79BD0D98F")
IID_IPart = GUID.from_str("AE2DE0E4-5BCA-4F2D-AA46-5D13F8FDB3A9")
IID_IKsControl = GUID.from_str("28F54685-06FD-11D2-B27A-00A0C9223196")
KSPROPSETID_BtAudio = GUID.from_str("7FA06C40-B8F6-4C7E-8556-E8C33A12E54D")
KSCATEGORY_AUDIO = GUID.from_str("6994AD04-93EF-11D0-A3CC-00A0C9223196")

PKEY_Device_FriendlyName = PROPERTYKEY(
    GUID.from_str("A45C254E-DF1C-4EFD-8020-67D146A850E0"), 14
)
PKEY_DeviceInterface_FriendlyName = PROPERTYKEY(
    GUID.from_str("026E516E-B814-414B-83CD-856D6FEF4822"), 2
)
DEVPKEY_Bluetooth_DeviceFlags = DEVPROPKEY(
    GUID.from_str("2BD67D8B-8BEB-48D5-87E0-6CDA3428040A"), 3
)

ole32 = ctypes.WinDLL("ole32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
setupapi = ctypes.WinDLL("setupapi", use_last_error=True)
cfgmgr32 = ctypes.WinDLL("cfgmgr32", use_last_error=True)

ole32.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
ole32.CoInitializeEx.restype = ctypes.c_int32
ole32.CoUninitialize.argtypes = []
ole32.CoUninitialize.restype = None
ole32.CoCreateInstance.argtypes = [
    ctypes.POINTER(GUID), ctypes.c_void_p, ctypes.c_uint32,
    ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p),
]
ole32.CoCreateInstance.restype = ctypes.c_int32
ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
ole32.CoTaskMemFree.restype = None
ole32.PropVariantClear.argtypes = [ctypes.POINTER(PROPVARIANT)]
ole32.PropVariantClear.restype = ctypes.c_int32

kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
    wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
]
kernel32.CreateFileW.restype = wintypes.HANDLE
kernel32.DeviceIoControl.argtypes = [
    wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
    ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
]
kernel32.DeviceIoControl.restype = wintypes.BOOL
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.CloseHandle.restype = wintypes.BOOL

setupapi.SetupDiGetClassDevsW.argtypes = [
    ctypes.POINTER(GUID), wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD
]
setupapi.SetupDiGetClassDevsW.restype = wintypes.HANDLE
setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
    wintypes.HANDLE, ctypes.c_void_p, ctypes.POINTER(GUID),
    wintypes.DWORD, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA),
]
setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
    wintypes.HANDLE, ctypes.POINTER(SP_DEVICE_INTERFACE_DATA), ctypes.c_void_p,
    wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p,
]
setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]
setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

cfgmgr32.CM_Locate_DevNodeW.argtypes = [ctypes.POINTER(ctypes.c_uint32), wintypes.LPCWSTR, ctypes.c_uint32]
cfgmgr32.CM_Locate_DevNodeW.restype = ctypes.c_uint32
cfgmgr32.CM_Get_DevNode_Status.argtypes = [
    ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32, ctypes.c_uint32
]
cfgmgr32.CM_Get_DevNode_Status.restype = ctypes.c_uint32
cfgmgr32.CM_Get_DevNode_PropertyW.argtypes = [
    ctypes.c_uint32, ctypes.POINTER(DEVPROPKEY), ctypes.POINTER(ctypes.c_uint32),
    ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32), ctypes.c_uint32,
]
cfgmgr32.CM_Get_DevNode_PropertyW.restype = ctypes.c_uint32


def com_vtable_fn(obj_ptr: int, index: int, restype, *argtypes):
    vtable = ctypes.cast(obj_ptr, ctypes.POINTER(ctypes.c_void_p))[0]
    fn_ptr = ctypes.cast(vtable, ctypes.POINTER(ctypes.c_void_p))[index]
    return ctypes.WINFUNCTYPE(restype, ctypes.c_void_p, *argtypes)(fn_ptr)


def com_release(ptr: int | None) -> None:
    if ptr:
        try:
            com_vtable_fn(ptr, 2, ctypes.c_uint32)(ptr)
        except Exception:
            pass


def com_query_interface(ptr: int, iid: GUID) -> int | None:
    out = ctypes.c_void_p()
    fn = com_vtable_fn(ptr, 0, ctypes.c_int32, ctypes.POINTER(GUID), ctypes.POINTER(ctypes.c_void_p))
    hr = fn(ptr, ctypes.byref(iid), ctypes.byref(out))
    return out.value if hr == 0 and out.value else None


def read_cotaskmem_wstr(ptr: ctypes.c_void_p) -> str | None:
    if not ptr or not ptr.value:
        return None
    try:
        return ctypes.wstring_at(ptr.value)
    finally:
        ole32.CoTaskMemFree(ptr)


def normalize_mac(text: str) -> str:
    h = re.sub(r"[:\-\s]", "", (text or "").strip()).upper()
    return h if re.fullmatch(r"[0-9A-F]{12}", h) else ""


def format_mac(hex12: str) -> str:
    if len(hex12) != 12:
        return hex12
    return ":".join(hex12[i : i + 2] for i in range(0, 12, 2)).upper()


def format_hr(hr: int) -> str:
    u32 = hr & 0xFFFFFFFF
    try:
        msg = ctypes.FormatError(hr).strip()
    except Exception:
        msg = ""
    return f"0x{u32:08X}" + (f" ({msg})" if msg else "")


def format_win32(err: int) -> str:
    try:
        msg = ctypes.FormatError(err).strip()
    except Exception:
        msg = ""
    return f"{err}" + (f" ({msg})" if msg else "")


def state_to_str(state: int) -> str:
    return STATE_MAP.get(state, f"UNKNOWN ({state})")


def decode_bdif_flags(flags: int) -> str:
    names = [name for bit, name in BDIF_FLAGS if (flags & bit) != 0]
    return f"0x{flags:08X} [{'|'.join(names)}]"


def filetime_to_str(ft: int) -> str:
    if not ft or ft <= 0:
        return str(ft)
    try:
        us = (ft - 116444736000000000) / 10.0
        dt_utc = dt.datetime(1970, 1, 1, tzinfo=dt.timezone.utc) + dt.timedelta(microseconds=us)
        return dt_utc.astimezone().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    except Exception:
        return str(ft)


def is_admin() -> bool:
    try:
        return bool(shell32.IsUserAnAdmin())
    except Exception:
        return False


# ============================================================================
# 2. Core Audio & KS Interop Layer
# ============================================================================
class ComSession:
    def __init__(self) -> None:
        self._hr = -1

    def __enter__(self) -> "ComSession":
        self._hr = ole32.CoInitializeEx(None, COINIT_MULTITHREADED)
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._hr in (0, 1):
            ole32.CoUninitialize()


def _create_mmdevice_enumerator() -> tuple[int, int]:
    out = ctypes.c_void_p()
    hr = ole32.CoCreateInstance(
        ctypes.byref(CLSID_MMDeviceEnumerator),
        None,
        CLSCTX_ALL,
        ctypes.byref(IID_IMMDeviceEnumerator),
        ctypes.byref(out),
    )
    return hr, (out.value or 0)


def _read_friendly_name(dev_ptr: int) -> str:
    store_ptr = ctypes.c_void_p()
    try:
        # IMMDevice::OpenPropertyStore (vtable 4)
        fn_ops = com_vtable_fn(dev_ptr, 4, ctypes.c_int32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))
        if fn_ops(dev_ptr, 0, ctypes.byref(store_ptr)) != 0 or not store_ptr.value:
            return ""
        # IPropertyStore::GetValue (vtable 5)
        fn_gv = com_vtable_fn(
            store_ptr.value, 5, ctypes.c_int32, ctypes.POINTER(PROPERTYKEY), ctypes.POINTER(PROPVARIANT)
        )
        for key in (PKEY_Device_FriendlyName, PKEY_DeviceInterface_FriendlyName):
            pv = PROPVARIANT()
            if fn_gv(store_ptr.value, ctypes.byref(key), ctypes.byref(pv)) == 0:
                try:
                    if pv.vt == 31 and pv.p1:  # VT_LPWSTR
                        val = ctypes.wstring_at(pv.p1)
                        if val:
                            return val
                finally:
                    ole32.PropVariantClear(ctypes.byref(pv))
    except Exception:
        pass
    finally:
        com_release(store_ptr.value)
    return ""


def _read_topology_connected_device_id(ep_ptr: int) -> str | None:
    topo_ptr = ctypes.c_void_p()
    conn_ptr = ctypes.c_void_p()
    peer_conn_ptr = ctypes.c_void_p()
    part_ptr = None
    peer_topo_ptr = ctypes.c_void_p()
    try:
        fn_act = com_vtable_fn(
            ep_ptr, 3, ctypes.c_int32, ctypes.POINTER(GUID), ctypes.c_uint32,
            ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
        )
        if fn_act(ep_ptr, ctypes.byref(IID_IDeviceTopology), CLSCTX_ALL, None, ctypes.byref(topo_ptr)) != 0 or not topo_ptr.value:
            return None

        cnt = ctypes.c_uint32()
        if com_vtable_fn(topo_ptr.value, 3, ctypes.c_int32, ctypes.POINTER(ctypes.c_uint32))(topo_ptr.value, ctypes.byref(cnt)) != 0 or cnt.value == 0:
            return None

        if com_vtable_fn(topo_ptr.value, 4, ctypes.c_int32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))(topo_ptr.value, 0, ctypes.byref(conn_ptr)) != 0 or not conn_ptr.value:
            return None

        wstr = ctypes.c_void_p()
        if com_vtable_fn(conn_ptr.value, 10, ctypes.c_int32, ctypes.POINTER(ctypes.c_void_p))(conn_ptr.value, ctypes.byref(wstr)) == 0 and wstr.value:
            val = read_cotaskmem_wstr(wstr)
            if val:
                return val

        if com_vtable_fn(conn_ptr.value, 8, ctypes.c_int32, ctypes.POINTER(ctypes.c_void_p))(conn_ptr.value, ctypes.byref(peer_conn_ptr)) == 0 and peer_conn_ptr.value:
            part_ptr = com_query_interface(peer_conn_ptr.value, IID_IPart)
            if part_ptr:
                if com_vtable_fn(part_ptr, 12, ctypes.c_int32, ctypes.POINTER(ctypes.c_void_p))(part_ptr, ctypes.byref(peer_topo_ptr)) == 0 and peer_topo_ptr.value:
                    wstr2 = ctypes.c_void_p()
                    if com_vtable_fn(peer_topo_ptr.value, 8, ctypes.c_int32, ctypes.POINTER(ctypes.c_void_p))(peer_topo_ptr.value, ctypes.byref(wstr2)) == 0 and wstr2.value:
                        return read_cotaskmem_wstr(wstr2)
    finally:
        com_release(peer_topo_ptr.value)
        com_release(part_ptr)
        com_release(peer_conn_ptr.value)
        com_release(conn_ptr.value)
        com_release(topo_ptr.value)
    return None


def strip_prefix_to_ks_path(topo_dev_id: str | None) -> str | None:
    if not topo_dev_id:
        return None
    idx = topo_dev_id.lower().find("\\\\?\\")
    return topo_dev_id[idx:] if idx >= 0 else topo_dev_id


def enumerate_bt_a2dp_endpoints_readonly() -> list[dict]:
    """100% 只读枚举本机所有已配对蓝牙 A2DP Sink 音频端点。"""
    endpoints: list[dict] = []
    mac_re = re.compile(r"&([0-9a-fA-F]{12})_c[0-9a-fA-F]{8}", re.IGNORECASE)
    vp_re = re.compile(r"(vid&[0-9a-fA-F]+_pid&[0-9a-fA-F]+)", re.IGNORECASE)

    with ComSession():
        hr, enum_ptr = _create_mmdevice_enumerator()
        if hr != 0 or not enum_ptr:
            return endpoints
        col_ptr = ctypes.c_void_p()
        try:
            fn_enum = com_vtable_fn(
                enum_ptr, 3, ctypes.c_int32, ctypes.c_int32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p)
            )
            if fn_enum(enum_ptr, E_RENDER, DEVICE_STATEMASK_ALL, ctypes.byref(col_ptr)) != 0 or not col_ptr.value:
                return endpoints

            cnt = ctypes.c_uint32()
            fn_cnt = com_vtable_fn(col_ptr.value, 3, ctypes.c_int32, ctypes.POINTER(ctypes.c_uint32))
            fn_item = com_vtable_fn(col_ptr.value, 4, ctypes.c_int32, ctypes.c_uint32, ctypes.POINTER(ctypes.c_void_p))
            if fn_cnt(col_ptr.value, ctypes.byref(cnt)) != 0:
                return endpoints

            for i in range(cnt.value):
                dev_ptr = ctypes.c_void_p()
                if fn_item(col_ptr.value, i, ctypes.byref(dev_ptr)) != 0 or not dev_ptr.value:
                    continue
                try:
                    conn_id = _read_topology_connected_device_id(dev_ptr.value)
                    if not conn_id:
                        continue
                    low = conn_id.lower()
                    if "bthenum" not in low or "0000110b" not in low:
                        continue

                    id_wstr = ctypes.c_void_p()
                    ep_id = (
                        read_cotaskmem_wstr(id_wstr)
                        if com_vtable_fn(dev_ptr.value, 5, ctypes.c_int32, ctypes.POINTER(ctypes.c_void_p))(dev_ptr.value, ctypes.byref(id_wstr)) == 0
                        else ""
                    )
                    st = ctypes.c_uint32()
                    com_vtable_fn(dev_ptr.value, 6, ctypes.c_int32, ctypes.POINTER(ctypes.c_uint32))(dev_ptr.value, ctypes.byref(st))

                    m_mac = mac_re.search(conn_id)
                    mac_raw = m_mac.group(1).upper() if m_mac else ""
                    m_vp = vp_re.search(conn_id)
                    vid_pid = m_vp.group(1).lower() if m_vp else ""

                    endpoints.append(
                        {
                            "endpoint_id": ep_id,
                            "friendly_name": _read_friendly_name(dev_ptr.value),
                            "mac_raw": mac_raw,
                            "mac_formatted": format_mac(mac_raw),
                            "vid_pid": vid_pid,
                            "state": st.value,
                            "state_name": state_to_str(st.value),
                            "connected_device_id": conn_id,
                            "derived_ks_path": strip_prefix_to_ks_path(conn_id),
                        }
                    )
                finally:
                    com_release(dev_ptr.value)
        finally:
            com_release(col_ptr.value)
            com_release(enum_ptr)
    return endpoints


def get_endpoint_state_readonly(endpoint_id: str) -> int:
    with ComSession():
        hr, enum_ptr = _create_mmdevice_enumerator()
        if hr != 0 or not enum_ptr:
            return 0
        dev_ptr = ctypes.c_void_p()
        try:
            fn_gdev = com_vtable_fn(enum_ptr, 5, ctypes.c_int32, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p))
            if fn_gdev(enum_ptr, endpoint_id, ctypes.byref(dev_ptr)) == 0 and dev_ptr.value:
                st = ctypes.c_uint32()
                if com_vtable_fn(dev_ptr.value, 6, ctypes.c_int32, ctypes.POINTER(ctypes.c_uint32))(dev_ptr.value, ctypes.byref(st)) == 0:
                    return st.value
        finally:
            com_release(dev_ptr.value)
            com_release(enum_ptr)
    return 0


def enumerate_ks_audio_paths_readonly(target_mac: str) -> list[str]:
    mac_norm = normalize_mac(target_mac).lower()
    paths: list[str] = []
    if not mac_norm:
        return paths
    cls = GUID.from_str("6994AD04-93EF-11D0-A3CC-00A0C9223196")
    h_info = setupapi.SetupDiGetClassDevsW(ctypes.byref(cls), None, None, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE)
    if not h_info or h_info == INVALID_HANDLE_VALUE:
        return paths
    try:
        idx = 0
        cb_detail = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
        while True:
            if_data = SP_DEVICE_INTERFACE_DATA()
            if_data.cbSize = ctypes.sizeof(SP_DEVICE_INTERFACE_DATA)
            if not setupapi.SetupDiEnumDeviceInterfaces(h_info, None, ctypes.byref(cls), idx, ctypes.byref(if_data)):
                break
            idx += 1
            req_size = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(h_info, ctypes.byref(if_data), None, 0, ctypes.byref(req_size), None)
            if req_size.value == 0:
                continue
            buf = ctypes.create_string_buffer(req_size.value)
            ctypes.memmove(buf, ctypes.byref(ctypes.c_uint32(cb_detail)), 4)
            dummy = wintypes.DWORD(0)
            if setupapi.SetupDiGetDeviceInterfaceDetailW(h_info, ctypes.byref(if_data), buf, req_size.value, ctypes.byref(dummy), None):
                dev_path = ctypes.wstring_at(ctypes.addressof(buf) + 4)
                low = dev_path.lower()
                if mac_norm in low and "0000110b" in low:
                    paths.append(dev_path if low.endswith("\\src") else (dev_path + "\\SRC"))
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(h_info)
    return paths


def trigger_route_b_ikscontrol(endpoint_id: str) -> dict:
    t0 = time.perf_counter()
    res = {
        "route": "RouteB-IKsControl", "success": False, "hr": 0, "win32": 0,
        "bytes_returned": 0, "elapsed_ms": 0, "target_path": endpoint_id, "detail": "",
    }
    with ComSession():
        hr, enum_ptr = _create_mmdevice_enumerator()
        if hr != 0 or not enum_ptr:
            res["hr"] = hr
            res["detail"] = f"CoCreateInstance failed: {format_hr(hr)}"
            res["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
            return res

        ep_ptr = ctypes.c_void_p()
        adapter_ptr = ctypes.c_void_p()
        ks_ptr = ctypes.c_void_p()
        try:
            fn_gdev = com_vtable_fn(enum_ptr, 5, ctypes.c_int32, wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_void_p))
            hr = fn_gdev(enum_ptr, endpoint_id, ctypes.byref(ep_ptr))
            if hr != 0 or not ep_ptr.value:
                res["hr"] = hr
                res["detail"] = f"GetDevice(endpoint) failed: {format_hr(hr)}"
                return res

            adapter_id = _read_topology_connected_device_id(ep_ptr.value)
            if not adapter_id:
                res["hr"] = -2147023728
                res["detail"] = "IDeviceTopology.GetDeviceIdConnectedTo returned empty."
                return res
            res["target_path"] = adapter_id

            hr = fn_gdev(enum_ptr, adapter_id, ctypes.byref(adapter_ptr))
            if hr != 0 or not adapter_ptr.value:
                res["hr"] = hr
                res["detail"] = f"GetDevice(adapterTopoId) failed: {format_hr(hr)}"
                return res

            fn_act = com_vtable_fn(
                adapter_ptr.value, 3, ctypes.c_int32, ctypes.POINTER(GUID),
                ctypes.c_uint32, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p),
            )
            hr = fn_act(adapter_ptr.value, ctypes.byref(IID_IKsControl), CLSCTX_ALL, None, ctypes.byref(ks_ptr))
            if hr != 0 or not ks_ptr.value:
                res["hr"] = hr
                res["detail"] = f"Activate(IID_IKsControl) failed: {format_hr(hr)}"
                return res

            prop = KSPROPERTY(Set=KSPROPSETID_BtAudio, Id=KSPROPERTY_ONESHOT_RECONNECT, Flags=KSPROPERTY_TYPE_GET)
            bytes_ret = ctypes.c_uint32(0)
            fn_ksp = com_vtable_fn(
                ks_ptr.value, 3, ctypes.c_int32, ctypes.POINTER(KSPROPERTY), ctypes.c_uint32,
                ctypes.c_void_p, ctypes.c_uint32, ctypes.POINTER(ctypes.c_uint32),
            )
            hr = fn_ksp(ks_ptr.value, ctypes.byref(prop), ctypes.sizeof(KSPROPERTY), None, 0, ctypes.byref(bytes_ret))
            res["hr"] = hr
            res["bytes_returned"] = bytes_ret.value
            res["success"] = hr == 0
            res["detail"] = "OK" if hr == 0 else f"IKsControl::KsProperty failed: {format_hr(hr)}"
        finally:
            res["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
            com_release(ks_ptr.value)
            com_release(adapter_ptr.value)
            com_release(ep_ptr.value)
            com_release(enum_ptr)
    return res


def trigger_route_a_deviceiocontrol(ks_path: str) -> dict:
    t0 = time.perf_counter()
    res = {
        "route": "RouteA-DeviceIoControl", "success": False, "hr": 0, "win32": 0,
        "bytes_returned": 0, "elapsed_ms": 0, "target_path": ks_path, "detail": "",
    }
    h_dev = INVALID_HANDLE_VALUE
    try:
        used_acc = 0
        last_err = 0
        for acc in (GENERIC_READ | GENERIC_WRITE, GENERIC_READ, 0):
            h = kernel32.CreateFileW(ks_path, acc, FILE_SHARE_READ | FILE_SHARE_WRITE, None, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, None)
            if h and h != INVALID_HANDLE_VALUE:
                h_dev = h
                used_acc = acc
                break
            last_err = ctypes.get_last_error()

        if not h_dev or h_dev == INVALID_HANDLE_VALUE:
            res["win32"] = last_err
            res["hr"] = (0x80070000 | (last_err & 0xFFFF)) - 0x100000000
            res["detail"] = f"CreateFileW failed: Win32={format_win32(last_err)}"
            return res

        prop = KSPROPERTY(Set=KSPROPSETID_BtAudio, Id=KSPROPERTY_ONESHOT_RECONNECT, Flags=KSPROPERTY_TYPE_GET)
        bytes_ret = wintypes.DWORD(0)
        ok = kernel32.DeviceIoControl(
            h_dev, IOCTL_KS_PROPERTY, ctypes.byref(prop), ctypes.sizeof(KSPROPERTY),
            None, 0, ctypes.byref(bytes_ret), None,
        )
        res["bytes_returned"] = bytes_ret.value
        if ok:
            res["success"] = True
            res["detail"] = f"OK (DesiredAccess=0x{used_acc:08X})"
        else:
            err = ctypes.get_last_error()
            res["win32"] = err
            res["hr"] = (0x80070000 | (err & 0xFFFF)) - 0x100000000
            res["detail"] = f"DeviceIoControl failed: Win32={format_win32(err)}"
    finally:
        res["elapsed_ms"] = int((time.perf_counter() - t0) * 1000)
        if h_dev and h_dev != INVALID_HANDLE_VALUE:
            kernel32.CloseHandle(h_dev)
    return res


# ============================================================================
# 3. Read-Only Registry / PnP / Event Log Diagnostics
# ============================================================================
def _reg_get_value(root, subkey: str, name: str):
    try:
        with winreg.OpenKey(root, subkey, 0, winreg.KEY_READ) as k:
            val, _ = winreg.QueryValueEx(k, name)
            return val
    except OSError:
        return None


def _get_pnp_bt_nodes_readonly(target_mac: str) -> list[dict]:
    mac_up = normalize_mac(target_mac)
    nodes: list[dict] = []
    if not mac_up:
        return nodes
    bthenum_root = r"SYSTEM\CurrentControlSet\Enum\BTHENUM"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, bthenum_root, 0, winreg.KEY_READ) as k_root:
            i = 0
            while True:
                try:
                    sub1 = winreg.EnumKey(k_root, i)
                    i += 1
                except OSError:
                    break
                with winreg.OpenKey(k_root, sub1, 0, winreg.KEY_READ) as k1:
                    j = 0
                    while True:
                        try:
                            sub2 = winreg.EnumKey(k1, j)
                            j += 1
                        except OSError:
                            break
                        inst_id = f"BTHENUM\\{sub1}\\{sub2}"
                        if mac_up not in inst_id.upper():
                            continue
                        sub_path = f"{bthenum_root}\\{sub1}\\{sub2}"
                        svc = _reg_get_value(winreg.HKEY_LOCAL_MACHINE, sub_path, "Service") or ""

                        dev_inst = ctypes.c_uint32(0)
                        present = cfgmgr32.CM_Locate_DevNodeW(ctypes.byref(dev_inst), inst_id, 0) == 0
                        status_str = "NotPresent"
                        flags_str = "N/A"
                        if present:
                            st = ctypes.c_uint32(0)
                            prob = ctypes.c_uint32(0)
                            if cfgmgr32.CM_Get_DevNode_Status(ctypes.byref(st), ctypes.byref(prob), dev_inst.value, 0) == 0:
                                status_str = "OK" if prob.value == 0 else f"Problem=0x{prob.value:X}"
                            ptype = ctypes.c_uint32(0)
                            fbuf = ctypes.c_uint32(0)
                            fsize = ctypes.c_uint32(4)
                            if cfgmgr32.CM_Get_DevNode_PropertyW(
                                dev_inst.value, ctypes.byref(DEVPKEY_Bluetooth_DeviceFlags),
                                ctypes.byref(ptype), ctypes.byref(fbuf), ctypes.byref(fsize), 0,
                            ) == 0:
                                flags_str = decode_bdif_flags(fbuf.value)

                        nodes.append(
                            {"instance_id": inst_id, "present": present, "status": status_str, "service": svc, "flags": flags_str}
                        )
    except OSError:
        pass
    return nodes


def collect_baseline_snapshot_lines(ep: dict, ks_candidates: list[str]) -> list[str]:
    lines: list[str] = []
    mac_raw = ep["mac_raw"]
    mac_low = mac_raw.lower()

    lines.append(f"Timestamp           : {dt.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S.%f')[:-3]}")
    lines.append(f"Python              : {sys.version.split()[0]} ({ctypes.sizeof(ctypes.c_void_p)*8}-bit)")
    lines.append(f"Privilege           : {'Administrator' if is_admin() else 'Standard User'}")
    lines.append(f"Target Device       : {ep['friendly_name'] or '(unnamed)'} ({ep['mac_formatted']})")
    live_st = get_endpoint_state_readonly(ep["endpoint_id"])
    lines.append(f"CoreAudio Endpoint  : {ep['endpoint_id']}")
    lines.append(f"CoreAudio State     : {state_to_str(live_st)}")
    lines.append(f"Topology Adapter ID : {ep['connected_device_id']}")

    lines.append("KS Symlink Candidates:")
    for idx, p in enumerate(ks_candidates, 1):
        lines.append(f"  [{idx}] {p}")

    bth_sub = rf"SYSTEM\CurrentControlSet\Services\BTHPORT\Parameters\Devices\{mac_low}"
    name_raw = _reg_get_value(winreg.HKEY_LOCAL_MACHINE, bth_sub, "Name")
    if name_raw is not None:
        name_str = name_raw.rstrip(b"\x00").decode("utf-8", errors="replace") if isinstance(name_raw, bytes) else str(name_raw)
        fn_raw = _reg_get_value(winreg.HKEY_LOCAL_MACHINE, bth_sub, "FriendlyName")
        fn_str = fn_raw.hex().upper() if isinstance(fn_raw, bytes) else str(fn_raw)
        fp_ts = _reg_get_value(winreg.HKEY_LOCAL_MACHINE, bth_sub, "FingerprintTimestamp")
        fp_str = _reg_get_value(winreg.HKEY_LOCAL_MACHINE, bth_sub, "FingerprintString")
        lines.append(f"BTHPORT Name        : {name_str}")
        lines.append(f"BTHPORT FriendlyName: {fn_str}")
        lines.append(f"BTHPORT FingerprintT: {filetime_to_str(fp_ts) if isinstance(fp_ts, int) else fp_ts}")
        lines.append(f"BTHPORT FingerprintS: {fp_str}")

    nodes = _get_pnp_bt_nodes_readonly(mac_raw)
    lines.append(f"PnP BTHENUM Devices ({len(nodes)} matched):")
    for n in nodes:
        lines.append(f"  - [{n['status']} | Present={n['present']}] Svc={n['service'] or '(none)'} | Flags={n['flags']} | Id={n['instance_id']}")
    return lines


def collect_event_log_delta(win_start: dt.datetime, win_end: dt.datetime, mac_raw: str) -> list[str]:
    start_utc = win_start.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    end_utc = win_end.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.999Z")
    xpath = f"*[System[TimeCreated[@SystemTime>='{start_utc}' and @SystemTime<='{end_utc}']]]"

    channels = [
        "Microsoft-Windows-Audio/Operational",
        "Microsoft-Windows-DeviceSetupManager/Admin",
        "Microsoft-Windows-Kernel-PnP/Configuration",
        "Microsoft-Windows-Kernel-PnP/Device Management",
        "System",
    ]
    records: list[tuple[str, str]] = []
    ns_re = re.compile(r"""\s+xmlns=['"][^'"]+['"]""")

    for ch in channels:
        try:
            p = subprocess.run(["wevtutil", "qe", ch, f"/q:{xpath}", "/f:xml", "/uni:true"], capture_output=True, timeout=10)
            raw = p.stdout.decode("utf-16", errors="replace").lstrip("\ufeff").strip()
            if not raw:
                continue
            root = ET.fromstring("<Events>" + ns_re.sub("", raw) + "</Events>")
            short_ch = ch.replace("Microsoft-Windows-", "")
            for ev in root.findall("Event"):
                sys_el = ev.find("System")
                if sys_el is None:
                    continue
                prov = sys_el.find("Provider").attrib.get("Name", "") if sys_el.find("Provider") is not None else ""
                eid = sys_el.findtext("EventID", default="")
                tc_raw = sys_el.find("TimeCreated").attrib.get("SystemTime", "") if sys_el.find("TimeCreated") is not None else ""
                try:
                    tc_dt = dt.datetime.fromisoformat(tc_raw.replace("Z", "+00:00")).astimezone()
                    tc_str = tc_dt.strftime("%H:%M:%S.%f")[:-3]
                    sort_key = tc_dt.isoformat()
                except Exception:
                    tc_str, sort_key = tc_raw, tc_raw

                ed = ev.find("EventData")
                pairs = []
                if ed is not None:
                    for d in ed.findall("Data"):
                        k, v = d.attrib.get("Name", ""), (d.text or "").strip()
                        if k:
                            pairs.append(f"{k}={v}")
                        elif v:
                            pairs.append(v)
                detail = " | ".join(pairs)
                if ch == "System":
                    hay = (prov + " " + detail).lower()
                    if not any(tok in hay for tok in ("bth", "bluetooth", "audio", "pnp", mac_raw.lower(), "a2dp", "avrcp")):
                        continue
                records.append((sort_key, f"  [{tc_str}] [{short_ch}] {prov.replace('Microsoft-Windows-', '')} ({eid}): {detail}"))
        except Exception:
            continue

    records.sort(key=lambda x: x[0])
    return [f"Window: {win_start.strftime('%Y-%m-%d %H:%M:%S')} -> {win_end.strftime('%Y-%m-%d %H:%M:%S')} | Events: {len(records)}"] + [l for _, l in records]


# ============================================================================
# 4. Environment Check & Capture Pipeline Utilities
# ============================================================================
def find_btvs_exe(hint: str = "") -> str | None:
    if hint and os.path.isfile(hint):
        return hint
    btp_root = Path(r"C:\BTP")
    if btp_root.is_dir():
        for p in sorted(btp_root.rglob("btvs.exe"), reverse=True):
            return str(p)
    return shutil.which("btvs.exe")


def find_tshark_exe(hint: str = "") -> str | None:
    if hint and os.path.isfile(hint):
        return hint
    for c in (r"C:\Program Files\Wireshark\tshark.exe", r"C:\Program Files (x86)\Wireshark\tshark.exe"):
        if os.path.isfile(c):
            return c
    return shutil.which("tshark.exe")


def get_tcp_listen_pids(port: int) -> list[int]:
    pids: list[int] = []
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5).stdout
        pat = re.compile(rf"^\s*TCP\s+\S+:{port}\s+\S+\s+LISTENING\s+(\d+)\s*$", re.IGNORECASE)
        for line in out.splitlines():
            m = pat.match(line)
            if m:
                pids.append(int(m.group(1)))
    except Exception:
        pass
    return pids


def is_pid_alive(pid: int) -> bool:
    try:
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5).stdout
        return str(pid) in out
    except Exception:
        return False


def read_device_conf_mac() -> str:
    here = Path(__file__).resolve().parent
    for cand in (here.parent / "device.conf", here / "device.conf"):
        if cand.is_file():
            for raw in cand.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw.strip()
                if not line or line.startswith("#") or line.startswith(";"):
                    continue
                m = re.match(r"^MAC\s*=\s*(.+)$", line, re.IGNORECASE)
                mac = normalize_mac(m.group(1) if m else line)
                if mac:
                    return mac
    return ""


def select_target_endpoint(cli_mac: str, non_interactive: bool = False) -> dict | None:
    endpoints = enumerate_bt_a2dp_endpoints_readonly()
    if not endpoints:
        print("[错误] 未检测到任何已配对的蓝牙 A2DP 音频设备。请先在蓝牙音频模式下完成一次配对。")
        return None

    target_mac = normalize_mac(cli_mac) or read_device_conf_mac()
    if target_mac:
        for ep in endpoints:
            if ep["mac_raw"] == target_mac:
                return ep
        print(f"[错误] 未在已配对 A2DP 端点中匹配到 MAC: {format_mac(target_mac)}")
        return None

    xiaoai = [
        ep for ep in endpoints
        if re.search(r"小爱|XiaoAi|\bMi\s+AI\b", ep["friendly_name"] or "", re.IGNORECASE)
        or ep["vid_pid"] == "vid&000100e0_pid&1200"
    ]
    if len(xiaoai) == 1:
        return xiaoai[0]
    if len(endpoints) == 1:
        return endpoints[0]
    if non_interactive:
        return endpoints[0]

    print("检测到多个已配对蓝牙 A2DP 音频设备，请选择目标设备（或输入 MAC 地址）:")
    for idx, ep in enumerate(endpoints, 1):
        print(f"  [{idx}] {ep['friendly_name'] or '(未命名蓝牙音频)'} | MAC: {ep['mac_formatted']} | 状态: {ep['state_name']}")
    sel = input("请输入编号或 MAC（直接回车取消）: ").strip()
    if not sel:
        return None
    if sel.isdigit() and 1 <= int(sel) <= len(endpoints):
        return endpoints[int(sel) - 1]
    mac = normalize_mac(sel)
    for ep in endpoints:
        if ep["mac_raw"] == mac:
            return ep
    print("[错误] 无效选择或未匹配到对应设备。")
    return None


# ============================================================================
# 5. Logger & Test Runner
# ============================================================================
class RunLogger:
    def __init__(self, log_path: Path) -> None:
        self.log_path = log_path
        self.log_path.write_text("", encoding="utf-8-sig")

    def log(self, msg: str, raw: bool = False) -> None:
        line = msg if raw else f"[{dt.datetime.now().strftime('%H:%M:%S.%f')[:-3]}] {msg}"
        print(line, flush=True)
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(line + "\n")


def run_reconnect_loop(logger: RunLogger, route_name: str, target_param: str, ep_id: str, retries: int, delay_ms: int, poll_ms: int) -> bool:
    logger.log(f"--- Starting {route_name} ---")
    for attempt in range(1, retries + 1):
        logger.log(f"[{route_name}] Attempt {attempt}/{retries} -> Calling KSPROPERTY_ONESHOT_RECONNECT...")
        res = trigger_route_b_ikscontrol(target_param) if route_name == "RouteB-IKsControl" else trigger_route_a_deviceiocontrol(target_param)
        logger.log(
            f"[{route_name}] Attempt {attempt}/{retries} Result: Success={res['success']} | "
            f"HRESULT={format_hr(res['hr'])} | Win32={res['win32']} | Elapsed={res['elapsed_ms']}ms | Detail={res['detail']}"
        )

        st = get_endpoint_state_readonly(ep_id)
        t_poll = time.perf_counter()
        while st != 1 and (time.perf_counter() - t_poll) * 1000 < poll_ms:
            time.sleep(0.2)
            st = get_endpoint_state_readonly(ep_id)
        logger.log(f"[{route_name}] Attempt {attempt}/{retries} Post-Call State: {state_to_str(st)} (polled {int((time.perf_counter()-t_poll)*1000)}ms)")

        if st == 1:
            logger.log(f"[{route_name}] SUCCESS! 端点已跃迁至 ACTIVE (1)，提前结束重试。")
            return True
        if attempt < retries and delay_ms > 0:
            time.sleep(delay_ms / 1000.0)
    return False


def execute_mode(args: argparse.Namespace, target_ep: dict) -> int:
    btvs_exe = find_btvs_exe(args.btvs_path)
    tshark_exe = find_tshark_exe(args.tshark_path)

    ks_candidates: list[str] = []
    if target_ep.get("derived_ks_path"):
        ks_candidates.append(target_ep["derived_ks_path"])
    for p in enumerate_ks_audio_paths_readonly(target_ep["mac_raw"]):
        if p.lower() not in [x.lower() for x in ks_candidates]:
            ks_candidates.append(p)

    if args.mode == "selfcheck":
        print("================ READ-ONLY SELF-CHECK ================")
        print(f"Python       : {sys.executable} ({sys.version.split()[0]})")
        print(f"Privilege    : {'Administrator' if is_admin() else 'Standard User'}")
        print(f"BTVS (btvs)  : {btvs_exe or 'NOT INSTALLED (可选，仅抓包需要)'}")
        print(f"Wireshark    : {tshark_exe or 'NOT INSTALLED (可选，仅抓包需要)'}")
        print(f"Target       : {target_ep['friendly_name'] or '(unnamed)'} ({target_ep['mac_formatted']})")
        print(f"State        : {target_ep['state_name']}")
        print(f"KS Symlinks  : {len(ks_candidates)} found")
        print("NOTE: 100% 只读自检，未发送任何蓝牙控制指令、未启动抓包。")
        print("======================================================")
        return 0

    out_root = Path(args.output_root) if args.output_root else (Path(__file__).resolve().parent / "logs")
    run_dir = out_root / dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir.mkdir(parents=True, exist_ok=True)
    logger = RunLogger(run_dir / "run.log")

    use_capture = args.mode in ("capture_both", "capture_b", "capture_a")
    run_b = args.mode in ("capture_both", "capture_b", "nocapture_both")
    run_a = args.mode in ("capture_both", "capture_a", "nocapture_both")

    logger.log("================================================================", raw=True)
    logger.log("  Bluetooth A2DP Reconnect & Wireshark Diagnostics Suite", raw=True)
    logger.log("================================================================", raw=True)
    logger.log(f"Mode        : {args.mode}")
    logger.log(f"Output Dir  : {run_dir}")
    logger.log(f"Retry Policy: Retries={args.retry_count}, Poll={args.post_call_poll_ms}ms, Interval={args.retry_interval_ms}ms")
    logger.log(f"BTVS        : {btvs_exe or 'NOT FOUND'}")
    logger.log(f"tshark      : {tshark_exe or 'NOT FOUND'}")

    logger.log("", raw=True)
    logger.log("=== [1] PRE-TEST BASELINE SNAPSHOT ===")
    for line in collect_baseline_snapshot_lines(target_ep, ks_candidates):
        logger.log(line, raw=True)

    if args.mode == "snapshot":
        logger.log("只读快照采集完成。")
        return 0

    if get_endpoint_state_readonly(target_ep["endpoint_id"]) == 1:
        logger.log("!!! 安全提醒：目标音频端点当前已处于 ACTIVE (1) 状态，已中止主动测试。请先手动断开后再测。")
        return 2

    if use_capture and (not is_admin() or not btvs_exe or not tshark_exe):
        logger.log("错误: 抓包模式需要管理员权限 + Microsoft BTP (btvs.exe) + Wireshark (tshark.exe)。")
        logger.log(f"提示: 请运行 diagnostics\\setup_env.cmd 补齐环境，或改选不抓包纯测试模式。")
        return 3

    test_win_start = dt.datetime.now().astimezone() - dt.timedelta(seconds=5)
    btvs_proc = None
    tshark_proc = None
    tshark_err_fh = None
    pcap_file = run_dir / "capture.pcapng"
    sig_file = run_dir / "capture_signaling.txt"
    tshark_err_path = run_dir / "tshark_stderr.log"
    connected = False
    winner = "None"

    try:
        if use_capture:
            logger.log("", raw=True)
            logger.log("=== [2] STARTING BTVS + TSHARK CAPTURE PIPELINE ===")
            if not get_tcp_listen_pids(args.btvs_port):
                btvs_cmd = [btvs_exe, "-Mode", "Wireshark", "-Remote", "on", "-Port", str(args.btvs_port)]
                si = subprocess.STARTUPINFO()
                si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                si.wShowWindow = 6
                btvs_proc = subprocess.Popen(btvs_cmd, cwd=str(Path(btvs_exe).parent), startupinfo=si)
                logger.log(f"BTVS started (PID={btvs_proc.pid}), waiting for TCP 127.0.0.1:{args.btvs_port} LISTEN...")
                t0 = time.perf_counter()
                while time.perf_counter() - t0 < 10.0:
                    if btvs_proc.poll() is not None:
                        raise RuntimeError(f"btvs.exe exited early (ExitCode={btvs_proc.returncode})")
                    if get_tcp_listen_pids(args.btvs_port):
                        break
                    time.sleep(0.25)
                time.sleep(0.5)

            tshark_cmd = [tshark_exe, "-i", f"TCP@127.0.0.1:{args.btvs_port}", "-w", str(pcap_file), "-q"]
            tshark_err_fh = tshark_err_path.open("w", encoding="utf-8")
            tshark_proc = subprocess.Popen(
                tshark_cmd, stdout=subprocess.DEVNULL, stderr=tshark_err_fh, creationflags=subprocess.CREATE_NO_WINDOW
            )
            logger.log(f"tshark started (PID={tshark_proc.pid}), stabilizing {args.pre_capture_wait}s...")
            time.sleep(args.pre_capture_wait)

        logger.log("", raw=True)
        logger.log("=== [3] RECONNECT EXECUTION ===")
        if run_b and run_reconnect_loop(
            logger, "RouteB-IKsControl", target_ep["endpoint_id"], target_ep["endpoint_id"],
            args.retry_count, args.retry_interval_ms, args.post_call_poll_ms,
        ):
            connected, winner = True, "RouteB-IKsControl"

        if run_a and not connected and ks_candidates:
            if run_reconnect_loop(
                logger, "RouteA-DeviceIoControl", ks_candidates[0], target_ep["endpoint_id"],
                args.retry_count, args.retry_interval_ms, args.post_call_poll_ms,
            ):
                connected, winner = True, "RouteA-DeviceIoControl"

        if use_capture:
            logger.log(f"Holding capture for {args.post_capture_wait}s post-test...")
            time.sleep(args.post_capture_wait)
    finally:
        if use_capture:
            logger.log("", raw=True)
            logger.log("=== [4] STOPPING CAPTURE PIPELINE GRACEFULLY ===")
            if btvs_proc and btvs_proc.poll() is None:
                subprocess.run(["taskkill", "/PID", str(btvs_proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                try:
                    btvs_proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(btvs_proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if tshark_proc and tshark_proc.poll() is None:
                try:
                    tshark_proc.wait(timeout=5.0)
                except subprocess.TimeoutExpired:
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(tshark_proc.pid)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if tshark_err_fh:
                tshark_err_fh.close()
            logger.log(
                f"Residual check: btvs={'ALIVE' if (btvs_proc and is_pid_alive(btvs_proc.pid)) else 'CLEAN'}, "
                f"tshark={'ALIVE' if (tshark_proc and is_pid_alive(tshark_proc.pid)) else 'CLEAN'}"
            )

    if use_capture and pcap_file.is_file() and pcap_file.stat().st_size > 0:
        logger.log("", raw=True)
        logger.log("=== [5] OFFLINE TSHARK SIGNALING EXPORT ===")
        # Fixed filter: keep ALL HCI_CMD/EVT + L2CAP/AVDTP/AVCTP/AVRCP/SDP frames, strip only noisy 0x13 & 0x11
        disp_filter = "!(bthci_evt.code == 0x13) and !(bthci_evt.code == 0x11)"
        phs = subprocess.run([tshark_exe, "-r", str(pcap_file), "-q", "-z", "io,phs"], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout
        frames = subprocess.run([tshark_exe, "-r", str(pcap_file), "-t", "ad", "-Y", disp_filter], capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.splitlines()

        header = [
            "# Bluetooth Signaling Trace (Offline Dissection)",
            "# Privacy Notice: BTVS redacts Link Keys by default; please mask your personal MAC before sharing publicly.",
            f"# Filter        : {disp_filter}",
            f"# SignalingRows : {len(frames)}",
            "========================================================================",
            phs,
            "========================================================================",
        ]
        sig_file.write_text("\n".join(header + frames) + "\n", encoding="utf-8-sig")

        cnt_hci = sum(1 for l in frames if re.search(r"\bHCI_CMD\b|\bHCI_EVT\b", l))
        cnt_l2cap = sum(1 for l in frames if re.search(r"\bL2CAP\b", l))
        cnt_avdtp = sum(1 for l in frames if re.search(r"\bAVDTP\b", l))
        cnt_avrcp = sum(1 for l in frames if re.search(r"\bAVRCP\b|\bAVCTP\b", l))
        cnt_sdp = sum(1 for l in frames if re.search(r"\bSDP\b", l))
        logger.log(f"Exported {len(frames)} signaling frames -> {sig_file}")
        logger.log(f"Protocol Hits -> HCI={cnt_hci} | L2CAP={cnt_l2cap} | AVDTP={cnt_avdtp} | AVRCP={cnt_avrcp} | SDP={cnt_sdp}")

    logger.log("", raw=True)
    logger.log("=== [6] POST-TEST BASELINE & SYSTEM EVENT DELTA ===")
    for line in collect_baseline_snapshot_lines(target_ep, ks_candidates):
        logger.log(line, raw=True)
    time.sleep(2.5)
    for line in collect_event_log_delta(test_win_start, dt.datetime.now().astimezone() + dt.timedelta(seconds=5), target_ep["mac_raw"]):
        logger.log(line, raw=True)

    logger.log("================================================================", raw=True)
    logger.log(f"  Result     : {'CONNECTED (ACTIVE)' if connected else 'FAILED'} (Route: {winner})", raw=True)
    logger.log(f"  Output Dir : {run_dir}", raw=True)
    logger.log("================================================================", raw=True)
    return 0 if connected else 1


def relaunch_elevated(mode: str, mac: str) -> int:
    script_path = str(Path(__file__).resolve())
    mac_arg = f" --mac {mac}" if mac else ""
    rc = shell32.ShellExecuteW(None, "runas", sys.executable, f'"{script_path}" --mode {mode}{mac_arg} --pause', None, 1)
    return 0 if rc > 32 else 1


def interactive_menu(args: argparse.Namespace) -> int:
    btvs_exe = find_btvs_exe(args.btvs_path)
    tshark_exe = find_tshark_exe(args.tshark_path)
    capture_ready = bool(btvs_exe and tshark_exe)

    menu_map = {
        "1": ("capture_both", True),
        "2": ("capture_b", True),
        "3": ("capture_a", True),
        "4": ("nocapture_both", False),
        "5": ("snapshot", False),
    }

    while True:
        os.system("cls")
        priv = "管理员" if is_admin() else "普通用户"
        print("============================================================================")
        print("  Bluetooth A2DP 强连诊断与自动化抓包套件 (xiaoai-play-mesh-a2dp)")
        print(f"  当前权限: {priv}  |  tshark: {'OK' if tshark_exe else '缺失'}  |  BTVS: {'OK' if btvs_exe else '缺失'}")
        print("============================================================================")
        if not capture_ready:
            print("  [环境提示] 尚未检测到完整抓包依赖（Wireshark tshark / Microsoft BTP btvs）：")
            if not tshark_exe:
                print("    - 缺失 Wireshark: 可运行 diagnostics\\setup_env.cmd 或 winget install WiresharkFoundation.Wireshark")
            if not btvs_exe:
                print(f"    - 缺失 Microsoft BTP (btvs.exe): 请从官方页下载安装 {BTP_DOWNLOAD_URL}")
            print("    - 若仅需验证强连功能，可直接选 [4] 不抓包纯测试（无需抓包依赖与管理员权限）。")
            print("----------------------------------------------------------------------------")
        print()
        print("  [1] 全自动抓包 + 顺序测试（先路线 B，失败再路线 A）")
        print("  [2] 全自动抓包 + 仅测路线 B（Core Audio -> IKsControl）")
        print("  [3] 全自动抓包 + 仅测路线 A（CreateFileW -> IOCTL_KS_PROPERTY）")
        print("  [4] 不抓包纯测试（顺序测 B -> A，免管理员权限）")
        print("  [5] 仅采集当前只读状态快照（不触碰蓝牙连接）")
        print("  [0] 退出")
        print()
        choice = input("请输入选项编号 [0-5]: ").strip()
        if choice == "0":
            return 0
        if choice not in menu_map:
            time.sleep(1)
            continue

        mode, needs_capture = menu_map[choice]
        if needs_capture and not capture_ready:
            ans = input("\n[提示] 抓包组件未就绪，是否改用「[4] 不抓包纯测试」立即运行？[Y/n]: ").strip().lower()
            if ans in ("", "y"):
                mode, needs_capture = "nocapture_both", False
            else:
                continue

        ep = select_target_endpoint(args.mac)
        if not ep:
            input("\n按回车返回菜单...")
            continue

        if needs_capture and not is_admin():
            ans = input(f"\n[提示] 抓包模式 ({mode}) 需要管理员权限。[Y] 自动提权运行 / [N] 改用不抓包纯测试 / [C] 取消: ").strip().lower()
            if ans == "y":
                return relaunch_elevated(mode, ep["mac_raw"])
            if ans == "n":
                mode = "nocapture_both"
            else:
                continue

        args.mode = mode
        return execute_mode(args, ep)


def main() -> int:
    parser = argparse.ArgumentParser(description="Bluetooth A2DP Reconnect & BTVS/Wireshark Diagnostics")
    parser.add_argument("--mode", choices=["interactive", "capture_both", "capture_b", "capture_a", "nocapture_both", "snapshot", "selfcheck"], default="interactive")
    parser.add_argument("--mac", default="")
    parser.add_argument("--retry-count", type=int, default=2)
    parser.add_argument("--retry-interval-ms", type=int, default=300)
    parser.add_argument("--post-call-poll-ms", type=int, default=6000)
    parser.add_argument("--pre-capture-wait", type=int, default=3)
    parser.add_argument("--post-capture-wait", type=int, default=7)
    parser.add_argument("--btvs-port", type=int, default=24352)
    parser.add_argument("--btvs-path", default="")
    parser.add_argument("--tshark-path", default="")
    parser.add_argument("--output-root", default="")
    parser.add_argument("--pause", action="store_true")
    args = parser.parse_args()

    if args.mode == "interactive":
        rc = interactive_menu(args)
    else:
        ep = select_target_endpoint(args.mac, non_interactive=True)
        rc = execute_mode(args, ep) if ep else 1

    if args.pause:
        input("\n按回车键关闭窗口...")
    return rc


if __name__ == "__main__":
    sys.exit(main())
