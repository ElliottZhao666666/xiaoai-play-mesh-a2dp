@echo off
chcp 65001 >nul
setlocal
set "XIAOAI_SELF=%~f0"
set "XIAOAI_DIR=%~dp0"
set "XIAOAI_ARGS=%*"
powershell.exe -NoProfile -ExecutionPolicy Bypass -Command "$raw=[System.IO.File]::ReadAllText($env:XIAOAI_SELF,[System.Text.Encoding]::UTF8); $idx=$raw.LastIndexOf('#__PS_START__'); & ([scriptblock]::Create($raw.Substring($idx)))"
exit /b %errorlevel%
#__PS_START__
$ErrorActionPreference = 'Stop'
try {
    [Console]::OutputEncoding = [System.Text.Encoding]::UTF8
    $OutputEncoding = [System.Text.Encoding]::UTF8
} catch {}

$csharpCode = @'
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;

namespace XiaoAiConnect
{
    [StructLayout(LayoutKind.Sequential)]
    public struct KSPROPERTY
    {
        public Guid Set;
        public uint Id;
        public uint Flags;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct PROPERTYKEY
    {
        public Guid fmtid;
        public uint pid;
    }

    [StructLayout(LayoutKind.Sequential)]
    public struct PROPVARIANT
    {
        public ushort vt;
        public ushort r1;
        public ushort r2;
        public ushort r3;
        public IntPtr p1;
        public IntPtr p2;
    }

    public sealed class BtAudioEndpoint
    {
        public string EndpointId;
        public string FriendlyName;
        public string MacRaw;
        public string MacFormatted;
        public string VidPid;
        public uint State;
        public string StateName;
        public string TopologyAdapterId;
        public string KsPath;
    }

    public sealed class TriggerResult
    {
        public bool Success;
        public int HResult;
        public int Win32Error;
        public string Message;
    }

    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
    internal class MMDeviceEnumeratorComObject { }

    [Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IMMDeviceEnumerator
    {
        [PreserveSig] int EnumAudioEndpoints(int dataFlow, uint dwStateMask, out IMMDeviceCollection ppDevices);
        [PreserveSig] int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice ppEndpoint);
        [PreserveSig] int GetDevice([MarshalAs(UnmanagedType.LPWStr)] string pwstrId, out IMMDevice ppDevice);
        [PreserveSig] int RegisterEndpointNotificationCallback(IntPtr pClient);
        [PreserveSig] int UnregisterEndpointNotificationCallback(IntPtr pClient);
    }

    [Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IMMDeviceCollection
    {
        [PreserveSig] int GetCount(out uint pcDevices);
        [PreserveSig] int Item(uint nDevice, out IMMDevice ppDevice);
    }

    [Guid("886d8eeb-8cf2-4446-8d02-cdba1dbdcf99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IPropertyStore
    {
        [PreserveSig] int GetCount(out uint cProps);
        [PreserveSig] int GetAt(uint iProp, out PROPERTYKEY pkey);
        [PreserveSig] int GetValue(ref PROPERTYKEY key, out PROPVARIANT pv);
        [PreserveSig] int SetValue(ref PROPERTYKEY key, ref PROPVARIANT propvar);
        [PreserveSig] int Commit();
    }

    [Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IMMDevice
    {
        [PreserveSig] int Activate(ref Guid iid, uint dwClsCtx, IntPtr pActivationParams, [MarshalAs(UnmanagedType.IUnknown)] out object ppInterface);
        [PreserveSig] int OpenPropertyStore(uint stgmAccess, out IPropertyStore ppProperties);
        [PreserveSig] int GetId([MarshalAs(UnmanagedType.LPWStr)] out string ppstrId);
        [PreserveSig] int GetState(out uint pdwState);
    }

    [Guid("2A07407E-6497-4A18-9787-32F79BD0D98F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IDeviceTopology
    {
        [PreserveSig] int GetConnectorCount(out uint pCount);
        [PreserveSig] int GetConnector(uint nIndex, out IConnector ppConnector);
        [PreserveSig] int GetSubunitCount(out uint pCount);
        [PreserveSig] int GetSubunit(uint nIndex, out IntPtr ppSubunit);
        [PreserveSig] int GetPartById(uint nId, out IntPtr ppPart);
        [PreserveSig] int GetDeviceId([MarshalAs(UnmanagedType.LPWStr)] out string ppwstrDeviceId);
        [PreserveSig] int GetSignalPath(IntPtr pIPartFrom, IntPtr pIPartTo, [MarshalAs(UnmanagedType.Bool)] bool bRejectMixedPaths, out IntPtr ppParts);
    }

    [Guid("9C2C4058-23F5-41DE-877A-DF3AF236A09E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IConnector
    {
        [PreserveSig] int GetType(out int pType);
        [PreserveSig] int GetDataFlow(out int pFlow);
        [PreserveSig] int ConnectTo(IConnector pConnectTo);
        [PreserveSig] int Disconnect();
        [PreserveSig] int IsConnected([MarshalAs(UnmanagedType.Bool)] out bool pbConnected);
        [PreserveSig] int GetConnectedTo(out IConnector ppConTo);
        [PreserveSig] int GetConnectorIdConnectedTo([MarshalAs(UnmanagedType.LPWStr)] out string ppwstrConnectorId);
        [PreserveSig] int GetDeviceIdConnectedTo([MarshalAs(UnmanagedType.LPWStr)] out string ppwstrDeviceId);
    }

    [Guid("AE2DE0E4-5BCA-4F2D-AA46-5D13F8FDB3A9"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IPart
    {
        [PreserveSig] int GetName([MarshalAs(UnmanagedType.LPWStr)] out string ppwstrName);
        [PreserveSig] int GetLocalId(out uint pnId);
        [PreserveSig] int GetGlobalId([MarshalAs(UnmanagedType.LPWStr)] out string ppwstrGlobalId);
        [PreserveSig] int GetPartType(out int pPartType);
        [PreserveSig] int GetSubType(out Guid pSubType);
        [PreserveSig] int GetControlInterfaceCount(out uint pCount);
        [PreserveSig] int GetControlInterface(uint nIndex, out IntPtr ppInterfaceDesc);
        [PreserveSig] int EnumPartsIncoming(out IntPtr ppParts);
        [PreserveSig] int EnumPartsOutgoing(out IntPtr ppParts);
        [PreserveSig] int GetTopologyObject(out IDeviceTopology ppTopology);
        [PreserveSig] int Activate(uint dwClsCtx, ref Guid refiid, [MarshalAs(UnmanagedType.IUnknown)] out object ppvObject);
        [PreserveSig] int RegisterControlChangeCallback(ref Guid riid, IntPtr pNotify);
        [PreserveSig] int UnregisterControlChangeCallback(IntPtr pNotify);
    }

    [Guid("28F54685-06FD-11D2-B27A-00A0C9223196"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    internal interface IKsControl
    {
        [PreserveSig] int KsProperty(ref KSPROPERTY Property, uint PropertyLength, IntPtr PropertyData, uint DataLength, out uint BytesReturned);
        [PreserveSig] int KsMethod(ref KSPROPERTY Method, uint MethodLength, IntPtr MethodData, uint DataLength, out uint BytesReturned);
        [PreserveSig] int KsEvent(IntPtr Event, uint EventLength, IntPtr EventData, uint DataLength, out uint BytesReturned);
    }

    public static class BtA2dpClient
    {
        public static readonly Guid KSPROPSETID_BtAudio = new Guid("7FA06C40-B8F6-4C7E-8556-E8C33A12E54D");
        public static readonly Guid IID_IDeviceTopology = new Guid("2A07407E-6497-4A18-9787-32F79BD0D98F");
        public static readonly Guid IID_IKsControl      = new Guid("28F54685-06FD-11D2-B27A-00A0C9223196");
        public static readonly Guid KSCATEGORY_AUDIO    = new Guid("6994AD04-93EF-11D0-A3CC-00A0C9223196");

        private static readonly PROPERTYKEY PKEY_Device_FriendlyName = new PROPERTYKEY
        {
            fmtid = new Guid("A45C254E-DF1C-4EFD-8020-67D146A850E0"),
            pid = 14
        };
        private static readonly PROPERTYKEY PKEY_DeviceInterface_FriendlyName = new PROPERTYKEY
        {
            fmtid = new Guid("026E516E-B814-414B-83CD-856D6FEF4822"),
            pid = 2
        };

        public const uint KSPROPERTY_ONESHOT_RECONNECT  = 0;
        public const uint KSPROPERTY_ONESHOT_DISCONNECT = 1;
        public const uint KSPROPERTY_TYPE_GET           = 0x00000001;
        public const uint IOCTL_KS_PROPERTY             = 0x002F0003;
        private const uint CLSCTX_ALL                   = 0x17;
        private const uint DEVICE_STATEMASK_ALL         = 0x0000000F;
        private const uint GENERIC_READ                 = 0x80000000;
        private const uint GENERIC_WRITE                = 0x40000000;
        private const uint FILE_SHARE_READ              = 0x00000001;
        private const uint FILE_SHARE_WRITE             = 0x00000002;
        private const uint OPEN_EXISTING                = 3;
        private const uint FILE_ATTRIBUTE_NORMAL        = 0x00000080;
        private const uint DIGCF_PRESENT                = 0x00000002;
        private const uint DIGCF_DEVICEINTERFACE        = 0x00000010;
        private static readonly IntPtr INVALID_HANDLE_VALUE = new IntPtr(-1);

        [StructLayout(LayoutKind.Sequential)]
        private struct SP_DEVICE_INTERFACE_DATA
        {
            public uint cbSize;
            public Guid InterfaceClassGuid;
            public uint Flags;
            public UIntPtr Reserved;
        }

        [DllImport("ole32.dll")]
        private static extern int PropVariantClear(ref PROPVARIANT pvar);

        [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr CreateFileW(
            string lpFileName, uint dwDesiredAccess, uint dwShareMode,
            IntPtr lpSecurityAttributes, uint dwCreationDisposition,
            uint dwFlagsAndAttributes, IntPtr hTemplateFile);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool DeviceIoControl(
            IntPtr hDevice, uint dwIoControlCode, ref KSPROPERTY lpInBuffer,
            uint nInBufferSize, IntPtr lpOutBuffer, uint nOutBufferSize,
            out uint lpBytesReturned, IntPtr lpOverlapped);

        [DllImport("kernel32.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool CloseHandle(IntPtr hObject);

        [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        private static extern IntPtr SetupDiGetClassDevsW(ref Guid ClassGuid, string Enumerator, IntPtr hwndParent, uint Flags);

        [DllImport("setupapi.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SetupDiEnumDeviceInterfaces(
            IntPtr DeviceInfoSet, IntPtr DeviceInfoData, ref Guid InterfaceClassGuid,
            uint MemberIndex, ref SP_DEVICE_INTERFACE_DATA DeviceInterfaceData);

        [DllImport("setupapi.dll", CharSet = CharSet.Unicode, SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SetupDiGetDeviceInterfaceDetailW(
            IntPtr DeviceInfoSet, ref SP_DEVICE_INTERFACE_DATA DeviceInterfaceData,
            IntPtr DeviceInterfaceDetailData, uint DeviceInterfaceDetailDataSize,
            out uint RequiredSize, IntPtr DeviceInfoData);

        [DllImport("setupapi.dll", SetLastError = true)]
        [return: MarshalAs(UnmanagedType.Bool)]
        private static extern bool SetupDiDestroyDeviceInfoList(IntPtr DeviceInfoSet);

        public static string StateToString(uint state)
        {
            switch (state)
            {
                case 1: return "ACTIVE";
                case 2: return "DISABLED";
                case 4: return "NOTPRESENT";
                case 8: return "UNPLUGGED";
                default: return "UNKNOWN(" + state + ")";
            }
        }

        private static string FormatMac(string raw12)
        {
            if (string.IsNullOrEmpty(raw12) || raw12.Length != 12) return raw12 ?? "";
            string u = raw12.ToUpperInvariant();
            return string.Format("{0}:{1}:{2}:{3}:{4}:{5}",
                u.Substring(0, 2), u.Substring(2, 2), u.Substring(4, 2),
                u.Substring(6, 2), u.Substring(8, 2), u.Substring(10, 2));
        }

        private static string ReadFriendlyName(IMMDevice dev)
        {
            IPropertyStore store = null;
            try
            {
                if (dev.OpenPropertyStore(0, out store) != 0 || store == null) return "";
                foreach (PROPERTYKEY key in new[] { PKEY_Device_FriendlyName, PKEY_DeviceInterface_FriendlyName })
                {
                    PROPERTYKEY k = key;
                    PROPVARIANT pv;
                    if (store.GetValue(ref k, out pv) == 0)
                    {
                        try
                        {
                            if (pv.vt == 31 && pv.p1 != IntPtr.Zero) // VT_LPWSTR
                            {
                                string s = Marshal.PtrToStringUni(pv.p1);
                                if (!string.IsNullOrEmpty(s)) return s;
                            }
                        }
                        finally
                        {
                            PropVariantClear(ref pv);
                        }
                    }
                }
            }
            catch { }
            finally
            {
                if (store != null) Marshal.ReleaseComObject(store);
            }
            return "";
        }

        private static string ReadTopologyConnectedId(IMMDevice endpointDev)
        {
            object topoObj = null;
            IConnector conn = null;
            IConnector peerConn = null;
            IDeviceTopology peerTopo = null;
            try
            {
                Guid iidTopo = IID_IDeviceTopology;
                if (endpointDev.Activate(ref iidTopo, CLSCTX_ALL, IntPtr.Zero, out topoObj) != 0 || topoObj == null)
                    return null;
                var topo = (IDeviceTopology)topoObj;
                uint cnt;
                if (topo.GetConnectorCount(out cnt) != 0 || cnt == 0) return null;
                if (topo.GetConnector(0, out conn) != 0 || conn == null) return null;

                string devId;
                if (conn.GetDeviceIdConnectedTo(out devId) == 0 && !string.IsNullOrEmpty(devId))
                    return devId;

                if (conn.GetConnectedTo(out peerConn) == 0 && peerConn != null)
                {
                    var part = peerConn as IPart;
                    if (part != null && part.GetTopologyObject(out peerTopo) == 0 && peerTopo != null)
                    {
                        if (peerTopo.GetDeviceId(out devId) == 0 && !string.IsNullOrEmpty(devId))
                            return devId;
                    }
                }
            }
            catch { }
            finally
            {
                if (peerTopo != null) Marshal.ReleaseComObject(peerTopo);
                if (peerConn != null) Marshal.ReleaseComObject(peerConn);
                if (conn != null) Marshal.ReleaseComObject(conn);
                if (topoObj != null) Marshal.ReleaseComObject(topoObj);
            }
            return null;
        }

        public static BtAudioEndpoint[] EnumerateBluetoothA2dpEndpoints()
        {
            var list = new List<BtAudioEndpoint>();
            IMMDeviceEnumerator enumerator = null;
            IMMDeviceCollection col = null;
            try
            {
                enumerator = (IMMDeviceEnumerator)(new MMDeviceEnumeratorComObject());
                if (enumerator.EnumAudioEndpoints(0, DEVICE_STATEMASK_ALL, out col) != 0 || col == null)
                    return list.ToArray();

                uint count;
                col.GetCount(out count);
                var macRx = new Regex(@"&([0-9A-Fa-f]{12})_c[0-9A-Fa-f]{8}", RegexOptions.IgnoreCase);
                var vpRx  = new Regex(@"(vid&[0-9A-Fa-f]+_pid&[0-9A-Fa-f]+)", RegexOptions.IgnoreCase);

                for (uint i = 0; i < count; i++)
                {
                    IMMDevice dev = null;
                    try
                    {
                        if (col.Item(i, out dev) != 0 || dev == null) continue;
                        string topoId = ReadTopologyConnectedId(dev);
                        if (string.IsNullOrEmpty(topoId)) continue;
                        if (topoId.IndexOf("bthenum", StringComparison.OrdinalIgnoreCase) < 0 ||
                            topoId.IndexOf("0000110b", StringComparison.OrdinalIgnoreCase) < 0)
                            continue;

                        string epId;
                        dev.GetId(out epId);
                        uint state;
                        dev.GetState(out state);

                        string macRaw = "";
                        var mMac = macRx.Match(topoId);
                        if (mMac.Success) macRaw = mMac.Groups[1].Value.ToUpperInvariant();

                        string vidPid = "";
                        var mVp = vpRx.Match(topoId);
                        if (mVp.Success) vidPid = mVp.Groups[1].Value.ToLowerInvariant();

                        int ksIdx = topoId.IndexOf(@"\\?\", StringComparison.OrdinalIgnoreCase);
                        string ksPath = ksIdx >= 0 ? topoId.Substring(ksIdx) : "";

                        list.Add(new BtAudioEndpoint
                        {
                            EndpointId = epId,
                            FriendlyName = ReadFriendlyName(dev),
                            MacRaw = macRaw,
                            MacFormatted = FormatMac(macRaw),
                            VidPid = vidPid,
                            State = state,
                            StateName = StateToString(state),
                            TopologyAdapterId = topoId,
                            KsPath = ksPath
                        });
                    }
                    finally
                    {
                        if (dev != null) Marshal.ReleaseComObject(dev);
                    }
                }
            }
            finally
            {
                if (col != null) Marshal.ReleaseComObject(col);
                if (enumerator != null) Marshal.ReleaseComObject(enumerator);
            }
            return list.ToArray();
        }

        public static uint GetEndpointState(string endpointId)
        {
            IMMDeviceEnumerator enumerator = null;
            IMMDevice dev = null;
            try
            {
                enumerator = (IMMDeviceEnumerator)(new MMDeviceEnumeratorComObject());
                if (enumerator.GetDevice(endpointId, out dev) == 0 && dev != null)
                {
                    uint st;
                    if (dev.GetState(out st) == 0) return st;
                }
            }
            finally
            {
                if (dev != null) Marshal.ReleaseComObject(dev);
                if (enumerator != null) Marshal.ReleaseComObject(enumerator);
            }
            return 0;
        }

        public static string FindKsPathByMac(string macRaw)
        {
            if (string.IsNullOrEmpty(macRaw)) return null;
            Guid cls = KSCATEGORY_AUDIO;
            IntPtr hInfo = SetupDiGetClassDevsW(ref cls, null, IntPtr.Zero, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
            if (hInfo == IntPtr.Zero || hInfo == INVALID_HANDLE_VALUE) return null;
            try
            {
                uint index = 0;
                int cbSize = (IntPtr.Size == 8) ? 8 : 6;
                while (true)
                {
                    var ifData = new SP_DEVICE_INTERFACE_DATA();
                    ifData.cbSize = (uint)Marshal.SizeOf(typeof(SP_DEVICE_INTERFACE_DATA));
                    if (!SetupDiEnumDeviceInterfaces(hInfo, IntPtr.Zero, ref cls, index, ref ifData)) break;
                    index++;

                    uint reqSize;
                    SetupDiGetDeviceInterfaceDetailW(hInfo, ref ifData, IntPtr.Zero, 0, out reqSize, IntPtr.Zero);
                    if (reqSize == 0) continue;

                    IntPtr buf = Marshal.AllocHGlobal((int)reqSize);
                    try
                    {
                        Marshal.WriteInt32(buf, cbSize);
                        uint dummy;
                        if (SetupDiGetDeviceInterfaceDetailW(hInfo, ref ifData, buf, reqSize, out dummy, IntPtr.Zero))
                        {
                            string devPath = Marshal.PtrToStringUni(new IntPtr(buf.ToInt64() + 4));
                            if (!string.IsNullOrEmpty(devPath) &&
                                devPath.IndexOf(macRaw, StringComparison.OrdinalIgnoreCase) >= 0 &&
                                devPath.IndexOf("0000110b", StringComparison.OrdinalIgnoreCase) >= 0)
                            {
                                return devPath.EndsWith(@"\src", StringComparison.OrdinalIgnoreCase) ? devPath : (devPath + @"\SRC");
                            }
                        }
                    }
                    finally
                    {
                        Marshal.FreeHGlobal(buf);
                    }
                }
            }
            finally
            {
                SetupDiDestroyDeviceInfoList(hInfo);
            }
            return null;
        }

        public static TriggerResult TriggerRouteB(string endpointId, bool disconnect)
        {
            var res = new TriggerResult();
            IMMDeviceEnumerator enumerator = null;
            IMMDevice epDev = null;
            IMMDevice adapterDev = null;
            object ksObj = null;
            try
            {
                enumerator = (IMMDeviceEnumerator)(new MMDeviceEnumeratorComObject());
                int hr = enumerator.GetDevice(endpointId, out epDev);
                if (hr != 0 || epDev == null) { res.HResult = hr; res.Message = "无法打开音频端点 (0x" + hr.ToString("X8") + ")"; return res; }

                string adapterId = ReadTopologyConnectedId(epDev);
                if (string.IsNullOrEmpty(adapterId)) { res.HResult = unchecked((int)0x80070490); res.Message = "未找到关联蓝牙拓扑接口"; return res; }

                hr = enumerator.GetDevice(adapterId, out adapterDev);
                if (hr != 0 || adapterDev == null) { res.HResult = hr; res.Message = "无法打开蓝牙适配器拓扑 (0x" + hr.ToString("X8") + ")"; return res; }

                Guid iidKs = IID_IKsControl;
                hr = adapterDev.Activate(ref iidKs, CLSCTX_ALL, IntPtr.Zero, out ksObj);
                if (hr != 0 || ksObj == null) { res.HResult = hr; res.Message = "激活 IKsControl 失败 (0x" + hr.ToString("X8") + ")"; return res; }

                var prop = new KSPROPERTY
                {
                    Set = KSPROPSETID_BtAudio,
                    Id = disconnect ? KSPROPERTY_ONESHOT_DISCONNECT : KSPROPERTY_ONESHOT_RECONNECT,
                    Flags = KSPROPERTY_TYPE_GET
                };
                uint bytesRet;
                hr = ((IKsControl)ksObj).KsProperty(ref prop, (uint)Marshal.SizeOf(typeof(KSPROPERTY)), IntPtr.Zero, 0, out bytesRet);
                res.HResult = hr;
                res.Success = (hr == 0);
                res.Message = res.Success ? "OK" : ("KsProperty 失败: 0x" + hr.ToString("X8"));
            }
            catch (Exception ex)
            {
                res.HResult = Marshal.GetHRForException(ex);
                res.Message = ex.Message;
            }
            finally
            {
                if (ksObj != null) Marshal.ReleaseComObject(ksObj);
                if (adapterDev != null) Marshal.ReleaseComObject(adapterDev);
                if (epDev != null) Marshal.ReleaseComObject(epDev);
                if (enumerator != null) Marshal.ReleaseComObject(enumerator);
            }
            return res;
        }

        public static TriggerResult TriggerRouteA(string ksPath, bool disconnect)
        {
            var res = new TriggerResult();
            IntPtr hDev = INVALID_HANDLE_VALUE;
            try
            {
                int lastErr = 0;
                foreach (uint acc in new uint[] { GENERIC_READ | GENERIC_WRITE, GENERIC_READ, 0 })
                {
                    hDev = CreateFileW(ksPath, acc, FILE_SHARE_READ | FILE_SHARE_WRITE, IntPtr.Zero, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, IntPtr.Zero);
                    if (hDev != INVALID_HANDLE_VALUE && hDev != IntPtr.Zero) break;
                    lastErr = Marshal.GetLastWin32Error();
                }
                if (hDev == INVALID_HANDLE_VALUE || hDev == IntPtr.Zero)
                {
                    res.Win32Error = lastErr;
                    res.Message = "打开驱动接口失败 (Win32=" + lastErr + ")";
                    return res;
                }

                var prop = new KSPROPERTY
                {
                    Set = KSPROPSETID_BtAudio,
                    Id = disconnect ? KSPROPERTY_ONESHOT_DISCONNECT : KSPROPERTY_ONESHOT_RECONNECT,
                    Flags = KSPROPERTY_TYPE_GET
                };
                uint bytesRet;
                bool ok = DeviceIoControl(hDev, IOCTL_KS_PROPERTY, ref prop, (uint)Marshal.SizeOf(typeof(KSPROPERTY)), IntPtr.Zero, 0, out bytesRet, IntPtr.Zero);
                if (ok)
                {
                    res.Success = true;
                    res.Message = "OK";
                }
                else
                {
                    int err = Marshal.GetLastWin32Error();
                    res.Win32Error = err;
                    res.Message = "IOCTL_KS_PROPERTY 失败 (Win32=" + err + ")";
                }
            }
            catch (Exception ex)
            {
                res.Message = ex.Message;
            }
            finally
            {
                if (hDev != INVALID_HANDLE_VALUE && hDev != IntPtr.Zero) CloseHandle(hDev);
            }
            return res;
        }
    }
}
'@

if (-not ('XiaoAiConnect.BtA2dpClient' -as [type])) {
    Add-Type -TypeDefinition $csharpCode -Language CSharp -ErrorAction Stop
}

function Normalize-Mac([string]$text) {
    if (-not $text) { return '' }
    $hex = ($text.Trim() -replace '[:\-\s]', '').ToUpperInvariant()
    if ($hex -match '^[0-9A-F]{12}$') { return $hex }
    return ''
}

function Format-Mac([string]$hex12) {
    if ($hex12.Length -ne 12) { return $hex12 }
    return ($hex12 -replace '(.{2})(?=.)', '$1:')
}

function Read-ConfigMac([string]$confPath) {
    if (-not (Test-Path -LiteralPath $confPath)) { return '' }
    foreach ($rawLine in [System.IO.File]::ReadAllLines($confPath, [System.Text.Encoding]::UTF8)) {
        $line = $rawLine.Trim()
        if (-not $line -or $line.StartsWith('#') -or $line.StartsWith(';')) { continue }
        if ($line -match '^MAC\s*=\s*(.+)$') {
            $m = Normalize-Mac $Matches[1]
            if ($m) { return $m }
        } else {
            $m = Normalize-Mac $line
            if ($m) { return $m }
        }
    }
    return ''
}

function Save-ConfigMac([string]$confPath, [string]$macHex12) {
    $formatted = Format-Mac $macHex12
    $content = "# Local target Bluetooth speaker MAC (ignored by git)`r`nMAC=$formatted`r`n"
    [System.IO.File]::WriteAllText($confPath, $content, [System.Text.UTF8Encoding]::new($false))
}

function Wait-EndpointState([string]$endpointId, [uint32]$desiredState, [int]$timeoutMs) {
    $sw = [System.Diagnostics.Stopwatch]::StartNew()
    while ($sw.ElapsedMilliseconds -lt $timeoutMs) {
        if ([XiaoAiConnect.BtA2dpClient]::GetEndpointState($endpointId) -eq $desiredState) {
            return $true
        }
        Start-Sleep -Milliseconds 200
    }
    return ([XiaoAiConnect.BtA2dpClient]::GetEndpointState($endpointId) -eq $desiredState)
}

# --- Parse arguments from $env:XIAOAI_ARGS ---
$rawArgs = if ($env:XIAOAI_ARGS) { $env:XIAOAI_ARGS.Trim() } else { '' }
$tokens = @()
if ($rawArgs) { $tokens = @($rawArgs -split '\s+' | Where-Object { $_ }) }

$flagList = $false
$flagDryRun = $false
$flagDisconnect = $false
$flagHelp = $false
$cliMac = ''

foreach ($tok in $tokens) {
    switch -Regex ($tok) {
        '^(-h|--help|/\?)$' { $flagHelp = $true }
        '^--list$'          { $flagList = $true }
        '^--dry-run$'       { $flagDryRun = $true }
        '^--disconnect$'    { $flagDisconnect = $true }
        default {
            $m = Normalize-Mac $tok
            if ($m) { $cliMac = $m }
            else {
                Write-Host "[错误] 无法识别的参数或 MAC 地址格式: $tok" -ForegroundColor Red
                exit 1
            }
        }
    }
}

if ($flagHelp) {
    Write-Host "用法: xiaoai-connect.cmd [MAC地址] [--list] [--dry-run] [--disconnect]"
    Write-Host "  MAC地址       可选，如 AA:BB:CC:DD:EE:FF（优先级高于 device.conf 与自动发现）"
    Write-Host "  --list        仅列出本机所有已配对的蓝牙 A2DP 音频端点（只读）"
    Write-Host "  --dry-run     仅执行设备定位与状态检查，不触发连接（只读）"
    Write-Host "  --disconnect  向目标音箱发送断开命令 (KSPROPERTY_ONESHOT_DISCONNECT)"
    exit 0
}

$scriptDir = $env:XIAOAI_DIR
if (-not $scriptDir) { $scriptDir = (Get-Location).Path }
$confPath = Join-Path $scriptDir 'device.conf'

# --- Discover Bluetooth A2DP Sink endpoints ---
[XiaoAiConnect.BtAudioEndpoint[]]$endpoints = @([XiaoAiConnect.BtA2dpClient]::EnumerateBluetoothA2dpEndpoints())

if ($flagList) {
    if ($endpoints.Count -eq 0) {
        Write-Host "[提示] 未检测到任何已配对的蓝牙 A2DP 音频端点。"
        exit 0
    }
    Write-Host ("检测到 {0} 个已配对的蓝牙 A2DP 音频端点:" -f $endpoints.Count)
    for ($i = 0; $i -lt $endpoints.Count; $i++) {
        $ep = $endpoints[$i]
        $nm = if ($ep.FriendlyName) { $ep.FriendlyName } else { '(未命名蓝牙音频设备)' }
        Write-Host ("  [{0}] {1} | MAC: {2} | 状态: {3}" -f ($i + 1), $nm, $ep.MacFormatted, $ep.StateName)
    }
    exit 0
}

if ($endpoints.Count -eq 0) {
    Write-Host "[失败] 未找到任何已配对的蓝牙 A2DP 音频设备。请先在蓝牙音频模式下与电脑配对一次。" -ForegroundColor Red
    exit 1
}

# --- Resolve Target Device (Priority: CLI MAC -> device.conf -> Auto XiaoAi -> Interactive) ---
$targetMac = ''
$macSource = ''
if ($cliMac) {
    $targetMac = $cliMac
    $macSource = '命令行参数'
} else {
    $confMac = Read-ConfigMac $confPath
    if ($confMac) {
        $targetMac = $confMac
        $macSource = 'device.conf'
    }
}

$targetEp = $null
if ($targetMac) {
    $targetEp = $endpoints | Where-Object { $_.MacRaw -eq $targetMac } | Select-Object -First 1
    if (-not $targetEp) {
        Write-Host ("[失败] 未在本机已配对 A2DP 端点中找到指定 MAC ({0}，来源: {1})。" -f (Format-Mac $targetMac), $macSource) -ForegroundColor Red
        exit 1
    }
} else {
    $xiaoAiMatches = @($endpoints | Where-Object {
        ($_.FriendlyName -match '小爱|XiaoAi|\bMi\s+AI\b') -or ($_.VidPid -eq 'vid&000100e0_pid&1200')
    })
    if ($xiaoAiMatches.Count -eq 1) {
        $targetEp = $xiaoAiMatches[0]
        $macSource = '自动识别'
    } elseif ($endpoints.Count -eq 1) {
        $targetEp = $endpoints[0]
        $macSource = '唯一蓝牙音频设备'
    } else {
        Write-Host "检测到多个蓝牙音频设备，请选择目标设备（或直接输入 MAC 地址）:"
        for ($i = 0; $i -lt $endpoints.Count; $i++) {
            $ep = $endpoints[$i]
            $nm = if ($ep.FriendlyName) { $ep.FriendlyName } else { '(未命名蓝牙音频设备)' }
            Write-Host ("  [{0}] {1} | MAC: {2} | 状态: {3}" -f ($i + 1), $nm, $ep.MacFormatted, $ep.StateName)
        }
        $sel = (Read-Host '请输入编号或 MAC（直接回车取消）').Trim()
        if (-not $sel) { exit 1 }

        $num = 0
        if ([int]::TryParse($sel, [ref]$num) -and $num -ge 1 -and $num -le $endpoints.Count) {
            $targetEp = $endpoints[$num - 1]
        } else {
            $m = Normalize-Mac $sel
            if ($m) {
                $targetEp = $endpoints | Where-Object { $_.MacRaw -eq $m } | Select-Object -First 1
            }
        }
        if (-not $targetEp) {
            Write-Host "[失败] 无效的选择或未匹配到对应蓝牙 A2DP 端点。" -ForegroundColor Red
            exit 1
        }
        $macSource = '手动选择'
        $saveAns = (Read-Host '是否将该 MAC 保存到本地 device.conf 以便下次双击直连？[Y/n]').Trim()
        if (-not $saveAns -or $saveAns -match '^[Yy]') {
            Save-ConfigMac $confPath $targetEp.MacRaw
            Write-Host "[提示] 已保存目标 MAC 至同目录 device.conf。"
        }
    }
}

$displayName = if ($targetEp.FriendlyName) { $targetEp.FriendlyName } else { $targetEp.MacFormatted }
Write-Host ("[定位] 目标设备: {0} ({1}) | 来源: {2} | 当前状态: {3}" -f $displayName, $targetEp.MacFormatted, $macSource, $targetEp.StateName)

if ($flagDryRun) {
    Write-Host "[只读] --dry-run 模式结束，未发送任何蓝牙控制指令。"
    exit 0
}

# --- Disconnect Mode ---
if ($flagDisconnect) {
    if ($targetEp.State -ne 1) {
        Write-Host "[完成] 设备当前未连接 ($($targetEp.StateName))。"
        exit 0
    }
    Write-Host "[执行] 正在断开蓝牙音频连接..."
    $dRes = [XiaoAiConnect.BtA2dpClient]::TriggerRouteB($targetEp.EndpointId, $true)
    if ($dRes.Success -and (Wait-EndpointState $targetEp.EndpointId 8 4000)) {
        Write-Host "[成功] 已断开连接。" -ForegroundColor Green
        exit 0
    }
    Write-Host ("[失败] 断开操作未在预期内完成: {0}" -f $dRes.Message) -ForegroundColor Red
    exit 1
}

# --- Connect Mode ---
if ($targetEp.State -eq 1) {
    Write-Host "[完成] 设备已处于连接状态 (ACTIVE)，无需重复连接。" -ForegroundColor Green
    exit 0
}

$totalSw = [System.Diagnostics.Stopwatch]::StartNew()
$pollTimeoutMs = 6000
$maxAttempts = 2
$lastErr = ''

# Route B (Primary: Core Audio -> IDeviceTopology -> IKsControl)
for ($attempt = 1; $attempt -le $maxAttempts; $attempt++) {
    Write-Host ("[连接] 正在通过路线 B (IKsControl) 发起连接（第 {0}/{1} 次）..." -f $attempt, $maxAttempts)
    $r = [XiaoAiConnect.BtA2dpClient]::TriggerRouteB($targetEp.EndpointId, $false)
    if (-not $r.Success) {
        $lastErr = "路线 B: $($r.Message)"
        break
    }
    if (Wait-EndpointState $targetEp.EndpointId 1 $pollTimeoutMs) {
        $totalSw.Stop()
        Write-Host ("[成功] 已连接 {0}（路线 B，第 {1} 次，耗时 {2:F2}s）。" -f $displayName, $attempt, $totalSw.Elapsed.TotalSeconds) -ForegroundColor Green
        exit 0
    }
    $lastErr = '路线 B 等待状态跃迁超时 (6s)'
}

# Route A (Fallback: CreateFileW + DeviceIoControl(IOCTL_KS_PROPERTY))
$ksPath = $targetEp.KsPath
if (-not $ksPath) {
    $ksPath = [XiaoAiConnect.BtA2dpClient]::FindKsPathByMac($targetEp.MacRaw)
}
if ($ksPath) {
    for ($attempt = 1; $attempt -le $maxAttempts; $attempt++) {
        Write-Host ("[兜底] 路线 B 未就绪，切换路线 A (IOCTL) 补连（第 {0}/{1} 次）..." -f $attempt, $maxAttempts)
        $r = [XiaoAiConnect.BtA2dpClient]::TriggerRouteA($ksPath, $false)
        if (-not $r.Success) {
            $lastErr = "路线 A: $($r.Message)"
            break
        }
        if (Wait-EndpointState $targetEp.EndpointId 1 $pollTimeoutMs) {
            $totalSw.Stop()
            Write-Host ("[成功] 已连接 {0}（路线 A 兜底，第 {1} 次，耗时 {2:F2}s）。" -f $displayName, $attempt, $totalSw.Elapsed.TotalSeconds) -ForegroundColor Green
            exit 0
        }
        $lastErr = '路线 A 等待状态跃迁超时 (6s)'
    }
} else {
    $lastErr = "$lastErr；且未枚举到路线 A KS 符号链接"
}

$totalSw.Stop()
Write-Host ("[失败] 无法连接 {0}（耗时 {1:F2}s）：{2}。请确认音箱已通电且曾与本机在蓝牙音频模式下配对。" -f $displayName, $totalSw.Elapsed.TotalSeconds, $lastErr) -ForegroundColor Red
exit 1
