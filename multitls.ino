#include <WiFi.h>
#include <WiFiClientSecure.h>

// Credenciales de Red
const char* ssid = "TU_SSID";
const char* password = "TU_PASSWORD";

// Servidor Web y Puerto (normalmente 443 para HTTPS)
const char* server = "tu-servidor.com";
const int port = 443;

// 1. Certificado de la Autoridad Certificadora (CA Raíz)
const char* root_ca = \
"-----BEGIN CERTIFICATE-----\n" \
"MIIDXTCCAkWgAwIBAgIJAL...\n" \
"-----END CERTIFICATE-----\n";

// 2. Certificado del Cliente (ESP32)
const char* client_cert = \
"-----BEGIN CERTIFICATE-----\n" \
"MIIDVzCCAj+gAwIBAgIUB...\n" \
"-----END CERTIFICATE-----\n";

// 3. Clave Privada del Cliente (ESP32)
const char* client_key = \
"-----BEGIN PRIVATE KEY-----\n" \
"MIIEvgIBADANBgkqhkiG9w0B...\n" \
"-----END PRIVATE KEY-----\n";

WiFiClientSecure secured_client;

void setup() {
  Serial.begin(115200);
  delay(1000);

  // Conectar a Wi-Fi
  Serial.printf("Conectando a %s", ssid);
  WiFi.begin(ssid, password);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\n¡Wi-Fi conectado!");

  // Configurar los certificados para mTLS en WiFiClientSecure
  secured_client.setCACert(root_ca);
  secured_client.setCertificate(client_cert);
  secured_client.setPrivateKey(client_key);
}

void loop() {
  Serial.println("\nIntentando conectar al servidor de forma segura (mTLS)...");

  if (secured_client.connect(server, port)) {
    Serial.println("¡Conexión mTLS establecida con éxito!");

    // Realizar una petición GET de prueba para solicitar el JSON
    secured_client.println("GET /api/datos.json HTTP/1.1");
    secured_client.print("Host: ");
    secured_client.println(server);
    secured_client.println("Connection: close");
    secured_client.println();

    // Leer la cabecera de la respuesta HTTP
    bool skipHeaders = true;
    while (secured_client.connected()) {
      String line = secured_client.readStringUntil('\n');
      if (line == "\r") {
        skipHeaders = false;
        break;
      }
    }

    // Leer el cuerpo de la respuesta (el JSON que necesitas)
    String payload = secured_client.readString();
    Serial.println("--- Contenido JSON recibido ---");
    Serial.println(payload);
    Serial.println("--------------------------------");

    secured_client.stop();
  } else {
    Serial.println("Error: Falló la conexión mTLS. Verifica certificados o red.");
  }

  // Esperar 15 segundos antes de la siguiente petición
  delay(15000);
}