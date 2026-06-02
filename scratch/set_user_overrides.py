import winreg
import ctypes

def set_user_env(name, value):
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        winreg.CloseKey(key)
        print(f"Successfully set User override: {name} = {value}")
        return True
    except Exception as e:
        print(f"Failed to set User variable {name}: {e}")
        return False

def broadcast_settings_change():
    try:
        HWND_BROADCAST = 0xFFFF
        WM_SETTINGCHANGE = 0x001A
        SMTO_ABORTIFHUNG = 0x0002
        result = ctypes.c_long()
        ctypes.windll.user32.SendMessageTimeoutW(
            HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment",
            SMTO_ABORTIFHUNG, 5000, ctypes.byref(result)
        )
        print("Broadcasted environment change signal to OS.")
    except Exception as e:
        print(f"Could not broadcast change: {e}")

def main():
    # Set CLAUDE_CODE_MODEL to use the official Claude Sonnet model at the user level
    set_user_env("CLAUDE_CODE_MODEL", "claude-3-5-sonnet-latest")
    
    # Broadcast to apply changes
    broadcast_settings_change()

if __name__ == "__main__":
    main()
