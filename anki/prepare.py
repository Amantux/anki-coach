"""Before Anki starts: the add-on with its settings, and a first profile."""
import json
import os
import shutil

from aqt.profiles import ProfileManager

ADDON = "/data/addons21/2055492159"
shutil.copytree("/opt/ac/plugin", ADDON, dirs_exist_ok=True)
with open(f"{ADDON}/config.json") as f:
    config = json.load(f)
config.update(apiKey=os.environ["ANKICONNECT_KEY"], webBindAddress="0.0.0.0")
with open(f"{ADDON}/config.json", "w") as f:
    json.dump(config, f)

pm = ProfileManager(ProfileManager.get_created_base_folder("/data"))
pm.setupMeta()
if not pm.profiles():
    pm.create("User 1")
pm.meta.update(firstRun=False, defaultLang="en_US", updates=False, suppressUpdate=True)
pm.save()
