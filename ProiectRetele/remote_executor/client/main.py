import socket
import threading
import json
import struct
import sys
import os
import subprocess
import queue  # Necesar pentru comunicarea între thread-uri

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from common.constants import *
from common.networking import send_msg, recv_msg


class RemoteClient:
    def __init__(self, host='127.0.0.1', port=DEFAULT_PORT):
        self.host = host
        self.port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.scripts_dir = os.path.join(os.path.dirname(__file__), "scripts")
        self.input_dir = "/app/input"
        self.output_dir = "/app/output"
        # Coadă pentru a trimite răspunsurile de la socket la UI
        self.response_queue = queue.Queue()

        if not os.path.exists(self.scripts_dir):
            os.makedirs(self.scripts_dir)

    def start(self):
        try:
            self.sock.connect((self.host, self.port))
            print(f"[*] Conectat la server la {self.host}:{self.port}")

            # Singurul thread care are voie să facă recv_msg
            threading.Thread(target=self._main_receiver_loop, daemon=True).start()

            # Publicăm scripturile la început
            self.publish_scripts()
            self._ui_loop()

        except Exception as e:
            print(f"[-] Eroare: {e}")
        finally:
            self.sock.close()

    def _main_receiver_loop(self):
        """Singura funcție care citește date de pe socket."""
        try:
            while True:
                m_type, payload = recv_msg(self.sock)
                if m_type is None: break

                # Dacă e o sarcină pentru worker, o executăm imediat
                if m_type == MSG_WORKER_REQUEST:
                    threading.Thread(target=self._handle_worker_task, args=(payload,)).start()
                # Dacă e un răspuns la o comandă UI, îl punem în coadă
                else:
                    self.response_queue.put((m_type, payload))
        except Exception as e:
            print(f"[-] Receptor oprit: {e}")

    def _handle_worker_task(self, payload):
        """Execută scriptul și trimite rezultatul înapoi."""
        name_len = struct.unpack("!H", payload[:2])[0]
        script_name = payload[2:2 + name_len].decode()
        input_data = payload[2 + name_len:]

        result, success = self._execute_local_script(script_name, input_data)
        send_msg(self.sock, MSG_RESPONSE_OK if success else MSG_RESPONSE_ERROR, result)

    def _execute_local_script(self, name, data):
        path = os.path.join(self.scripts_dir, name)
        if not os.path.exists(path): return b"Script lipsa", False
        try:
            # Folosim python sau bash în funcție de extensie
            cmd = [sys.executable, path] if name.endswith('.py') else ['bash', path]
            proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            stdout, stderr = proc.communicate(input=data)
            return (stdout if proc.returncode == 0 else stderr), (proc.returncode == 0)
        except Exception as e:
            return str(e).encode(), False

    def _wait_for_response(self):
        """Așteaptă un mesaj din coada de răspunsuri (fără să blocheze socket-ul)."""
        return self.response_queue.get()

    def publish_scripts(self):
        files = [f for f in os.listdir(self.scripts_dir) if os.path.isfile(os.path.join(self.scripts_dir, f))]
        send_msg(self.sock, MSG_PUBLISH_SCRIPTS, json.dumps(files))
        _, resp = self._wait_for_response()
        print(f"[SERVER] {resp.decode()}")

    def _ui_loop(self):
        while True:
            print("\n--- MENIU ---")
            print("1. Publică comandă (pipeline)")
            print("2. Șterge comandă")
            print("3. Execută pipeline")
            print("4. Listează scripturi disponibile")
            print("5. Listează pipeline-uri disponibile")
            print("q. Ieșire")
            choice = input("> ")

            if choice == '1':
                name = input("Nume comandă: ")
                scripts = input("Scripturi (S1,S2): ").replace(" ", "").split(",")
                send_msg(self.sock, MSG_PUBLISH_COMMAND, json.dumps({"name": name, "scripts": scripts}))
                _, r = self._wait_for_response()
                print(f"Res: {r.decode()}")

            elif choice == '2':
                name = input("Nume de șters: ")
                send_msg(self.sock, MSG_DELETE_COMMAND, name)
                _, r = self._wait_for_response()
                print(f"Res: {r.decode()}")

            elif choice == '3':
                name = input("Nume fișier de intrare (din /app/input/): ").strip()
                file_path = os.path.join(self.input_dir, name)
                if os.path.exists(file_path):
                    cmd_name = os.path.splitext(os.path.basename(file_path))[0]
                    print(f"[*] Comandă identificată: '{cmd_name}'")
                    with open(file_path, "rb") as f:
                        data = f.read()
                    name_bytes = cmd_name.encode()
                    payload = struct.pack("!H", len(name_bytes)) + name_bytes + data
                    send_msg(self.sock, MSG_EXECUTE_PIPELINE, payload)

                    m_type, resp = self._wait_for_response()
                    if m_type == MSG_RESPONSE_OK:
                        os.makedirs(self.output_dir, exist_ok=True)
                        out_path = os.path.join(self.output_dir, f"result_{cmd_name}.out")
                        with open(out_path, "wb") as f:
                            f.write(resp)
                        print(f"[+] Rezultat salvat in output/result_{cmd_name}.out")
                    else:
                        print(f"[-] Eroare: {resp.decode()}")
                else:
                    available = os.listdir(self.input_dir) if os.path.exists(self.input_dir) else []
                    print(f"[-] Fișierul '{name}' nu există în /app/input/")
                    if available:
                        print(f"    Disponibile: {', '.join(available)}")
            elif choice == '4':
                send_msg(self.sock, MSG_LIST_SCRIPTS, b"")
                _, r = self._wait_for_response()
                scripts_map = json.loads(r.decode())
                if not scripts_map:
                    print("[*] Niciun client conectat cu scripturi.")
                else:
                    print("\n--- Scripturi disponibile ---")
                    for client_id, scripts in scripts_map.items():
                        print(f"  {client_id}:")
                        for s in scripts:
                            print(f"    - {s}")

            elif choice == '5':
                send_msg(self.sock, MSG_LIST_COMMANDS, b"")
                _, r = self._wait_for_response()
                commands_map = json.loads(r.decode())
                if not commands_map:
                    print("[*] Niciun pipeline definit.")
                else:
                    print("\n--- Pipeline-uri disponibile ---")
                    for name, scripts in commands_map.items():
                        print(f"  {name}: {' -> '.join(scripts)}")

            elif choice == 'q':
                break


if __name__ == "__main__":
    # Citim adresa serverului din variabila de mediu sau folosim default
    server_addr = os.getenv('SERVER_HOST', '127.0.0.1')
    client = RemoteClient(host=server_addr)
    client.start()