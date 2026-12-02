CREATE TABLE `users` (
  `id` uuid PRIMARY KEY,
  `email` varchar(255) UNIQUE NOT NULL,
  `password_hash` varchar(255) NOT NULL COMMENT 'Argon2id, jamais le mot de passe en clair',
  `created_at` timestamptz NOT NULL
);

CREATE TABLE `train_units` (
  `id` uuid PRIMARY KEY,
  `label` varchar(255) UNIQUE NOT NULL COMMENT 'Ex : TER 2N NG numero 123'
);

CREATE TABLE `hooks` (
  `id` uuid PRIMARY KEY,
  `unit_id` uuid NOT NULL,
  `car_number` int NOT NULL,
  `hook_number` int NOT NULL,
  `status` varchar(255) NOT NULL COMMENT 'EN_SERVICE, DEFAUT, MAINTENANCE'
);

CREATE TABLE `trips` (
  `id` uuid PRIMARY KEY,
  `train_number` varchar(255) NOT NULL,
  `service_date` date NOT NULL,
  `unit_id` uuid NOT NULL,
  `origin` varchar(255) NOT NULL,
  `destination` varchar(255) NOT NULL,
  `scheduled_departure` timestamptz NOT NULL,
  `scheduled_arrival` timestamptz NOT NULL,
  `delay_minutes` int DEFAULT 0 COMMENT 'Mis a jour avec l API SNCF temps reel',
  `status` varchar(255) NOT NULL COMMENT 'SCHEDULED, DELAYED, CANCELLED'
);

CREATE TABLE `reservations` (
  `id` uuid PRIMARY KEY,
  `user_id` uuid NOT NULL,
  `trip_id` uuid NOT NULL,
  `hook_id` uuid NOT NULL,
  `status` varchar(255) NOT NULL COMMENT 'PENDING, CONFIRMED, CANCELLED, COMPLETED',
  `valid_from` timestamptz NOT NULL COMMENT 'Fenetre precise, prolongeable en cas de retard',
  `valid_to` timestamptz NOT NULL,
  `created_at` timestamptz NOT NULL
);

CREATE TABLE `tokens` (
  `id` uuid PRIMARY KEY,
  `reservation_id` uuid NOT NULL,
  `nonce` varchar(255) UNIQUE NOT NULL,
  `expires_at` timestamptz NOT NULL COMMENT 'Plafond de securite large, pas la fenetre precise',
  `used_at` timestamptz,
  `revoked_at` timestamptz COMMENT 'Jeton remplace par une re-emission'
);

CREATE TABLE `devices` (
  `id` uuid PRIMARY KEY,
  `hook_id` uuid UNIQUE NOT NULL,
  `cert_fingerprint` varchar(255) UNIQUE NOT NULL COMMENT 'Empreinte du certificat, pas la cle privee',
  `cert_expires_at` timestamptz NOT NULL,
  `firmware_version` varchar(255),
  `last_sync_at` timestamptz,
  `revoked_at` timestamptz COMMENT 'Rempli si l appareil est vole ou compromis'
);

CREATE TABLE `events` (
  `id` bigint PRIMARY KEY AUTO_INCREMENT,
  `device_id` uuid NOT NULL,
  `event_uid` varchar(255) NOT NULL COMMENT 'Genere par l ESP32 : evite les doublons',
  `reservation_id` uuid,
  `type` varchar(255) NOT NULL COMMENT 'LOCK, UNLOCK, REFUSED, FAULT, EMERGENCY_UNLOCK',
  `reason_code` varchar(255) COMMENT 'Ex : SIGNATURE_INVALID, EXPIRED, WRONG_HOOK',
  `occurred_at` timestamptz NOT NULL COMMENT 'Heure de l ESP32',
  `received_at` timestamptz NOT NULL COMMENT 'Heure du serveur'
);

CREATE UNIQUE INDEX `hooks_index_0` ON `hooks` (`unit_id`, `car_number`, `hook_number`);

CREATE UNIQUE INDEX `trips_index_1` ON `trips` (`train_number`, `service_date`);

CREATE INDEX `reservations_index_2` ON `reservations` (`user_id`);

CREATE INDEX `reservations_index_3` ON `reservations` (`trip_id`, `status`);

CREATE UNIQUE INDEX `events_index_4` ON `events` (`device_id`, `event_uid`);

ALTER TABLE `hooks` ADD FOREIGN KEY (`unit_id`) REFERENCES `train_units` (`id`);

ALTER TABLE `trips` ADD FOREIGN KEY (`unit_id`) REFERENCES `train_units` (`id`);

ALTER TABLE `reservations` ADD FOREIGN KEY (`user_id`) REFERENCES `users` (`id`);

ALTER TABLE `reservations` ADD FOREIGN KEY (`trip_id`) REFERENCES `trips` (`id`);

ALTER TABLE `reservations` ADD FOREIGN KEY (`hook_id`) REFERENCES `hooks` (`id`);

ALTER TABLE `tokens` ADD FOREIGN KEY (`reservation_id`) REFERENCES `reservations` (`id`);

ALTER TABLE `devices` ADD FOREIGN KEY (`hook_id`) REFERENCES `hooks` (`id`);

ALTER TABLE `events` ADD FOREIGN KEY (`device_id`) REFERENCES `devices` (`id`);

ALTER TABLE `events` ADD FOREIGN KEY (`reservation_id`) REFERENCES `reservations` (`id`);
