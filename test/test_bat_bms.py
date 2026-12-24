import sys
import os
import time
import pytest
import can

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../src")))
from ecu_simulat import VirtualBMSECU

@pytest.fixture(scope="module")
def hil_bench():
    """Starts the virtual ECU and connects a HIL listener bus."""
    ecu = VirtualBMSECU(channel="vcan0")
    ecu.start()
    
    tester_bus = can.Bus(interface="virtual", channel="vcan0", receive_own_messages=False)
    yield ecu, tester_bus
    
    tester_bus.shutdown()
    ecu.stop()

def test_bms_can_heartbeat(hil_bench):
    """Verify CAN ID 0x100 is actively transmitting on the bus."""
    _, tester_bus = hil_bench
    msg = tester_bus.recv(timeout=1.0)
    assert msg is not None, "Timeout: No CAN message received from BMS ECU"
    assert msg.arbitration_id == 0x100

def test_battery_voltage_normal_range(hil_bench):
    """Verify battery voltage stays within safe operating limits (11.5V - 14.5V)."""
    ecu, tester_bus = hil_bench
    ecu.voltage_mv = 12600
    
    tester_bus.recv(timeout=0.5)
    msg = tester_bus.recv(timeout=1.0)
    voltage_v = int.from_bytes(msg.data[0:2], byteorder="big") / 1000.0
    assert 11.5 <= voltage_v <= 14.5, f"Voltage out of range: {voltage_v}V"

def test_overtemperature_detection(hil_bench):
    """Verify HIL detects high temperature fault injection."""
    ecu, tester_bus = hil_bench
    ecu.temp_c = 65
    
    tester_bus.recv(timeout=0.5)
    msg = tester_bus.recv(timeout=1.0)
    assert msg.data[2] > 60, f"Fault injection failed, read temp: {msg.data[2]}°C"

def test_uds_read_hardware_version(hil_bench):
    """Send UDS 0x22 F191 (ReadDataByIdentifier) and verify positive response 0x62."""
    _, tester_bus = hil_bench
    
    # Send UDS Request on 0x7E0: [Length=0x03, SID=0x22, DID=0xF1, 0x91]
    uds_req = can.Message(
        arbitration_id=0x7E0,
        data=[0x03, 0x22, 0xF1, 0x91, 0x00, 0x00, 0x00, 0x00],
        is_extended_id=False
    )
    tester_bus.send(uds_req)

    # Filter specifically for UDS response ID 0x7E8 (ignore periodic 0x100 frames)
    deadline = time.time() + 1.0
    response = None
    while time.time() < deadline:
        msg = tester_bus.recv(timeout=0.1)
        if msg and msg.arbitration_id == 0x7E8:
            response = msg
            break

    assert response is not None, "UDS Timeout: No response on 0x7E8"
    assert response.data[1] == 0x62, f"Expected Positive Response 0x62, got {hex(response.data[1])}"
    assert list(response.data[4:6]) == [0x01, 0x04], "Hardware version mismatch"

def test_uds_negative_response_nrc(hil_bench):
    """Verify ECU returns NRC 0x11 (ServiceNotSupported) for invalid UDS service."""
    _, tester_bus = hil_bench
    
    # Send unsupported SID 0x31
    bad_req = can.Message(
        arbitration_id=0x7E0,
        data=[0x02, 0x31, 0x01, 0x00, 0x00, 0x00, 0x00, 0x00],
        is_extended_id=False
    )
    tester_bus.send(bad_req)

    deadline = time.time() + 1.0
    response = None
    while time.time() < deadline:
        msg = tester_bus.recv(timeout=0.1)
        if msg and msg.arbitration_id == 0x7E8:
            response = msg
            break

    assert response is not None, "UDS Timeout: Expected NRC response on 0x7E8"
    assert list(response.data[1:4]) == [0x7F, 0x31, 0x11], f"Unexpected NRC payload: {list(response.data)}"

def test_can_bus_timeout_and_recovery(hil_bench):
    """Simulate ECU power loss (missing CAN frames) and verify recovery."""
    ecu, tester_bus = hil_bench
    
    # 1. Disable ECU transmission (Simulate KL15 OFF / Bus-Off)
    ecu.tx_enabled = False
    time.sleep(0.1)
    while tester_bus.recv(timeout=0.05) is not None:
        pass  # Drain residual frames

    # 2. Verify timeout occurs (no frames received for 300ms)
    msg_during_off = tester_bus.recv(timeout=0.3)
    assert msg_during_off is None, "ECU continued transmitting during simulated power-off!"

    # 3. Restore ECU transmission and verify recovery
    ecu.tx_enabled = True
    recovered_msg = tester_bus.recv(timeout=1.0)
    assert recovered_msg is not None and recovered_msg.arbitration_id == 0x100, "ECU failed to recover CAN broadcast"
