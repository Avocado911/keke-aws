-- Practica 3 PSD · tablas y columnas de los extras (se ejecuta una vez, despues de schema.sql)
-- Desde la EC2: mysql ... p3db < schema_extras.sql

USE p3db;

-- perfil: biografia corta y clave del avatar en S3 (users/<id>/avatar/<uuid>.<ext>)
ALTER TABLE usuarios
    ADD COLUMN bio        VARCHAR(300) NULL,
    ADD COLUMN avatar_key VARCHAR(255) NULL;

-- seguidores: una fila = follower_id sigue a followed_id
CREATE TABLE IF NOT EXISTS seguidores (
    follower_id INT      NOT NULL,
    followed_id INT      NOT NULL,
    created_at  DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (follower_id, followed_id),        -- no se puede seguir dos veces
    FOREIGN KEY (follower_id) REFERENCES usuarios(id) ON DELETE CASCADE,
    FOREIGN KEY (followed_id) REFERENCES usuarios(id) ON DELETE CASCADE,
    INDEX idx_seg_followed (followed_id),           -- para contar seguidores
    CHECK (follower_id <> followed_id)              -- nadie se sigue a si mismo
) ENGINE=InnoDB;

-- reacciones: like (1) o dislike (-1), una por usuario y publicacion
CREATE TABLE IF NOT EXISTS reacciones (
    user_id    INT      NOT NULL,
    post_id    INT      NOT NULL,
    valor      TINYINT  NOT NULL,
    created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id, post_id),
    FOREIGN KEY (user_id) REFERENCES usuarios(id) ON DELETE CASCADE,
    FOREIGN KEY (post_id) REFERENCES publicaciones(id) ON DELETE CASCADE,
    INDEX idx_reac_post (post_id),
    CHECK (valor IN (1, -1))
) ENGINE=InnoDB;

-- comentarios de una publicacion
CREATE TABLE IF NOT EXISTS comentarios (
    id         INT AUTO_INCREMENT PRIMARY KEY,
    post_id    INT          NOT NULL,
    user_id    INT          NOT NULL,
    texto      VARCHAR(500) NOT NULL,
    created_at DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
    FOREIGN KEY (post_id) REFERENCES publicaciones(id) ON DELETE CASCADE,
    FOREIGN KEY (user_id) REFERENCES usuarios(id) ON DELETE CASCADE,
    INDEX idx_com_post (post_id, created_at)
) ENGINE=InnoDB;
