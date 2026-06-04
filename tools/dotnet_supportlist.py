"""Dump every nested type / supportlist data in MSI_7B10Led that might hint
at which areas exist per board model.
"""
import clr
from System import Activator, AppDomain
from System.Reflection import Assembly, BindingFlags

MSI_CENTER_DIR = r"C:\Program Files (x86)\MSI\MSI Center"
ML_DIR = rf"{MSI_CENTER_DIR}\Mystic Light"


def _r(_s, a):
    name = a.Name.split(",")[0]
    for d in (ML_DIR, MSI_CENTER_DIR):
        for ext in (".dll", ".exe"):
            try: return Assembly.LoadFrom(f"{d}\\{name}{ext}")
            except: pass
    return None
AppDomain.CurrentDomain.AssemblyResolve += _r

Assembly.LoadFrom(rf"{MSI_CENTER_DIR}\CS_CommonAPI.dll")
asm = Assembly.LoadFrom(rf"{ML_DIR}\MysticLight_AllDevice.dll")

# Find every nested type of MSI_7B10Led
parent = asm.GetType("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led")
print(f"Parent: {parent.FullName}")

# Look for nested types
for t in asm.GetTypes():
    if t.FullName.startswith("MysticLight_AllDevice.Device.MB_Z390.MSI_7B10Led+"):
        suffix = t.FullName.split("+", 1)[1]
        if "Support" in suffix or "Board" in suffix or "Model" in suffix:
            print(f"\n=== {t.FullName} ===")
            print(f"  IsEnum={t.IsEnum} IsClass={t.IsClass}")
            if t.IsEnum:
                for name in t.GetEnumNames():
                    val = int(t.GetField(name).GetRawConstantValue())
                    print(f"    {name:40s} = {val} (0x{val:04X})")
            else:
                # Show fields
                flags = BindingFlags.Public | BindingFlags.NonPublic | BindingFlags.Static | BindingFlags.Instance
                for f in t.GetFields(flags):
                    if not f.Name.startswith("<"):
                        try:
                            v = f.GetValue(None) if f.IsStatic else None
                            print(f"    {f.FieldType.Name} {f.Name}" + (f" = {v}" if v is not None else ""))
                        except Exception as e:
                            print(f"    {f.FieldType.Name} {f.Name}  (unreadable: {e})")

# Also try Class_Fun_MB - was there a method to query supported areas?
print("\n\n=== Class_Fun_MB inspection (board model checks) ===")
fun = asm.GetType("MysticLight_AllDevice.Class_Fun_MB")
flags = BindingFlags.Public | BindingFlags.Static | BindingFlags.Instance | BindingFlags.DeclaredOnly
print("Static fields:")
for f in fun.GetFields(BindingFlags.Public | BindingFlags.Static | BindingFlags.NonPublic | BindingFlags.Static):
    if not f.Name.startswith("<"):
        try:
            v = f.GetValue(None)
            if v is not None and hasattr(v, "__len__"):
                print(f"  {f.Name} ({f.FieldType.Name}) len={len(v) if not isinstance(v, str) else 'str'}")
            else:
                print(f"  {f.Name} ({f.FieldType.Name}) = {v}")
        except Exception as e:
            print(f"  {f.Name}: unreadable: {e}")
