import threading
import queue


class ServerCore:
    def __init__(self):
        self.script_to_client = {}
        self.commands = {}
        self.active_clients = {}
        self.client_inventory = {}
        # Tracks clients that have already published scripts in this session.
        # A client may not re-publish scripts during the same connection (Req 2.1).
        self.scripts_locked = set()
        # Per-client queue for worker responses. The pipeline handler waits on this
        # instead of calling recv_msg(worker_sock) directly, so each socket has
        # exactly one reader thread (handle_client) and no race conditions.
        self.worker_queues = {}
        self.lock = threading.Lock()

    # --- connection lifecycle ---

    def init_connection(self, client_id):
        with self.lock:
            self.worker_queues[client_id] = queue.Queue()

    def is_scripts_locked(self, client_id):
        with self.lock:
            return client_id in self.scripts_locked

    def register_client(self, client_id, sock, scripts):
        with self.lock:
            self.active_clients[client_id] = sock
            self.client_inventory[client_id] = scripts
            for s in scripts:
                self.script_to_client[s] = client_id
            self.scripts_locked.add(client_id)
            print(f"[CORE] Client {client_id} înregistrat cu {len(scripts)} scripturi.")

    def remove_client(self, client_id):
        # Disconnect policy: scripts owned by this client are removed from the map.
        # Commands that reference those scripts are NOT deleted — they fail gracefully
        # at execution time when get_worker_socket() returns None (lazy invalidation).
        with self.lock:
            if client_id in self.client_inventory:
                for s in self.client_inventory[client_id]:
                    if self.script_to_client.get(s) == client_id:
                        del self.script_to_client[s]
                del self.client_inventory[client_id]
            if client_id in self.active_clients:
                del self.active_clients[client_id]
            self.scripts_locked.discard(client_id)
            self.worker_queues.pop(client_id, None)
            print(f"[CORE] Client {client_id} eliminat.")

    # --- worker queue ---

    def put_worker_result(self, client_id, msg_type, payload):
        with self.lock:
            q = self.worker_queues.get(client_id)
        if q:
            q.put((msg_type, payload))

    def get_worker_queue(self, client_id):
        with self.lock:
            return self.worker_queues.get(client_id)

    # --- commands ---

    def add_command(self, name, scripts):
        with self.lock:
            self.commands[name] = scripts
            print(f"[CORE] Comanda '{name}' salvată: {scripts}")

    def delete_command(self, name):
        with self.lock:
            if name in self.commands:
                del self.commands[name]
                return True
            return False

    def get_pipeline(self, name):
        with self.lock:
            return self.commands.get(name)

    def get_worker_socket(self, script_name):
        with self.lock:
            client_id = self.script_to_client.get(script_name)
            return self.active_clients.get(client_id)

    def get_script_owner_id(self, script_name):
        with self.lock:
            return self.script_to_client.get(script_name)

    def find_script_conflicts(self, client_id, scripts):
        with self.lock:
            return [s for s in scripts
                    if s in self.script_to_client and self.script_to_client[s] != client_id]

    def get_scripts_by_client(self):
        with self.lock:
            return {cid: list(scripts) for cid, scripts in self.client_inventory.items()}

    def get_all_commands(self):
        with self.lock:
            return {name: list(scripts) for name, scripts in self.commands.items()}
