"""Before Anki starts: the add-on with its settings, and a first profile."""
import json
import os
import shutil

from anki.lang import set_lang
from aqt.profiles import ProfileManager

BASE = os.environ["ANKI_BASE"]
ADDON = f"{BASE}/addons21/ankiconnect"
# Not under its number: Anki would offer to replace this exact version by a newer one.
shutil.rmtree(f"{BASE}/addons21/2055492159", ignore_errors=True)
shutil.copytree("/opt/ac/plugin", ADDON, dirs_exist_ok=True)
with open(f"{ADDON}/config.json") as f:
    config = json.load(f)
config.update(apiKey=os.environ["ANKICONNECT_KEY"], webBindAddress=os.environ.get("ANKI_BIND", "0.0.0.0"))
with open(f"{ADDON}/config.json", "w") as f:
    json.dump(config, f)

set_lang("en_US")        # the profile's name comes from the translations
pm = ProfileManager(ProfileManager.get_created_base_folder(BASE))
pm.setupMeta()
if not pm.profiles():
    pm.create("User 1")
pm.load(pm.profiles()[0])      # save() writes the open profile too
pm.meta.update(firstRun=False, defaultLang="en_US", updates=False, suppressUpdate=True)
pm.save()
