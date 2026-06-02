import winreg
import ctypes
import sys
import os

def is_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except:
        return False

def run_as_admin():
    # Relaunch the script with Administrator privileges and absolute paths
    script_path = os.path.abspath(__file__)
    ctypes.windll.shell32.ShellExecuteW(
        None, "runas", sys.executable, f'"{script_path}"', os.path.dirname(script_path), 1
    )

def modify_registry():
    # 1. Read token from user Environment
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_READ)
        auth_token, _ = winreg.QueryValueEx(key, "ANTHROPIC_AUTH_TOKEN")
        winreg.CloseKey(key)
    except Exception as e:
        print(f"Failed to read ANTHROPIC_AUTH_TOKEN: {e}")
        return

    # 2. Set ANTHROPIC_API_KEY in User Environment
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, "ANTHROPIC_API_KEY", 0, winreg.REG_SZ, auth_token)
        winreg.CloseKey(key)
        print("Set User ANTHROPIC_API_KEY successfully.")
    except Exception as e:
        print(f"Failed to set User ANTHROPIC_API_KEY: {e}")

    # 3. Delete System environment variables
    system_vars = ["CLAUDE_CODE_MODEL", "ANTHROPIC_API_KEY", "ANTHROPIC_BASE_URL"]
    key_path = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path, 0, winreg.KEY_SET_VALUE)
        for var in system_vars:
            try:
                winreg.DeleteValue(key, var)
                print(f"Deleted System variable: {var}")
            except FileNotFoundError:
                print(f"System variable {var} already deleted or not found.")
            except Exception as ex:
                print(f"Error deleting {var}: {ex}")
        winreg.CloseKey(key)
    except Exception as e:
        print(f"Failed to open HKLM for writing: {e}")

    # 4. Broadcast changes
    try:
        HWND_BROADCAST = 0xFFFF
        WM_SETTINGCHANGE = 0x001A
        SMTO_ABORTIFHUNG = 0x0002
        result = ctypes.c_long()
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment",
            SMTO_ABORTIFHUNG, 5000, ctypes.byref(result)
        )
        print("Broadcasted environment change.")
    except Exception as e:
        print(f"Failed to broadcast change: {e}")

if __name__ == "__main__":
    if is_admin():
        modify_registry()
        input("\nUpdate complete. Press Enter to close...")
    else:
        print("Requesting Administrator privileges...")
        run_as_admin()
