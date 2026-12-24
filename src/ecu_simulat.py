import time
import threading
import can

class VirtualBMSECU:
    def __init__(self, channel="vcan0"):
        self.channel = channel
        self.bus = can.Bus(interface="virtual", channel=self.channel, receive_own_messages=False)
        self.running = False
        self.tx_enabled = True  # Simulates ECU power/CAN transceiver state
        self.thread = None
        
        # Default healthy ECU telemetry values
        self.voltage_mv = 12600  # 12.6V
        self.temp_c = 28         # 28°C
        self.hw_version = [0x01, 0x04]  # Hardware v1.4

    def _handle_uds_request(self, msg):
        """Processes ISO 14229 UDS requests on 0x7E0 and replies on 0x7E8."""
        if msg.arbitration_id != 0x7E0 or not self.tx_enabled:
            return

        # Single Frame ISO-TP format: [PCI_Length, SID, DID_High, DID_Low, ...]
        sid = msg.data[1]

        # Service 0x22: ReadDataByIdentifier (DID 0xF191 = Hardware Version)
        if sid == 0x22 and msg.data[2] == 0xF1 and msg.data[3] == 0x91:
            # Positive Response SID = 0x22 + 0x40 = 0x62
            response_data = [0x05, 0x62, 0xF1, 0x91] + self.hw_version + [0x00, 0x00]
            resp = can.Message(arbitration_id=0x7E8, data=response_data, is_extended_id=False)
            self.bus.send(resp)

        # Unsupported Service -> Negative Response (NRC 0x11: ServiceNotSupported)
        else:
            nrc_data = [0x03, 0x7F, sid, 0x11, 0x00, 0x00, 0x00, 0x00]
            resp = can.Message(arbitration_id=0x7E8, data=nrc_data, is_extended_id=False)
            self.bus.send(resp)

    def _broadcast_loop(self):
        last_tx_time = 0
        while self.running:
            # 1. Check for incoming diagnostic requests
            rx_msg = self.bus.recv(timeout=0.01)
            if rx_msg:
                self._handle_uds_request(rx_msg)

            # 2. Broadcast periodic 0x100 frame every 50ms if enabled
            now = time.time()
            if self.tx_enabled and (now - last_tx_time >= 0.05):
                voltage_bytes = self.voltage_mv.to_bytes(2, byteorder="big")
                temp_byte = self.temp_c.to_bytes(1, byteorder="big")
                payload = list(voltage_bytes + temp_byte) + [0x00] * 5

                msg = can.Message(arbitration_id=0x100, data=payload, is_extended_id=False)
                self.bus.send(msg)
                last_tx_time = now

    def start(self):
        self.running = True
        self.thread = threading.Thread(target=self._broadcast_loop, daemon=True)
        self.thread.start()

    def stop(self):
        self.running = False
        if self.thread:
            self.thread.join()
        self.bus.shutdown()
