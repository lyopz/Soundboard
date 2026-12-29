$ErrorActionPreference='Stop'
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe test_soundboard.py
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name Soundboard --collect-all sounddevice --collect-all _sounddevice_data --add-data "shared;shared" deck.py
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --console --name Setup installer.py
