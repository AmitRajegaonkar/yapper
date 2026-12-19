using System;
using System.Collections.Generic;
using System.IO;
using System.Runtime.InteropServices;
using System.ComponentModel;

public static class SetExecutableIcon
{
    private delegate bool EnumNames(IntPtr module, IntPtr type, IntPtr name, IntPtr parameter);
    private delegate bool EnumLanguages(IntPtr module, IntPtr type, IntPtr name, ushort language, IntPtr parameter);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] private static extern IntPtr LoadLibraryEx(string path, IntPtr file, uint flags);
    [DllImport("kernel32.dll", SetLastError=true)] private static extern bool FreeLibrary(IntPtr module);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] private static extern bool EnumResourceNames(IntPtr module, IntPtr type, EnumNames callback, IntPtr parameter);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] private static extern bool EnumResourceLanguages(IntPtr module, IntPtr type, IntPtr name, EnumLanguages callback, IntPtr parameter);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] private static extern IntPtr BeginUpdateResource(string path, bool deleteExisting);
    [DllImport("kernel32.dll", CharSet=CharSet.Unicode, SetLastError=true)] private static extern bool UpdateResource(IntPtr update, IntPtr type, IntPtr name, ushort language, byte[] data, uint size);
    [DllImport("kernel32.dll", SetLastError=true)] private static extern bool EndUpdateResource(IntPtr update, bool discard);

    public static void Apply(string executable, string iconPath)
    {
        byte[] icon = File.ReadAllBytes(iconPath);
        if (icon.Length < 6 || BitConverter.ToUInt16(icon, 0) != 0 || BitConverter.ToUInt16(icon, 2) != 1) throw new InvalidDataException("Invalid ICO file.");
        int count = BitConverter.ToUInt16(icon, 4);
        if (count == 0 || icon.Length < 6 + count * 16) throw new InvalidDataException("Invalid ICO directory.");
        var groups = new List<Tuple<string, ushort>>();
        IntPtr library = LoadLibraryEx(executable, IntPtr.Zero, 0x00000002 | 0x00000020);
        if (library == IntPtr.Zero) throw new Win32Exception();
        try {
            EnumNames names = (module, type, name, parameter) => {
                string id = ((ulong)name.ToInt64() >> 16) == 0 ? "#" + name.ToInt64() : Marshal.PtrToStringUni(name);
                EnumLanguages languages = (m, t, n, language, p) => { groups.Add(Tuple.Create(id, language)); return true; };
                if (!EnumResourceLanguages(module, type, name, languages, IntPtr.Zero)) throw new Win32Exception();
                return true;
            };
            if (!EnumResourceNames(library, (IntPtr)14, names, IntPtr.Zero)) throw new Win32Exception();
        } finally { FreeLibrary(library); }
        if (groups.Count == 0) throw new InvalidDataException("Executable has no icon group.");
        IntPtr update = BeginUpdateResource(executable, false);
        if (update == IntPtr.Zero) throw new Win32Exception();
        bool committed = false;
        try {
            using (var group = new MemoryStream()) using (var writer = new BinaryWriter(group)) {
                writer.Write((ushort)0); writer.Write((ushort)1); writer.Write((ushort)count);
                for (int i = 0; i < count; i++) {
                    int entry = 6 + i * 16;
                    int length = checked((int)BitConverter.ToUInt32(icon, entry + 8));
                    int offset = checked((int)BitConverter.ToUInt32(icon, entry + 12));
                    if (length <= 0 || offset < 0 || offset > icon.Length - length) throw new InvalidDataException("Invalid ICO image.");
                    byte[] image = new byte[length]; Buffer.BlockCopy(icon, offset, image, 0, length);
                    foreach (var resource in groups) {
                        if (!UpdateResource(update, (IntPtr)3, (IntPtr)(30000+i), resource.Item2, image, (uint)length)) throw new Win32Exception();
                    }
                    writer.Write(icon, entry, 12); writer.Write((ushort)(30000+i));
                }
                byte[] data = group.ToArray();
                foreach (var resource in groups) {
                    IntPtr name = resource.Item1.StartsWith("#") ? (IntPtr)int.Parse(resource.Item1.Substring(1)) : Marshal.StringToHGlobalUni(resource.Item1);
                    try { if (!UpdateResource(update, (IntPtr)14, name, resource.Item2, data, (uint)data.Length)) throw new Win32Exception(); }
                    finally { if (!resource.Item1.StartsWith("#")) Marshal.FreeHGlobal(name); }
                }
            }
            if (!EndUpdateResource(update, false)) throw new Win32Exception();
            committed = true;
        } finally { if (!committed) EndUpdateResource(update, true); }
    }
}
