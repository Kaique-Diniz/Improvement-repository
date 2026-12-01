"""Backend somente leitura: reutiliza as APIs da sonda NTFS já versionada."""
from contextlib import contextmanager
import ctypes as C
from pathlib import Path

from tools.exp04_win import ntfs_native as win
from tools.exp04_win.ntfs import inventariar
from tools.exp04_win.temporarios import _pasta_registrada
from .tokens import atual


class EscopoIndisponivel(Exception):
    def __init__(self):
        super().__init__('ESCOPO_SINTETICO_NAO_COMPROVADO')


class Nativo:
    def windows(self):
        return win._windows()

    def base(self):
        return Path(_pasta_registrada('f1b32785-6fba-4fcf-9d55-7b8e7f157091'))

    def identidade(self):
        return atual()

    def inventario(self, arquivo):
        return inventariar(arquivo)

    @contextmanager
    def fixar(self, path, *, diretorio=False, ler=False):
        if not self.windows():
            raise EscopoIndisponivel()
        api, handles = win.Api(), []
        try:
            paths = win._caminhos(path)
            if api.drive(paths[0]) != 3:
                raise EscopoIndisponivel()
            snapshots = []
            for i, component in enumerate(paths):
                directory = diretorio or i != len(paths) - 1
                access = 0x80 | (1 if ler and not directory else 0)
                h = api.open(component, access, 3, None, 3, 0x02200000, None)
                if h in (None, C.c_void_p(-1).value):
                    raise EscopoIndisponivel()
                handles.append(h)
                snapshots.append(api.metadados(h, diretorio=directory))
                if i == 0:
                    buf = C.create_unicode_buffer(32768)
                    size = api.final(h, buf, len(buf), 0)
                    if not 0 < size < len(buf) or buf.value.upper() != ('\\\\?\\' + paths[0]).upper():
                        raise EscopoIndisponivel()
            if any(s[0] != snapshots[0][0] for s in snapshots):
                raise EscopoIndisponivel()
            yield handles[-1], snapshots[-1]
            for i, h in enumerate(handles):
                directory = diretorio or i != len(handles) - 1
                info = api.metadados(h, diretorio=directory)
                if info[:5] != snapshots[i][:5] or (not directory and info != snapshots[i]):
                    raise EscopoIndisponivel()
        finally:
            failed = False
            for h in reversed(handles):
                try:
                    if not api.close(h):
                        failed = True
                except Exception:
                    failed = True
            if failed:
                raise EscopoIndisponivel() from None

    def ler(self, path, limite):
        # READ_DATA de objeto sintético, sempre por handle aberto sem seguir links.
        with self.fixar(path, ler=True) as (h, info):
            size = (info[5] << 32) | info[6]
            if size > limite:
                raise EscopoIndisponivel()
            kernel = C.WinDLL('kernel32', use_last_error=True)
            read = kernel.ReadFile
            read.argtypes = [C.c_void_p, C.c_void_p, C.c_uint32, C.POINTER(C.c_uint32), C.c_void_p]
            read.restype = C.c_int32
            buf, count = C.create_string_buffer(limite + 1), C.c_uint32()
            if not read(h, buf, limite + 1, C.byref(count), None) or count.value != size:
                raise EscopoIndisponivel()
            return buf.raw[:count.value]
