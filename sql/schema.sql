-- Practica 3 PSD · esquema de la base de datos p3db (RDS MySQL)
-- Se ejecuta una vez desde la EC2: mysql ... p3db < schema.sql

CREATE DATABASE IF NOT EXISTS p3db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE p3db;

-- usuarios: la contrasena nunca se guarda, solo hash PBKDF2 + sal
CREATE TABLE IF NOT EXISTS usuarios (
    id              INT AUTO_INCREMENT PRIMARY KEY,
    username        VARCHAR(50)  NOT NULL UNIQUE,
    pass_hash       CHAR(64)     NOT NULL,          -- PBKDF2-SHA256 en hex (32 bytes)
    salt            CHAR(32)     NOT NULL,          -- sal aleatoria en hex (16 bytes)
    iterations      INT          NOT NULL,          -- se guarda por si luego se sube el numero
    failed_attempts INT          NOT NULL DEFAULT 0,-- logins fallidos seguidos (bloqueo)
    locked_until    DATETIME     NULL,              -- si es futuro, la cuenta esta bloqueada
    created_at      DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

-- sesiones: el token solo lo tiene el navegador, aqui va su SHA-256
CREATE TABLE IF NOT EXISTS sesiones (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT       NOT NULL,
    token_hash  CHAR(64)  NOT NULL UNIQUE,
    expires_at  DATETIME  NOT NULL,                 -- creacion + 1 h
    revoked_at  DATETIME  NULL,                     -- se rellena al cerrar sesion
    created_at  DATETIME  NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES usuarios(id) ON DELETE CASCADE,
    INDEX idx_sesiones_user (user_id)
) ENGINE=InnoDB;

-- publicaciones: el fichero vive en S3, aqui solo su clave y metadatos
CREATE TABLE IF NOT EXISTS publicaciones (
    id          INT AUTO_INCREMENT PRIMARY KEY,
    user_id     INT           NOT NULL,
    texto       VARCHAR(1000) NOT NULL,
    media_key   VARCHAR(255)  NULL,                 -- users/<id>/<uuid>.<ext>
    media_type  VARCHAR(50)   NULL,                 -- image/jpeg, image/png, image/webp, video/mp4
    media_size  BIGINT        NULL,                 -- bytes, comprobados con head_object
    created_at  DATETIME(3)   NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    FOREIGN KEY (user_id) REFERENCES usuarios(id) ON DELETE CASCADE,
    INDEX idx_pub_user_fecha (user_id, created_at)  -- para listar lo mio, lo mas reciente primero
) ENGINE=InnoDB;
