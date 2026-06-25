"""Remove the pet's Claude Code hooks. Restores the pre-install backup if present,
otherwise just drops the `hooks` key. Run by uninstall.ps1."""
import os
import json
import shutil

SETTINGS = os.path.join(os.path.expanduser("~"), ".claude", "settings.json")
BAK = SETTINGS + ".petbak"


def main():
    if os.path.exists(BAK):
        shutil.copyfile(BAK, SETTINGS)
        os.remove(BAK)
        print("Restored original settings from backup.")
        return
    if not os.path.exists(SETTINGS):
        return
    try:
        with open(SETTINGS, "r", encoding="utf-8") as fh:
            cfg = json.load(fh)
    except (ValueError, OSError):
        return
    if "hooks" in cfg:
        del cfg["hooks"]
        with open(SETTINGS, "w", encoding="utf-8") as fh:
            json.dump(cfg, fh, indent=2, ensure_ascii=False)
        print("Removed pet hooks from settings.")


if __name__ == "__main__":
    main()
