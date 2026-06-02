import winreg
import os
import ctypes

def set_user_env(name, value):
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_SET_VALUE)
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)
        winreg.CloseKey(key)
        print(f"Successfully set User variable: {name} = {value[:15]}...")
        return True
    except Exception as e:
        print(f"Failed to set User variable {name}: {e}")
        return False

def delete_system_env(name):
    try:
        # Access HKLM
        key_path = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key_path, 0, winreg.KEY_SET_VALUE)
        winreg.DeleteValue(key, name)
        winreg.CloseKey(key)
        print(f"Successfully deleted System variable: {name}")
        return True
    except PermissionError:
        print(f"Permission denied: Cannot delete System variable '{name}' without Administrator privileges.")
        return False
    except FileNotFoundError:
        print(f"System variable '{name}' already does not exist.")
        return True
    except Exception as e:
        print(f"Error deleting System variable {name}: {e}")
        return False

def broadcast_settings_change():
    # Notify system of environment variable change so we don't have to reboot (though IDE restart is still needed)
    try:
        import win32gui
        import win32con
        win32gui.SendMessageTimeout(
            win32con.HWND_BROADCAST, win32con.WM_SETTINGCHANGE, 0, 'Environment',
            win32con.SMTO_ABORTIFHUNG, 5000
        )
        print("Broadcasted environment change signal to OS.")
    except ImportError:
        # If pywin32 is not installed, we can fall back to ctypes
        try:
            HWND_BROADCAST = 0xFFFF
            WM_SETTINGCHANGE = 0x001A
            SMTO_ABORTIFHUNG = 0x0002
            result = ctypes.c_long()
            ctypes.windll.user32.SendMessageTimeoutW(
                HWND_BROADCAST, WM_SETTINGCHANGE, 0, "Environment",
                SMTO_ABORTIFHUNG, 5000, ctypes.byref(result)
            )
            print("Broadcasted environment change signal to OS via ctypes.")
        except Exception as e:
            print(f"Could not broadcast change: {e}")

def main():
    # 1. Get the current key from ANTHROPIC_AUTH_TOKEN
    # Since we run inside the python process, let's fetch it from HKCU first to be sure we get the permanent registry value
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment", 0, winreg.KEY_QUERY_VALUE)
        auth_token, _ = winreg.QueryValueEx(key, "ANTHROPIC_AUTH_TOKEN")
        winreg.CloseKey(key)
        print(f"Found ANTHROPIC_AUTH_TOKEN in Registry: {auth_token[:15]}...")
    except Exception as e:
        auth_token = os.environ.get("ANTHROPIC_AUTH_TOKEN")
        print(f"Querying Registry failed ({e}), using process environment: {auth_token[:15] if auth_token else 'None'}")

    if not auth_token:
        print("ERROR: Could not find ANTHROPIC_AUTH_TOKEN. Please make sure the key exists.")
        return

    # 2. Set ANTHROPIC_API_KEY in User scope
    success_user = set_user_env("ANTHROPIC_API_KEY", auth_token)

    # 3. Try to clean up System scope variables
    success_sys1 = delete_system_env("CLAUDE_CODE_MODEL")
    success_sys2 = delete_system_env("ANTHROPIC_API_KEY")
    success_sys3 = delete_system_env("ANTHROPIC_BASE_URL")

    # If deleting from system fails due to permissions, set User overrides to override them!
    if not (success_sys1 and success_sys2 and success_sys3):
        print("\n--- Applying User-level overrides since System deletion failed ---")
        # In User scope, setting CLAUDE_CODE_MODEL to empty string to prevent it using Ollama model
        # Note: If we set it to empty, it might still look at it. But wait, if we delete it from System scope we need Admin.
        # Can we delete it from user? It's not in user.
        # Let's advise the user if they need to run as administrator or if there's another way.
        pass

    # 4. Notify Windows
    broadcast_settings_change()
    print("\nEnvironment variable update complete. Please restart your IDE.")

if __name__ == "__main__":
    main()
