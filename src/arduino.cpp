#include <Arduino.h>
#include <Servo.h>

Servo Servo1, Servo2, Servo3, Servo4, Servo5; 

int servoPins[] = {2, 3, 4, 5, 6};
Servo* servos[] = {&Servo1, &Servo2, &Servo3, &Servo4, &Servo5};

int angle[5];  

void setup() {
  Serial.begin(9600); 

  for (int i = 0; i < 5; i++) {
    servos[i]->attach(servoPins[i]);
  }
}

void loop() {
  if (Serial.available() > 0) {

    String data = Serial.readStringUntil('\n');
    data.trim(); // Remove whitespace and newline characters
    
    // Debug for pin 5
    if (data.indexOf("PIN5") >= 0) {
      Serial.print("Received for pin 5: ");
      Serial.println(data);
    }
    
    int pinStart = data.indexOf("PIN");
    if (pinStart < 0) {
      Serial.print("Invalid format, no PIN found: ");
      Serial.println(data);
      return;
    }
    
    pinStart += 3;
    int pinEnd = data.indexOf(":", pinStart);
    if (pinEnd < 0) {
      Serial.print("Invalid format, no : found: ");
      Serial.println(data);
      return;
    }
    
    int pin = data.substring(pinStart, pinEnd).toInt();
    
    int angleStart = data.indexOf("ANGLE:");
    if (angleStart < 0) {
      Serial.print("Invalid format, no ANGLE: found: ");
      Serial.println(data);
      return;
    }
    
    angleStart += 6;
    int angleValue = data.substring(angleStart).toInt();

    // Per-pin angle limits (mechanical safety)
    if (pin == 6) {
      // Thumb (pin 6) - up to 120
      if (angleValue > 120) {
        angleValue = 120;
      }
    } else if (pin == 5 || pin == 4 || pin == 3) {
      // Index (5), middle (4), ring (3) - up to 110
      if (angleValue > 110) {
        angleValue = 110;
      }
    } else if (pin == 2) {
      // Pinky (pin 2) - up to 120
      if (angleValue > 120) {
        angleValue = 120;
      }
    }
    
    if (angleValue < 0) {
      angleValue = 0;
    }

    // Validate pin range (2-6)
    if (pin >= 2 && pin <= 6) {
      int servoIndex = pin - 2;
      angle[servoIndex] = angleValue;  
      servos[servoIndex]->write(angleValue);  
      Serial.print("Servo pin ");
      Serial.print(pin);
      Serial.print(" (index ");
      Serial.print(servoIndex);
      Serial.print(") Angle: ");
      Serial.println(angleValue);  
    } else {
      Serial.print("Invalid pin: ");
      Serial.println(pin);
    }
  }
}
