import socket
import struct


def send_msg(sock, msg_type, data=b""):
    """
    Trimite un mesaj structurat.
    Header: [Tip: 1 byte (B)] [Lungime: 4 bytes (I)]
    """
    if isinstance(data, str):
        data = data.encode('utf-8')

    # '!BI' înseamnă Network Byte Order, Unsigned Char, Unsigned Int
    header = struct.pack("!BI", msg_type, len(data))
    try:
        sock.sendall(header + data)
    except Exception as e:
        print(f"Error sending message: {e}")


def recv_exact(sock, n):
    """Asigură citirea a exact n bytes, prevenind fragmentarea TCP."""
    data = b''
    while len(data) < n:
        packet = sock.recv(n - len(data))
        if not packet:
            return None
        data += packet
    return data


def recv_msg(sock):
    """
    Citește header-ul și apoi payload-ul complet.
    Returnează tuple (tip_mesaj, date_binare).
    """
    header_data = recv_exact(sock, 5)
    if not header_data:
        return None, None

    msg_type, length = struct.unpack("!BI", header_data)
    payload = recv_exact(sock, length)

    return msg_type, payload