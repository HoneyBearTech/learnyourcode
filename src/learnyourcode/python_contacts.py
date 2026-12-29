"""The Python functions that touch the outside world, by full name.

Only these are reported as contact, some of them only when their first argument settles it. Any other
function of a module in `CONTACT_MODULES`, unless it is in `HARMLESS`, is reported as "couldn't tell".
Creating a connection, a client or a session counts as contact.
"""

from learnyourcode.project import COMMANDS, DATABASE, ENVIRONMENT, FILES, NETWORK

_FILE_CALLS = {
    "builtins": "open",
    "io": "open open_code FileIO",
    "codecs": "open",
    "fileinput": "input FileInput",
    "glob": "glob iglob",
    "gzip": "open GzipFile",
    "bz2": "open BZ2File",
    "lzma": "open LZMAFile",
    "zipfile": "ZipFile is_zipfile",
    "tarfile": "open is_tarfile",
    "os": (
        "open chdir getcwd getcwdb listdir scandir walk fwalk stat lstat fstat statvfs access mkdir "
        "makedirs mkfifo remove unlink rmdir removedirs rename renames replace link symlink readlink "
        "chmod chown lchown truncate utime"
    ),
    "os.path": (
        "exists lexists isfile isdir islink isjunction ismount getsize getmtime getatime getctime "
        "realpath samefile"
    ),
    "pathlib.Path": (
        "open read_text read_bytes write_text write_bytes touch mkdir unlink rmdir rename replace iterdir "
        "glob rglob walk stat lstat exists is_file is_dir is_symlink is_junction is_mount is_socket "
        "is_fifo owner group readlink resolve samefile chmod lchmod symlink_to hardlink_to copy "
        "copy_into move move_into"
    ),
    "shutil": (
        "copy copy2 copyfile copymode copystat copytree move rmtree make_archive unpack_archive disk_usage "
        "chown which"
    ),
    "tempfile": ("TemporaryFile NamedTemporaryFile TemporaryDirectory mkstemp mkdtemp mktemp"),
}
_NETWORK_CALLS = {
    "socket": (
        "socket create_connection create_server getaddrinfo gethostbyname gethostbyname_ex gethostbyaddr "
        "getfqdn getnameinfo"
    ),
    "urllib.request": "urlopen urlretrieve",
    "http.client": "HTTPConnection HTTPSConnection",
    "http.server": "HTTPServer ThreadingHTTPServer",
    "requests": "get post put patch delete head options request Session session",
    "httpx": "get post put patch delete head options request stream Client AsyncClient",
    "aiohttp": "request ClientSession",
    "urllib3": "request PoolManager ProxyManager HTTPConnectionPool HTTPSConnectionPool",
    "smtplib": "SMTP SMTP_SSL LMTP",
    "ftplib": "FTP FTP_TLS",
    "imaplib": "IMAP4 IMAP4_SSL",
    "poplib": "POP3 POP3_SSL",
    "asyncio": "open_connection start_server",
}
_DATABASE_CALLS = {
    "sqlite3": "connect",
    "aiosqlite": "connect",
    "psycopg": "connect",
    "psycopg.Connection": "connect",
    "psycopg.AsyncConnection": "connect",
    "psycopg2": "connect",
    "asyncpg": "connect create_pool",
    "pymysql": "connect",
    "MySQLdb": "connect",
    "mysql.connector": "connect",
    "pyodbc": "connect",
    "oracledb": "connect create_pool",
    "duckdb": "connect",
    "pymongo": "MongoClient AsyncMongoClient",
    "redis": "Redis StrictRedis from_url",
    "sqlalchemy": "create_engine",
    "sqlalchemy.ext.asyncio": "create_async_engine",
}
_COMMAND_CALLS = {
    "subprocess": "run Popen call check_call check_output getoutput getstatusoutput",
    "os": (
        "system popen startfile posix_spawn posix_spawnp execl execle execlp execlpe execv execve execvp "
        "execvpe spawnl spawnle spawnlp spawnlpe spawnv spawnve spawnvp spawnvpe"
    ),
    "pty": "spawn",
    "asyncio": "create_subprocess_exec create_subprocess_shell",
}
_ENVIRONMENT_CALLS = {"os": "getenv getenvb putenv unsetenv"}

CONTACTS = {
    f"{module}.{name}": kind
    for kind, table in (
        (FILES, _FILE_CALLS),
        (NETWORK, _NETWORK_CALLS),
        (DATABASE, _DATABASE_CALLS),
        (COMMANDS, _COMMAND_CALLS),
        (ENVIRONMENT, _ENVIRONMENT_CALLS),
    )
    for module, names in table.items()
    for name in names.split()
}

# Modules that exist to make contact, so an unlisted function of theirs might too.
CONTACT_MODULES = frozenset(
    {"os", "os.path", "shutil", "tempfile", "subprocess", "pty"}
    | {name for name in _NETWORK_CALLS if name != "asyncio"}
    | {name for name in _DATABASE_CALLS if not name.startswith("sqlalchemy")}
)

# Functions of `os` that only work on text or ask about the running program itself.
HARMLESS = frozenset(
    f"os.{name}"
    for name in (
        "fspath fsencode fsdecode strerror urandom cpu_count getpid getppid getuid geteuid getgid getegid "
        "path.join path.basename path.dirname path.split path.splitext path.splitdrive path.splitroot "
        "path.normpath path.normcase path.isabs path.commonprefix path.commonpath"
    ).split()
)

# These work on a file or an address, or on something in memory. What the first argument has to be for
# contact to be certain; `_FileReader.first_argument` in python_reader.py says what it is.
NEEDED_TARGETS = {
    **dict.fromkeys(
        (
            "gzip.open gzip.GzipFile bz2.open bz2.BZ2File lzma.open lzma.LZMAFile zipfile.ZipFile "
            "zipfile.is_zipfile tarfile.open tarfile.is_tarfile"
        ).split(),
        ("text",),
    ),
    **dict.fromkeys("sqlite3.connect aiosqlite.connect duckdb.connect".split(), ("text",)),
    **dict.fromkeys("urllib.request.urlopen urllib.request.urlretrieve".split(), ("url",)),
    **dict.fromkeys(
        "sqlalchemy.create_engine sqlalchemy.ext.asyncio.create_async_engine".split(), ("address",)
    ),
}

# On an object of unknown type, these names suggest a file but prove nothing.
FILE_METHODS = frozenset(
    {"read_text", "read_bytes", "write_text", "write_bytes", "iterdir", "rglob", "is_file", "is_dir"}
)
