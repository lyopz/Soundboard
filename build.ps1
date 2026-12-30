$ErrorActionPreference='Stop'
python -m venv .venv
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt
& .\.venv\Scripts\python.exe test_soundboard.py
& .\.venv\Scripts\python.exe test_beat_lab.py
& .\.venv\Scripts\python.exe test_pad_layout.py
& .\.venv\Scripts\python.exe test_performance_lab.py
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --clean --onefile --windowed --name Soundboard --icon assets/soundboard.ico --add-data "assets;assets" --collect-all sounddevice --collect-all _sounddevice_data --add-data "shared;shared" deck.py
& .\.venv\Scripts\python.exe -m PyInstaller --noconfirm --onefile --console --name Setup --icon assets/soundboard.ico installer.py
