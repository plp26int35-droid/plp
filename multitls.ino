#include <WiFi.h>

// Credenciales de la red Wi-Fi a la que se conecta el ESP32 (con salida a Internet)
const char* ssid = "TU_SSID";
const char* password = "TU_PASSWORD";

// Servidor desplegado en Google Cloud y puerto expuesto
const char* server = "34.62.62.164";
const int port = 8000;

// Huella del dispositivo configurada en el seed del prototipo
const char* device_fingerprint = "dev-fp-0001";

WiFiClient client;

void peticionGet(const char* path, bool usarDeviceHeader) {
  Serial.printf("\nConectando a http://%s:%d%s ...\n", server, port, path);

  if (!client.connect(server, port)) {
    Serial.println("Error: No se pudo conectar al servidor en GCP. Revisa firewall de GCP, puerto 8000 o red Wi-Fi.");
    return;
  }

  Serial.println("¡Conexión establecida!");

  client.print("GET ");
  client.print(path);
  client.println(" HTTP/1.1");
  client.print("Host: ");
  client.print(server);
  client.print(":");
  client.println(port);

  if (usarDeviceHeader) {
    client.print("X-Device-Fingerprint: ");
    client.println(device_fingerprint);
  }

  client.println("Connection: close");
  client.println();

  // Saltar cabeceras HTTP hasta la línea vacía
  while (client.connected()) {
    String line = client.readStringUntil('\n');
    if (line == "\r" || line.length() == 0) {
      break;
    }
  }

  // Leer el cuerpo de la respuesta (JSON)
  String payload = client.readString();
  Serial.println("--- Respuesta recibida ---");
  Serial.println(payload);
  Serial.println("--------------------------");

  client.stop();
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  Serial.printf("Conectando a %s", ssid);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println("\n¡Wi-Fi conectado!");
  Serial.print("IP del ESP32: ");
  Serial.println(WiFi.localIP());

  // 1) Probar endpoint público de clave Ed25519
  peticionGet("/.well-known/bikelock-public-key", false);
}

void loop() {
  // 2) Consultar periódicamente el manifiesto firmado del dispositivo
  peticionGet("/devices/me/manifest", true);

  delay(15000);
}
