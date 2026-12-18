# Roadmap

## v0.1: OPC UA server and client (in development)

Everything listed under "Features" in the README. What is left before releasing 0.1.0:

- Publish the repository, run CI on GitHub (including the arm64 image on GitHub's arm64
  runners) and set up PyPI trusted publishing ([releasing](releasing.md)).
- Test against third-party tools: UaExpert as a client of the server, and the client
  against a PLC or a commercial server (Kepware, Ignition, Siemens S7-1500).
- Try the arm64 image on a physical Raspberry Pi 4.

Later in the 0.1 line: NodeSet2 XML export/import.

## v0.2

- Modbus → OPC UA gateway reusing modbus-studio's engine: map registers to nodes.
- X.509 certificates: Basic256Sha256, Sign and SignAndEncrypt, management of trusted
  and rejected certificates, for both the server and the client.

## v0.3

- OPC UA ↔ MQTT bridge (report by exception, like modbus-studio 0.2).
- Methods and basic alarms.
