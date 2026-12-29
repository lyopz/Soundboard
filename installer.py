"""Windows install bootstrap; no Python needed in packaged edition."""
import os, sys, shutil, subprocess, tempfile, urllib.request, zipfile, hashlib
from pathlib import Path
ZIP_URL='https://download.vb-audio.com/Download_CABLE/VBCABLE_Driver_Pack46.zip'
ZIP_HASH='bc44e8974191a5a2427d6c979e2dab08dbb09925f3f435dfa2f0ba3e45b6eb90'
def ps(code,env=None):
    return subprocess.run(['powershell.exe','-NoProfile','-Command',code],env=env,check=True,capture_output=True,text=True)
def install():
    here=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).parent/'dist'
    app=here/'Soundboard.exe'
    if not app.is_file():raise RuntimeError('Extract the entire ZIP before running Setup.exe.')
    local=Path(os.environ['LOCALAPPDATA'])
    target=local/'Programs'/'Soundboard'
    target.mkdir(parents=True,exist_ok=True)
    shutil.copy2(app,target/'Soundboard.exe')
    env=os.environ.copy();env['SOUNDBOARD_EXE']=str(target/'Soundboard.exe')
    ps("$w=New-Object -ComObject WScript.Shell; foreach($p in @([Environment]::GetFolderPath('Desktop'),[Environment]::GetFolderPath('Programs'))){$s=$w.CreateShortcut((Join-Path $p 'Soundboard.lnk'));$s.TargetPath=$env:SOUNDBOARD_EXE;$s.IconLocation=$env:SOUNDBOARD_EXE+',0';$s.Save();$old=Join-Path $p 'Discord Soundboard.lnk';if(Test-Path -LiteralPath $old){$o=$w.CreateShortcut($old);if($o.TargetPath -eq $env:SOUNDBOARD_EXE){Remove-Item -LiteralPath $old -Force}}}",env)
    if not shutil.which('ffmpeg') and not (local/'Microsoft'/'WinGet'/'Links'/'ffmpeg.exe').exists():
        if shutil.which('winget'):
            print('Installing FFmpeg for MP3 and other audio imports...',flush=True)
            p=subprocess.run(['winget','install','--exact','--id','Gyan.FFmpeg','--accept-source-agreements','--accept-package-agreements','--disable-interactivity'])
            if p.returncode:print('FFmpeg installation did not complete; WAV importing still works.')
        else: print('Windows Package Manager unavailable; WAV importing still works.')
    cable=ps("Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue | Where-Object {$_.FriendlyName -like '*CABLE Output*'} | Select-Object -ExpandProperty FriendlyName").stdout
    if 'cable output' not in cable.lower():
        print('Downloading official VB-Audio virtual cable. Windows will request administrator approval.',flush=True)
        with tempfile.TemporaryDirectory(prefix='SoundboardDriver-') as folder:
            folder=Path(folder)
            req=urllib.request.Request(ZIP_URL,headers={'User-Agent':'Soundboard Setup/1.0'})
            with urllib.request.urlopen(req,timeout=45) as r:data=r.read(4_000_001)
            if len(data)>4_000_000 or hashlib.sha256(data).hexdigest()!=ZIP_HASH:raise ValueError('Driver download differs from verified package; not installing.')
            archive=folder/'driver.zip';archive.write_bytes(data)
            with zipfile.ZipFile(archive) as z:
                for item in z.infolist():
                    if not (folder/item.filename).resolve().is_relative_to(folder.resolve()):raise ValueError('Unsafe driver archive')
                z.extractall(folder)
            setup=next(folder.rglob('VBCABLE_Setup_x64.exe'))
            env['SOUNDBOARD_DRIVER_PATH']=str(setup)
            verdict=ps("$s=Get-AuthenticodeSignature -LiteralPath $env:SOUNDBOARD_DRIVER_PATH; if ($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -match 'BUREL VINCENT') { Write-Output 'VERIFIED' }",env).stdout
            if 'VERIFIED' not in verdict:raise RuntimeError('Driver signature verification failed; not launching.')
            ps('Start-Process -FilePath $env:SOUNDBOARD_DRIVER_PATH -Verb RunAs -Wait',env)
        print('Restart if the vendor installer requests it. Setup never reboots automatically.')
    else:print('VB-CABLE already installed.')
    print('Installed Soundboard. Open it from Desktop or Start. In your game or voice app select CABLE Output as the microphone. Keep your real headset or speakers as the output.')
    print('Your personal clips and levels remain in Local AppData/Soundboard.')
if __name__=='__main__':
    try:install()
    except Exception as e:
        print('Setup could not finish:',e)
        input('Press Enter to close.');sys.exit(1)
    input('Press Enter to finish.')
