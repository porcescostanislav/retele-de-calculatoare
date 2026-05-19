import socket
import threading
import json
import queue
import struct
import sys
import os

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from common.constants import *
from common.networking import send_msg, recv_msg
from server.core import ServerCore

core = ServerCore()

WORKER_TIMEOUT = 30  # seconds to wait for a worker response


def execute_pipeline(sock, client_id, payload):
    name_len = struct.unpack("!H", payload[:2])[0]
    cmd_name = payload[2:2 + name_len].decode()
    current_data = payload[2 + name_len:]

    pipeline = core.get_pipeline(cmd_name)
    if not pipeline:
        send_msg(sock, MSG_RESPONSE_ERROR, "Eroare: Comanda nu există.")
        return

    print(f"[PIPELINE] Pornire execuție '{cmd_name}' pentru {client_id}")

    for script in pipeline:
        worker_sock = core.get_worker_socket(script)
        worker_id = core.get_script_owner_id(script)

        if not worker_sock or not worker_id:
            send_msg(sock, MSG_RESPONSE_ERROR,
                     f"Eroare: Scriptul '{script}' sau deținătorul sunt offline.")
            return

        script_bytes = script.encode()
        worker_payload = struct.pack("!H", len(script_bytes)) + script_bytes + current_data
        send_msg(worker_sock, MSG_WORKER_REQUEST, worker_payload)

        # handle_client for worker_id continues to run and routes the
        # MSG_RESPONSE_OK/ERROR into this queue, even when worker_id == client_id.
        worker_queue = core.get_worker_queue(worker_id)
        try:
            w_type, w_result = worker_queue.get(timeout=WORKER_TIMEOUT)
        except queue.Empty:
            send_msg(sock, MSG_RESPONSE_ERROR,
                     f"Timeout la pasul '{script}' (worker nu a răspuns în {WORKER_TIMEOUT}s).")
            return

        if w_type != MSG_RESPONSE_OK:
            send_msg(sock, MSG_RESPONSE_ERROR,
                     f"Eroare la pasul '{script}': {w_result.decode()}")
            return

        current_data = w_result

    send_msg(sock, MSG_RESPONSE_OK, current_data)


def handle_client(sock, addr):
    client_id = f"{addr[0]}:{addr[1]}"
    print(f"[SERVER] Conexiune nouă de la {client_id}")
    core.init_connection(client_id)

    try:
        while True:
            msg_type, payload = recv_msg(sock)
            if msg_type is None:
                break

            if msg_type == MSG_PUBLISH_SCRIPTS:
                if core.is_scripts_locked(client_id):
                    send_msg(sock, MSG_RESPONSE_ERROR, "Scripturi deja publicate în această sesiune.")
                else:
                    scripts = json.loads(payload.decode())
                    conflicts = core.find_script_conflicts(client_id, scripts)
                    if conflicts:
                        send_msg(sock, MSG_RESPONSE_ERROR,
                                 f"Nume duplicate față de alt client: {', '.join(conflicts)}")
                    else:
                        core.register_client(client_id, sock, scripts)
                        send_msg(sock, MSG_RESPONSE_OK, "Scripturi publicate.")

            elif msg_type == MSG_PUBLISH_COMMAND:
                data = json.loads(payload.decode())
                missing = [s for s in data['scripts'] if not core.get_script_owner_id(s)]
                if missing:
                    send_msg(sock, MSG_RESPONSE_ERROR,
                             f"Scripturi inexistente: {', '.join(missing)}")
                else:
                    core.add_command(data['name'], data['scripts'])
                    send_msg(sock, MSG_RESPONSE_OK, f"Comanda {data['name']} salvată.")

            elif msg_type == MSG_LIST_SCRIPTS:
                scripts_map = core.get_scripts_by_client()
                send_msg(sock, MSG_RESPONSE_OK, json.dumps(scripts_map))

            elif msg_type == MSG_LIST_COMMANDS:
                commands_map = core.get_all_commands()
                send_msg(sock, MSG_RESPONSE_OK, json.dumps(commands_map))

            elif msg_type == MSG_DELETE_COMMAND:
                cmd_name = payload.decode()
                if core.delete_command(cmd_name):
                    send_msg(sock, MSG_RESPONSE_OK, "Comandă ștearsă.")
                else:
                    send_msg(sock, MSG_RESPONSE_ERROR, "Comanda nu există.")

            elif msg_type in (MSG_RESPONSE_OK, MSG_RESPONSE_ERROR):
                # This client is acting as a worker and sent back a script result.
                # Route it to the per-client queue so the pipeline handler can pick it up
                # without racing against this read loop on the same socket.
                core.put_worker_result(client_id, msg_type, payload)

            elif msg_type == MSG_EXECUTE_PIPELINE:
                threading.Thread(
                    target=execute_pipeline,
                    args=(sock, client_id, payload),
                    daemon=True
                ).start()

    except Exception as e:
        print(f"[SERVER] Eroare cu clientul {client_id}: {e}")
    finally:
        core.remove_client(client_id)
        sock.close()


def run_server():
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((DEFAULT_HOST, DEFAULT_PORT))
    server.listen(10)
    print(f"[*] Serverul Remote Execution pornit pe portul {DEFAULT_PORT}...")

    try:
        while True:
            client_sock, addr = server.accept()
            thread = threading.Thread(target=handle_client, args=(client_sock, addr))
            thread.daemon = True
            thread.start()
    except KeyboardInterrupt:
        print("\n[*] Oprire server.")
    finally:
        server.close()


if __name__ == "__main__":
    run_server()
