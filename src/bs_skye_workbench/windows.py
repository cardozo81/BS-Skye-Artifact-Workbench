"""Adaptador Win32 restrito a Windows; sem confiança em USERNAME ou PATH."""
from contextlib import contextmanager
import ctypes as C
from ctypes import wintypes as W
from dataclasses import dataclass
import ntpath
import os
from pathlib import PureWindowsPath
import re


class WindowsControlError(RuntimeError):
    """Controle de plataforma não satisfeito; nunca incluir caminhos ou SIDs na mensagem."""


@dataclass(frozen=True, slots=True)
class WindowsActor:
    name: str
    sid: str

    @property
    def value(self) -> str:
        return f"{self.name} [{self.sid}]"


def local_path(value) -> PureWindowsPath:
    """Validação lexical sem acesso a filesystem, UNC ou dispositivo."""
    path = PureWindowsPath(value)
    if not path.is_absolute() or re.fullmatch(r"[A-Za-z]:", path.drive) is None or len(path.parts) < 2:
        raise WindowsControlError("Use um caminho absoluto em unidade local, não a raiz da unidade.")
    for part in path.parts[1:]:
        if part == ".." or ntpath.isreserved(part):
            raise WindowsControlError("Componente de caminho inválido ou reservado.")
    return path


class _FileInfo(C.Structure):
    _fields_ = [("attributes", W.DWORD), ("creation", W.FILETIME), ("access", W.FILETIME),
                ("write", W.FILETIME), ("volume", W.DWORD), ("size_high", W.DWORD),
                ("size_low", W.DWORD), ("links", W.DWORD), ("index_high", W.DWORD), ("index_low", W.DWORD)]


class _AclInfo(C.Structure):
    _fields_ = [("count", W.DWORD), ("used", W.DWORD), ("free", W.DWORD)]


class _SidAndAttributes(C.Structure):
    _fields_ = [("sid", C.c_void_p), ("attributes", W.DWORD)]


class WindowsApi:
    """APIs locais; handles com ciclo de vida explícito e mensagens sanitizadas."""

    def __init__(self):
        if os.name != "nt":
            raise WindowsControlError("Esta operação exige Windows.")
        k, a = C.WinDLL("kernel32", use_last_error=True), C.WinDLL("advapi32", use_last_error=True)
        ptr = C.c_void_p

        def bind(dll, name, result, *args):
            fn = getattr(dll, name)
            fn.restype, fn.argtypes = result, list(args)
            return fn

        self.close = bind(k, "CloseHandle", W.BOOL, W.HANDLE)
        self.free = bind(k, "LocalFree", ptr, ptr)
        self.process = bind(k, "GetCurrentProcess", W.HANDLE)
        self.thread = bind(k, "GetCurrentThread", W.HANDLE)
        self.open_process_token = bind(a, "OpenProcessToken", W.BOOL, W.HANDLE, W.DWORD, C.POINTER(W.HANDLE))
        self.open_thread_token = bind(a, "OpenThreadToken", W.BOOL, W.HANDLE, W.DWORD, W.BOOL, C.POINTER(W.HANDLE))
        self.token_info = bind(a, "GetTokenInformation", W.BOOL, W.HANDLE, C.c_int, ptr, W.DWORD, C.POINTER(W.DWORD))
        self.username = bind(a, "GetUserNameW", W.BOOL, W.LPWSTR, C.POINTER(W.DWORD))
        self.sid_string = bind(a, "ConvertSidToStringSidW", W.BOOL, ptr, C.POINTER(ptr))
        self.drive_type = bind(k, "GetDriveTypeW", W.UINT, W.LPCWSTR)
        self.dos_device = bind(k, "QueryDosDeviceW", W.DWORD, W.LPCWSTR, W.LPWSTR, W.DWORD)
        self.volume_info = bind(k, "GetVolumeInformationW", W.BOOL, W.LPCWSTR, W.LPWSTR, W.DWORD,
                                C.POINTER(W.DWORD), C.POINTER(W.DWORD), C.POINTER(W.DWORD), W.LPWSTR, W.DWORD)
        self.create_file = bind(k, "CreateFileW", W.HANDLE, W.LPCWSTR, W.DWORD, W.DWORD, ptr,
                                W.DWORD, W.DWORD, W.HANDLE)
        self.file_info = bind(k, "GetFileInformationByHandle", W.BOOL, W.HANDLE, C.POINTER(_FileInfo))
        self.security_info = bind(a, "GetSecurityInfo", W.DWORD, W.HANDLE, C.c_int, W.DWORD,
                                  C.POINTER(ptr), C.POINTER(ptr), C.POINTER(ptr), C.POINTER(ptr), C.POINTER(ptr))
        self.sd_control = bind(a, "GetSecurityDescriptorControl", W.BOOL, ptr, C.POINTER(W.WORD), C.POINTER(W.DWORD))
        self.acl_info = bind(a, "GetAclInformation", W.BOOL, ptr, ptr, W.DWORD, C.c_int)
        self.get_ace = bind(a, "GetAce", W.BOOL, ptr, W.DWORD, C.POINTER(ptr))

    @staticmethod
    def _require(result, message):
        if not result:
            raise WindowsControlError(message)

    def _sid(self, pointer) -> str:
        value = C.c_void_p()
        self._require(self.sid_string(pointer, C.byref(value)), "Não foi possível obter identidade do token.")
        try:
            return C.wstring_at(value)
        finally:
            self.free(value)

    def actor(self) -> WindowsActor:
        # O produto não usa impersonação. Recusar token de thread para não misturar identidades.
        token = W.HANDLE()
        if self.open_thread_token(self.thread(), 0x0008, True, C.byref(token)):
            self.close(token)
            raise WindowsControlError("Sessão com impersonação não suportada.")
        if C.get_last_error() != 1008:  # ERROR_NO_TOKEN
            raise WindowsControlError("Não foi possível verificar o token da thread.")
        self._require(self.open_process_token(self.process(), 0x0008, C.byref(token)), "Token do processo indisponível.")
        try:
            size = W.DWORD()
            self.token_info(token, 1, None, 0, C.byref(size))  # TokenUser
            if C.get_last_error() != 122 or size.value < C.sizeof(_SidAndAttributes):
                raise WindowsControlError("Identidade do processo indisponível.")
            buffer = C.create_string_buffer(size.value)
            self._require(self.token_info(token, 1, buffer, size, C.byref(size)), "Identidade do processo indisponível.")
            sid = self._sid(C.cast(buffer, C.POINTER(_SidAndAttributes)).contents.sid)
            name = C.create_unicode_buffer(257)
            length = W.DWORD(len(name))
            self._require(self.username(name, C.byref(length)), "Nome do operador indisponível.")
            if not name.value or not sid.startswith("S-1-"):
                raise WindowsControlError("Identidade do operador inválida.")
            return WindowsActor(name.value, sid)
        finally:
            self.close(token)

    def check_volume(self, drive: str) -> None:
        root = drive + "\\"
        target = C.create_unicode_buffer(32768)
        if self.drive_type(root) != 3 or not self.dos_device(drive, target, len(target)):
            raise WindowsControlError("A unidade deve ser local e fixa.")
        if not target.value.casefold().startswith("\\device\\harddiskvolume"):
            raise WindowsControlError("Unidade redirecionada ou virtual não autorizada.")
        fs = C.create_unicode_buffer(64)
        self._require(self.volume_info(root, None, 0, None, None, None, fs, len(fs)), "Volume não verificável.")
        if fs.value.upper() != "NTFS":
            raise WindowsControlError("Diretório operacional exige NTFS.")

    @contextmanager
    def handle(self, path, *, directory: bool, security: bool = False, lock: bool = False, source: bool = False,
               publication_root: bool = False):
        # OPEN_REPARSE_POINT impede seguir o componente final; os ancestrais ficam abertos sem SHARE_WRITE ou SHARE_DELETE.
        access = 0x80 | (0x01 if directory else 0) | (0x20000 if security else 0)
        # FILE_READ_ATTRIBUTES / FILE_LIST_DIRECTORY / READ_CONTROL
        if lock:
            access |= 0xC0000000  # GENERIC_READ | GENERIC_WRITE
        # The private publication root must allow the kernel to open the
        # destination directory with FILE_WRITE_DATA during child rename.
        # Only this directory opts in; no DELETE sharing, no ACL grant.
        if publication_root and (not directory or not security or lock or source):
            raise WindowsControlError("Compartilhamento reservado à raiz privada de publicação.")
        share = 0 if lock else (3 if publication_root else (1 if directory or source else 3))
        h = self.create_file(str(path), access, share, None, 4 if lock else 3,
                             0x02200000, None)  # BACKUP_SEMANTICS | OPEN_REPARSE_POINT
        if h is None or h == C.c_void_p(-1).value:
            raise WindowsControlError("Caminho indisponível ou sessão operacional já em uso.")
        try:
            info = _FileInfo()
            self._require(self.file_info(h, C.byref(info)), "Não foi possível verificar o objeto local.")
            if info.attributes & 0x400 or bool(info.attributes & 0x10) != directory:
                raise WindowsControlError("Tipo de objeto inválido ou reparse point não autorizado.")
            if not directory and info.links != 1:
                raise WindowsControlError("Arquivo com hard links não autorizado.")
            yield h
        finally:
            self.close(h)

    def require_private(self, handle, actor: WindowsActor, *, protected: bool = False):
        owner, dacl, sd = C.c_void_p(), C.c_void_p(), C.c_void_p()
        status = self.security_info(handle, 1, 5, C.byref(owner), None, C.byref(dacl), None, C.byref(sd))
        if status != 0 or not sd:
            raise WindowsControlError("Permissões do objeto não verificáveis.")
        try:
            if not owner or self._sid(owner) != actor.sid or not dacl:
                raise WindowsControlError("Objeto deve pertencer ao operador e ter DACL explícita.")
            control, revision = W.WORD(), W.DWORD()
            self._require(self.sd_control(sd, C.byref(control), C.byref(revision)), "DACL não verificável.")
            if protected and not control.value & 0x1000:  # SE_DACL_PROTECTED
                raise WindowsControlError("Diretório operacional deve ter DACL protegida.")
            info = _AclInfo()
            self._require(self.acl_info(dacl, C.byref(info), C.sizeof(info), 2), "DACL não verificável.")
            allowed = {actor.sid, "S-1-3-4", "S-1-5-18", "S-1-5-32-544"}  # OWNER RIGHTS, SYSTEM, Administrators
            if not info.count:
                raise WindowsControlError("DACL vazia.")
            for index in range(info.count):
                ace = C.c_void_p()
                self._require(self.get_ace(dacl, index, C.byref(ace)), "ACE não verificável.")
                if C.c_ubyte.from_address(ace.value).value != 0:  # ACCESS_ALLOWED_ACE_TYPE
                    raise WindowsControlError("DACL contém regra não autorizada.")
                if protected and C.c_ubyte.from_address(ace.value + 1).value & 0x03 != 0x03:
                    raise WindowsControlError("DACL do diretório deve proteger arquivos e subdiretórios por herança.")
                if self._sid(ace.value + 8) not in allowed:
                    raise WindowsControlError("Objeto concede acesso a terceiros.")
        finally:
            self.free(sd)
