"""Opt-in, Windows RegisterHotKey-only pad shortcuts. No hooks or keyboard logging."""
import ctypes,queue,re,threading
from ctypes import wintypes

EMERGENCY='Ctrl+Alt+F11'
WM_HOTKEY=0x0312
MOD_NOREPEAT=0x4000
MODS={'Alt':0x0001,'Ctrl':0x0002,'Shift':0x0004}
EMERGENCY_ID=1

def key_spec(value):
    parts=value.split('+');key=parts[-1]
    mods=MOD_NOREPEAT
    for name in parts[:-1]:
        if name not in MODS:raise ValueError('Unsupported modifier')
        mods|=MODS[name]
    if re.fullmatch(r'[A-Z0-9]',key):vk=ord(key)
    elif re.fullmatch(r'F(?:[1-9]|1[0-2])',key):vk=111+int(key[1:])
    else:raise ValueError('Unsupported key')
    return mods,vk

def prohibited(value):
    parts=value.split('+');key=parts[-1]
    if value==EMERGENCY:return 'reserved emergency unlock'
    if key=='F12':return 'Windows debugger key F12'
    if key=='F4' and 'Alt' in parts[:-1]:return 'Windows Alt+F4 close command'
    return None

class WinAPI:
    def __init__(self):
        self.user=ctypes.WinDLL('user32',use_last_error=True)
        self.user.RegisterHotKey.argtypes=[wintypes.HWND,ctypes.c_int,wintypes.UINT,wintypes.UINT]
        self.user.RegisterHotKey.restype=wintypes.BOOL
        self.user.UnregisterHotKey.argtypes=[wintypes.HWND,ctypes.c_int]
        self.user.UnregisterHotKey.restype=wintypes.BOOL
        self.user.PeekMessageW.argtypes=[ctypes.POINTER(wintypes.MSG),wintypes.HWND,wintypes.UINT,wintypes.UINT,wintypes.UINT]
        self.user.PeekMessageW.restype=wintypes.BOOL
        self.msg=wintypes.MSG()
        # Create this thread's message queue. Only WM_HOTKEY is read later.
        self.user.PeekMessageW(ctypes.byref(self.msg),None,0,0,0)
    def register(self,ident,mods,vk):
        return bool(self.user.RegisterHotKey(None,ident,mods,vk))
    def unregister(self,ident):
        return bool(self.user.UnregisterHotKey(None,ident))
    def peek(self):
        if self.user.PeekMessageW(ctypes.byref(self.msg),None,WM_HOTKEY,WM_HOTKEY,1):
            return int(self.msg.wParam)
        return None

def register_batch(api,bindings):
    # Emergency is registered before ANY pad key. If unavailable, fail closed.
    emods,evk=key_spec(EMERGENCY)
    if not api.register(EMERGENCY_ID,emods,evk):
        return {},[], 'Emergency Ctrl+Alt+F11 is already in use; PAD LOCK remains off.'
    registered={EMERGENCY_ID:(EMERGENCY,None)};skipped=[]
    try:
        for key,pad in bindings:
            why=prohibited(key)
            if why:skipped.append((key,why));continue
            try:mods,vk=key_spec(key)
            except ValueError as exc:skipped.append((key,str(exc)));continue
            ident=len(registered)+1
            if api.register(ident,mods,vk):registered[ident]=(key,pad)
            else:skipped.append((key,'already in use or rejected by Windows'))
    except Exception:
        for ident in registered:
            try:api.unregister(ident)
            except Exception:pass
        raise
    return registered,skipped,None

class GlobalHotkeys:
    def __init__(self,api_factory=WinAPI):
        self.api_factory=api_factory;self.thread=None;self.stop_event=None
        self.events=queue.SimpleQueue();self.active=False
    def drain(self):
        while True:
            try:yield self.events.get_nowait()
            except queue.Empty:return
    def start(self,bindings):
        if not self.stop():return dict(ok=False,registered={},skipped=[],error='Previous lock is still releasing.')
        ready=queue.Queue(maxsize=1);self.stop_event=threading.Event()
        self.thread=threading.Thread(target=self._run,args=(tuple(bindings),ready,self.stop_event),name='SoundboardHotkeys',daemon=True)
        self.thread.start()
        try:result=ready.get(timeout=3)
        except queue.Empty:
            self.stop()
            return dict(ok=False,registered={},skipped=[],error='Hotkey registration timed out; lock cancelled.')
        if not result['ok']:self.stop()
        return result
    def _run(self,bindings,ready,stop_event):
        registered={};sent=False;api=None
        try:
            api=self.api_factory()
            registered,skipped,error=register_batch(api,bindings)
            pads={key:pad for key,pad in registered.values() if pad is not None}
            if not pads:
                ready.put(dict(ok=False,registered={},skipped=skipped,error=error or 'No assigned pad keys could be registered.'))
                sent=True;return
            self.active=True
            ready.put(dict(ok=True,registered=pads,skipped=skipped,error=None));sent=True
            while not stop_event.is_set():
                while not stop_event.is_set():
                    ident=api.peek()
                    if ident is None:break
                    if ident==EMERGENCY_ID:
                        # Free globally registered keys immediately, not via GUI thread.
                        self.events.put(('unlock',None));stop_event.set();break
                    if ident in registered:
                        key,pad=registered[ident]
                        self.events.put(('pad',pad))
                stop_event.wait(.012)
        except Exception as exc:
            if sent:self.events.put(('error',str(exc)))
            else:ready.put(dict(ok=False,registered={},skipped=[],error=str(exc)))
        finally:
            if api is not None:
                for ident in registered:
                    try:api.unregister(ident)
                    except Exception:pass
            self.active=False
    def stop(self):
        if self.stop_event is not None:self.stop_event.set()
        if self.thread is not None and self.thread.is_alive():
            self.thread.join(timeout=2)
            if self.thread.is_alive():return False
        self.thread=None;self.stop_event=None;self.active=False
        list(self.drain())
        return True
