import socket
import time
import select


class FlightGearClient:
    def __init__(self, host="localhost", port=5500):
        self.host = host
        self.port = port
        self.sock = None
        self.send_counter = 0

    def connect(self):
        self.sock = socket.create_connection((self.host, self.port), timeout=5)

        # Zmniejsza opóźnienia TCP. Ważne przy częstym wysyłaniu małych pakietów.
        self.sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)

        # Po połączeniu przechodzimy na tryb nieblokujący.
        # Dzięki temu odbieranie danych z FG nie zatrzymuje symulacji.
        self.sock.setblocking(False)

        time.sleep(0.2)
        self._drain_available()

        print("Połączono z FlightGear")

    def _format_value(self, value):
        if isinstance(value, bool):
            return "true" if value else "false"

        if isinstance(value, float):
            return f"{value:.8f}"

        return str(value)

    def _send_bytes(self, data: bytes):
        if self.sock is None:
            raise RuntimeError("Brak połączenia z FlightGear")

        view = memoryview(data)
        total_sent = 0

        while total_sent < len(data):
            try:
                sent = self.sock.send(view[total_sent:])
                if sent == 0:
                    raise RuntimeError("Połączenie z FlightGear zostało przerwane")
                total_sent += sent

            except BlockingIOError:
                # Socket chwilowo niegotowy do wysyłania.
                # Czekamy bardzo krótko, bez psucia płynności.
                _, writable, _ = select.select([], [self.sock], [], 0.001)
                if not writable:
                    continue

            except OSError as exc:
                raise RuntimeError(f"Błąd wysyłania do FlightGear: {exc}") from exc

    def _drain_available(self, max_reads=8):
        """
        Czyści dane, które FlightGear ewentualnie odesłał,
        ale nigdy nie czeka na timeout.

        Stara wersja robiła recv() aż do socket.timeout.
        To zatrzymywało program nawet na 0.05 s przy każdym set_many().
        """
        if self.sock is None:
            return

        for _ in range(max_reads):
            try:
                readable, _, _ = select.select([self.sock], [], [], 0.0)

                if not readable:
                    break

                data = self.sock.recv(8192)

                if not data:
                    break

            except BlockingIOError:
                break
            except OSError:
                break

    def set_property(self, path: str, value):
        command = f"set {path} {self._format_value(value)}\r\n"
        self._send_bytes(command.encode("utf-8"))

    def set_many(self, values: dict):
        """
        Wysyła wszystkie property w jednym pakiecie TCP.
        Nie czeka na odpowiedź FlightGear po każdej klatce.
        """
        if self.sock is None:
            raise RuntimeError("Brak połączenia z FlightGear")

        commands = "".join(
            f"set {path} {self._format_value(value)}\r\n"
            for path, value in values.items()
        )

        self._send_bytes(commands.encode("utf-8"))

        # Czyścimy ewentualne odpowiedzi tylko co jakiś czas
        # i tylko jeśli są już dostępne. Bez blokowania.
        self.send_counter += 1
        if self.send_counter % 30 == 0:
            self._drain_available()

    def close(self):
        if self.sock:
            try:
                self.sock.close()
            finally:
                self.sock = None