USE sistema_atendimento;

ALTER TABLE senhas
    MODIFY estado_atual ENUM(
        'Emitida',
        'Aguardando',
        'Chamada',
        'Chamada Novamente',
        'Em Atendimento',
        'Concluída',
        'Não Compareceu',
        'Cancelada'
    ) NOT NULL DEFAULT 'Emitida';

CREATE TABLE IF NOT EXISTS sequencias_senhas (
    data_emissao DATE NOT NULL,
    tipo ENUM('SP', 'SG', 'SE') NOT NULL,
    ultima_sequencia SMALLINT UNSIGNED NOT NULL DEFAULT 0,
    PRIMARY KEY (data_emissao, tipo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
