# Robotic Hand Controlled via AI and Flask Server

## Project Description
This project is a robotic hand controlled using artificial intelligence and a wireless network. The control is achieved through hand movement tracking using MediaPipe and OpenCV. Motion data is transmitted to an Arduino via a Flask server, enabling seamless wireless communication.

## Key Features
- **Hand Movement Tracking:** Utilizes MediaPipe for detecting and tracking finger movements.
- **Angle Calculation:** Calculates finger movement angles for controlling the robotic hand's servos.
- **Servo Control:** Commands are sent wirelessly to the Arduino, which operates the servos.
- **Wireless Connectivity:** The system is entirely wireless, relying on a Flask server for communication.

## Technologies Used
- **MediaPipe and OpenCV:** For hand movement tracking.
- **Flask:** Web server for data transmission between the computer and Arduino.
- **Arduino:** For controlling the robotic hand's servos.

## Project Workflow
1. **Camera:** Captures hand movements.
2. **Flask Server:** Processes data and sends it to the Arduino.
3. **Arduino:** Operates the robotic hand's servos based on the received data.

## How to Run the Project
1. Install the dependencies:
   ```bash
   pip install -r requirements.txt
   ```
2. Connect the Arduino via USB to the machine running the server.
3. Start the server on the Arduino/USB machine:
   ```bash
   python3 start_server.py
   ```
4. (Optional) If auto-detection doesn't pick the correct port, set it explicitly:
   ```bash
   SERIAL_PORT=/dev/tty.usbserial-XXXX python3 start_server.py
   ```
5. Start the sender on the camera machine (different PC is OK):
   - First, set server address once in `config.py` on the sender PC:
     - `SERVER_URL = "http://<SERVER_IP>:8000"`
   - Then run:
   ```bash
   python3 start_sender.py
   ```
6. Ensure the camera is set up and accurately tracking movements, then control the robotic hand by performing gestures in front of the camera.

### Latency tuning (recommended defaults)
- Disable UI rendering (usually the biggest win on weaker machines):
  ```bash
  python3 start_sender.py --server http://<SERVER_IP>:8000 --profile fast_no_ui
  ```
- If you still feel lag, increase responsiveness (less smoothing):
  ```bash
  python3 src/send.py --no-ui --smoothing 0.8 --stable-factor 0.75 --threshold 2 --threshold-fast 2
  ```

## Future Improvements
- Add feedback from servos for more precise control.
- Extend functionality for mobile device control.
- Integrate ESP32 to simplify wireless communication.

## Conclusion
This project showcases the potential of combining artificial intelligence and IoT to control robotic devices. It serves as a foundation for more advanced robotics systems.

