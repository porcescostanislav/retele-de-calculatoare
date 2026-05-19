# Tipuri de mesaje (identificatori de 1 octet)
MSG_PUBLISH_SCRIPTS  = 1  # Client -> Server: listă scripturi
MSG_PUBLISH_COMMAND  = 2  # Client -> Server: definiție pipeline
MSG_DELETE_COMMAND   = 3  # Client -> Server: ștergere comandă
MSG_EXECUTE_PIPELINE = 4  # Client -> Server: trimitere fișier pentru execuție
MSG_WORKER_REQUEST   = 5  # Server -> Client (Worker): comandă de execuție script local
MSG_LIST_SCRIPTS     = 6  # Client -> Server: cerere listă scripturi disponibile per client
MSG_LIST_COMMANDS    = 7  # Client -> Server: cerere listă pipeline-uri definite

# Răspunsuri
MSG_RESPONSE_OK      = 10 # Succes / Date rezultate
MSG_RESPONSE_ERROR   = 11 # Eroare (mesajul de eroare în payload)

# Setări rețea
DEFAULT_PORT = 5555
DEFAULT_HOST = '0.0.0.0'