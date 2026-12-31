import subprocess,tempfile,sys
from pathlib import Path
import os, shutil
from PIL import Image
folder=Path(__file__).resolve().parent/'out'
chrome = os.environ.get("RSI_CHROME") or shutil.which("google-chrome") or shutil.which("chromium") or str(
    Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe"
)
with tempfile.TemporaryDirectory() as temp:
    args=[chrome,'--user-data-dir='+temp,'--no-first-run','--disable-background-networking','--disable-default-apps','--no-default-browser-check','--disable-gpu','--headless','--hide-scrollbars','--force-device-scale-factor=1','--disable-extensions','--no-pdf-header-footer']
    target=Path(temp)/'RSI.png'
    r=subprocess.run(args+['--window-size=1560,1200','--screenshot='+str(target),(folder/'RSI.svg').as_uri()],capture_output=True,timeout=26)
    r.check_returncode()
    with Image.open(target) as im:
        if im.size != (1560, 1200):
            raise ValueError(im.size)
        im.verify()
    shutil.copyfile(target, folder/'RSI.png')
