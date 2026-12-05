"""Fail-closed Linux namespaces runner; never execute Python on the app host."""
import os,shutil,subprocess,tempfile,ctypes,ctypes.util,errno
from pathlib import Path


def _filter(folder):
    library=ctypes.util.find_library('seccomp')
    if not library:raise RuntimeError('Защита изолированного Python (seccomp) не установлена.')
    lib=ctypes.CDLL(library)
    lib.seccomp_init.argtypes=[ctypes.c_uint32];lib.seccomp_init.restype=ctypes.c_void_p
    lib.seccomp_syscall_resolve_name.argtypes=[ctypes.c_char_p];lib.seccomp_syscall_resolve_name.restype=ctypes.c_int
    lib.seccomp_rule_add.argtypes=[ctypes.c_void_p,ctypes.c_uint32,ctypes.c_int,ctypes.c_uint];lib.seccomp_rule_add.restype=ctypes.c_int
    lib.seccomp_export_bpf.argtypes=[ctypes.c_void_p,ctypes.c_int];lib.seccomp_export_bpf.restype=ctypes.c_int
    lib.seccomp_release.argtypes=[ctypes.c_void_p]
    context=lib.seccomp_init(0x7fff0000)
    if not context:raise RuntimeError('Не удалось подготовить защиту Python.')
    handle=(folder/'filter.bpf').open('w+b')
    try:
        for name in ('clone','clone3','fork','vfork','unshare','setns','ptrace','mount','memfd_create','memfd_secret','shmget','shmat','shmdt','shmctl','msgget','msgsnd','msgrcv','semget','semop','io_uring_setup','io_uring_enter','io_uring_register'):
            number=lib.seccomp_syscall_resolve_name(name.encode())
            if number<0:
                if name in ('clone','clone3'):raise RuntimeError('Библиотека seccomp слишком старая для изоляции Python.')
                continue
            if lib.seccomp_rule_add(context,0x50000|errno.EPERM,number,0)!=0:raise RuntimeError('Не удалось запретить создание процессов Python.')
        if lib.seccomp_export_bpf(context,handle.fileno())!=0:raise RuntimeError('Не удалось подготовить фильтр Python.')
        handle.seek(0);return handle
    except Exception:
        handle.close();raise
    finally:lib.seccomp_release(context)


def _command(folder,codefile,filter_fd):
    bwrap=shutil.which('bwrap');limit=shutil.which('prlimit')
    if not bwrap or not limit or not Path('/usr/bin/python3').is_file():
        raise RuntimeError('Изолированный Python не установлен. Код можно скачать, но запуск недоступен.')
    command=[limit,'--as=268435456','--cpu=3','--fsize=65536','--nproc=64',bwrap,
        '--unshare-all','--cap-drop','ALL','--die-with-parent','--new-session','--clearenv','--setenv','PATH','/usr/bin',
        '--setenv','HOME','/work','--ro-bind','/usr','/usr']
    for path in ('/lib','/lib64'):
        if Path(path).exists():command+=['--ro-bind',path,path]
    return command+['--size','16777216','--tmpfs','/tmp','--proc','/proc','--dir','/dev','--ro-bind','/dev/null','/dev/null','--ro-bind',str(folder),'/work','--chdir','/tmp','--remount-ro','/',
                    '--seccomp',str(filter_fd),'/usr/bin/python3','-I','-S','-B',codefile]


def run(code):
    if not isinstance(code,str) or not code.strip() or len(code)>12000:raise ValueError('Код: от 1 до 12 000 символов.')
    with tempfile.TemporaryDirectory(prefix='nuva-python-') as name:
        folder=Path(name);(folder/'code.py').write_text(code)
        with _filter(folder) as policy, (folder/'stdout').open('wb') as out:
            try:
                result=subprocess.run(_command(folder,'/work/code.py',policy.fileno()),stdout=out,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,
                    env={'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},timeout=8,start_new_session=True,pass_fds=(policy.fileno(),))
            except subprocess.TimeoutExpired:return {'ok':False,'output':'Превышено время выполнения (8 секунд).','exit_code':None}
        output=(folder/'stdout').read_bytes()[:32000].decode('utf-8',errors='replace')
        if 'bwrap:' in output or 'prlimit:' in output:
            raise RuntimeError('Операционная система не разрешила изоляцию Python. Небезопасный запуск не выполнялся.')
        return {'ok':result.returncode==0,'output':output,'exit_code':result.returncode}
